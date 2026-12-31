import Link from "next/link";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchMcieSecurityMint, fetchPumpfunToken, fetchTokenDetail, formatUsd, shortAddress, tokenLabel } from "@/lib/api";
import { fetchTokenLinks } from "@/lib/more-api";
import { holderSharePct } from "@/lib/ui-logic";
import { loadPage } from "@/lib/page-load";
import { ScannerActions } from "@/components/market/ScannerActions";

export const dynamic = "force-dynamic";

export default async function TokenDetailPage({
  params,
}: {
  params: Promise<{ chain: string; address: string }>;
}) {
  const { chain, address } = await params;
  const loaded = await loadPage(async () => {
    const [token, security, tokenLinks, pumpfun] = await Promise.all([
      fetchTokenDetail(address),
      fetchMcieSecurityMint(address),
      fetchTokenLinks(`?mint=${encodeURIComponent(address)}`),
      chain === "solana" ? fetchPumpfunToken(address).catch(() => null) : Promise.resolve(null),
    ]);
    return { token, security, tokenLinks, pumpfun };
  });
  if (loaded.error) {
    return <ErrorState title="Token detail" detail={loaded.error} retryHref={`/market/tokens/${chain}/${address}`} />;
  }
  const token = loaded.data?.token;
  if (!token) {
    return <EmptyState title="Token detail" detail="No ingested token matches this address. Missing tokens are never invented." />;
  }
  const report = loaded.data?.security;
  const checks = token.security?.security_assessment?.checks ?? report?.security_assessment?.checks ?? {};
  const holders = report?.holder_distribution ?? {};
  const topHolders = Array.isArray(holders.top_holders)
    ? (holders.top_holders as { owner: string; share: string; amount: string }[])
    : [];
  const activity = report?.wallet_activity ?? {};
  const tokenLinks = loaded.data?.tokenLinks?.links ?? [];
  return (
    <div className="space-y-5">
      <PageHeader
        kicker={`${token.chain} token`}
        title={tokenLabel(token.symbol, token.name, token.address)}
        detail={token.note}
      />
      {token.chain !== chain ? (
        <Banner tone="warn">Requested chain {chain} differs from persisted chain {token.chain}.</Banner>
      ) : null}
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Price USD" value={formatUsd(token.price_usd)} hint={token.price_state} />
        <Kpi label="Volume 60m" value={formatUsd(token.volume_60m_usd)} />
        <Kpi label="Liquidity" value={formatUsd(token.liquidity_usd)} />
        <Kpi label="Verdict" value={token.verdict} />
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">MCIE risk panel</h2>
        <p className="mt-1 font-mono text-xs text-muted-foreground">{token.address}</p>
        <dl className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(checks).map(([key, check]) => (
            <div key={key}>
              <dt className="font-mono text-xs text-muted-foreground">{key}</dt>
              <dd>{check.status ?? "unverified"}</dd>
              {check.reason ? <p className="text-xs text-muted-foreground">{check.reason}</p> : null}
            </div>
          ))}
        </dl>
        <div className="mt-4">
          <ScannerActions address={token.address} chain={token.chain} />
        </div>
      </section>
      <section className="grid gap-3 lg:grid-cols-2">
        <div className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Price and volume</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            No historical price or volume series is stored for this token. The figures above are the latest persisted snapshot.
          </p>
        </div>
        <div className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Holder concentration</h2>
          {topHolders.length === 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">Holder distribution is unverified for this token.</p>
          ) : (
            <div className="mt-3 space-y-2">
              <p className="text-xs text-muted-foreground">
                Observed holders {String(holders.holder_count_observed ?? "unavailable")} · top 10 ex-infra {String(holders.top10_pct_ex_infra ?? "unavailable")}
              </p>
              <div className="overflow-x-auto">
                <table className="terminal-table">
                  <thead>
                    <tr>
                      <th>Holder</th>
                      <th>Share</th>
                      <th>Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {topHolders.map((holder) => {
                      const share = holderSharePct(holder.share);
                      return (
                        <tr key={holder.owner}>
                          <td>
                            <Link href={`/wallets/${token.chain}/${holder.owner}`} className="font-mono text-xs text-primary">
                              {shortAddress(holder.owner)}
                            </Link>
                          </td>
                          <td className="num">{share === null ? "unavailable" : `${share.toFixed(2)}%`}</td>
                          <td className="num">{holder.amount || "unavailable"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {topHolders.map((holder) => {
                const share = holderSharePct(holder.share);
                const width = share === null ? 0 : Math.max(0, Math.min(100, share));
                return (
                  <div key={`${holder.owner}-bar`}>
                    <div className="flex justify-between gap-2 font-mono text-xs">
                      <span>{shortAddress(holder.owner)}</span>
                      <span>{share === null ? "unavailable" : `${share.toFixed(2)}%`}</span>
                    </div>
                    <div className="mt-1 h-2 rounded bg-muted">
                      <div className="h-2 rounded bg-primary" style={{ width: `${width}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Wallet token links</h2>
        {tokenLinks.length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">No persisted wallet-token links for this mint.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="terminal-table">
              <thead>
                <tr>
                  <th>Wallet</th>
                  <th>Role</th>
                  <th>Strength</th>
                </tr>
              </thead>
              <tbody>
                {tokenLinks.map((link) => (
                  <tr key={`${link.wallet}-${link.role}`}>
                    <td>
                      <Link href={`/wallets/${token.chain}/${link.wallet}`} className="font-mono text-xs text-primary">
                        {shortAddress(link.wallet)}
                      </Link>
                    </td>
                    <td>{link.role}</td>
                    <td>{link.strength}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Recent wallet activity</h2>
        {Object.keys(activity).length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">No recent swap sample is persisted for this token.</p>
        ) : (
          <pre className="mt-2 overflow-x-auto font-mono text-xs text-muted-foreground">{JSON.stringify(activity, null, 2)}</pre>
        )}
      </section>
      {token.pairs.length === 0 ? (
        <EmptyState title="Trading pairs" detail="No ingested pairs reference this token." />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Pair</th>
                <th>Venue</th>
                <th>Base</th>
                <th>Quote</th>
              </tr>
            </thead>
            <tbody>
              {token.pairs.map((pair) => (
                <tr key={pair.id}>
                  <td>
                    <Link href={`/market/pairs/${pair.pair_address}`} className="font-mono text-xs text-primary">
                      {shortAddress(pair.pair_address)}
                    </Link>
                  </td>
                  <td>{pair.venue}</td>
                  <td>{pair.base_symbol || shortAddress(pair.base_address)}</td>
                  <td>{pair.quote_symbol || shortAddress(pair.quote_address)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {loaded.data?.pumpfun ? (
        <section className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Pump.fun lifecycle</h2>
          <dl className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 text-sm">
            <div><dt className="text-xs text-muted-foreground">Lifecycle</dt><dd>{loaded.data.pumpfun.token.lifecycle}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Creator</dt><dd className="font-mono text-xs">{loaded.data.pumpfun.token.creator_wallet || "unavailable"}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Curve progress</dt><dd>{loaded.data.pumpfun.curve?.progress ?? "unavailable"}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Curve price SOL</dt><dd>{loaded.data.pumpfun.curve?.price_sol ?? "unavailable"}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Graduation</dt><dd>{loaded.data.pumpfun.graduation?.status || (loaded.data.pumpfun.token.complete ? "complete_unverified_pool" : "not_graduated")}</dd></div>
            <div><dt className="text-xs text-muted-foreground">PumpSwap</dt><dd>{loaded.data.pumpfun.pool?.verified ? loaded.data.pumpfun.pool.pool_address : "unverified"}</dd></div>
          </dl>
          {loaded.data.pumpfun.curve?.stale ? <p className="mt-2 text-xs text-warn">Bonding-curve snapshot is stale.</p> : null}
          <h3 className="mt-4 text-sm font-medium">Early trades</h3>
          {loaded.data.pumpfun.trades.length === 0 ? (
            <p className="mt-2 text-xs text-muted-foreground">No decoded Pump.fun trades are persisted for this mint.</p>
          ) : (
            <ul className="mt-2 space-y-1 text-xs font-mono">
              {loaded.data.pumpfun.trades.slice(0, 8).map((trade) => (
                <li key={`${trade.signature}-${trade.side}`}>{trade.side} {trade.status} {trade.sol_amount_lamports ?? "sol unavailable"} lamports</li>
              ))}
            </ul>
          )}
          {loaded.data.pumpfun.creator ? (
            <p className="mt-3 text-xs text-muted-foreground">
              Creator launches {loaded.data.pumpfun.creator.launch_count}, graduated {loaded.data.pumpfun.creator.graduated_count}.
              Related wallets {loaded.data.pumpfun.creator.related_wallet_count} are evidence only.
            </p>
          ) : null}
        </section>
      ) : chain === "solana" ? (
        <p className="text-xs text-muted-foreground">No persisted Pump.fun lifecycle is available for this mint.</p>
      ) : null}
      <StatusBadge label={token.security?.risk_classification || "unverified"} />
    </div>
  );
}
