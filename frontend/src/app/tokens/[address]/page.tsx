import Link from "next/link";
import { EmptyState } from "@/components/EmptyState";
import { fetchTokenDetail, formatUsd, shortAddress, tokenLabel } from "@/lib/api";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ address: string }>;
};

export default async function TokenDetailPage({ params }: Props) {
  const { address } = await params;
  try {
    const token = await fetchTokenDetail(address);
    if (!token) {
      return (
        <EmptyState
          title="Token detail"
          detail="No ingested token matches this address. Missing tokens are never invented."
        />
      );
    }
    const checks = token.security?.security_assessment?.checks ?? {};
    const label = (key: string) => checks[key]?.status ?? "unverified";
    return (
      <div className="space-y-6">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">Token</p>
          <h2 className="mt-1 text-2xl font-semibold">
            {tokenLabel(token.symbol, token.name, token.address)}
          </h2>
          <p className="mt-2 font-mono text-xs text-terminal-muted">{token.address}</p>
          <p className="mt-1 text-sm text-terminal-muted">{token.note}</p>
        </div>
        <section className="grid gap-3 md:grid-cols-4">
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Price USD</p>
            <p className="mt-2 whitespace-nowrap text-lg">{formatUsd(token.price_usd)}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Volume 60m</p>
            <p className="mt-2 whitespace-nowrap text-lg">{formatUsd(token.volume_60m_usd)}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Liquidity USD</p>
            <p className="mt-2 whitespace-nowrap text-lg">{formatUsd(token.liquidity_usd)}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Verdict</p>
            <p className="mt-2 whitespace-nowrap text-lg uppercase">{token.verdict}</p>
          </div>
        </section>
        <section className="rounded border border-terminal-line bg-terminal-panel p-4">
          <h3 className="text-sm font-semibold">Security checks</h3>
          {token.security ? (
            <dl className="mt-3 grid gap-2 md:grid-cols-3">
              {["mint_authority", "freeze_authority", "holder_concentration", "lp_lock_or_burn", "sellability"].map(
                (key) => (
                  <div key={key}>
                    <dt className="font-mono text-xs text-terminal-muted">{key}</dt>
                    <dd>{label(key)}</dd>
                  </div>
                ),
              )}
            </dl>
          ) : (
            <p className="mt-2 text-sm text-terminal-muted">
              No MCIE assessment is persisted. Unverified checks stay unverified.
            </p>
          )}
          <p className="mt-3 text-sm">
            <Link href="/security" className="text-terminal-accent">
              Open Token Security Intelligence
            </Link>
            {" · "}
            <Link href="/scanner" className="text-terminal-accent">
              Back to scanner
            </Link>
          </p>
        </section>
        {token.launch ? (
          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Launch</h3>
            <p className="mt-2 text-sm">
              {token.launch.launchpad} · deployer{" "}
              {token.launch.deployer ? (
                <Link href={`/wallets/${token.launch.deployer}`} className="text-terminal-accent">
                  {shortAddress(token.launch.deployer)}
                </Link>
              ) : (
                "unavailable"
              )}
            </p>
            <Link href="/launches" className="mt-2 inline-block text-sm text-terminal-accent">
              Open New Token Launches
            </Link>
          </section>
        ) : null}
        {token.pairs.length === 0 ? (
          <EmptyState title="Trading pairs" detail="No ingested pairs reference this token." />
        ) : (
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Pair</th>
                  <th>Venue</th>
                  <th>Base</th>
                  <th>Quote</th>
                </tr>
              </thead>
              <tbody>
                {token.pairs.map((pair) => (
                  <tr key={pair.id} className="border-t border-terminal-line">
                    <td className="px-4 py-2">
                      <Link href={`/pairs/${pair.pair_address}`} className="font-mono text-xs text-terminal-accent">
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
      </div>
    );
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Unable to load token detail";
    return <EmptyState title="Backend unavailable" detail={detail} />;
  }
}
