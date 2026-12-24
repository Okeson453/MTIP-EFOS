import Link from "next/link";
import { notFound } from "next/navigation";
import { AlertsCenter } from "@/components/AlertsCenter";
import { AuditLog } from "@/components/AuditLog";
import { EmptyState } from "@/components/EmptyState";
import { SystemHealth } from "@/components/SystemHealth";
import { RelationshipGraph } from "@/components/RelationshipGraph";
import { HreControls } from "@/components/HreControls";
import { LiveReadinessGate } from "@/components/LiveReadinessGate";
import { RiskControls } from "@/components/RiskControls";
import { SystemConfig } from "@/components/SystemConfig";
import {
  fetchAalHealth,
  fetchAalStatus,
  fetchAdapterHealth,
  fetchChainAnalytics,
  fetchChains,
  fetchCheckpoints,
  fetchMcieLaunches,
  fetchMcieScanner,
  fetchHtisRankings,
  fetchHtisSmartMoney,
  fetchHtisWallets,
  type HtisWallet,
  fetchMcieSecurity,
  fetchMseComparison,
  fetchMseOpportunities,
  fetchMseRegime,
  fetchMseSignals,
  fetchMseStrategies,
  fetchMaeDecisions,
  fetchMaeExecutions,
  fetchMaeProposals,
  fetchMaeStatus,
  fetchRmeAssessments,
  fetchRmeSigner,
  fetchRmeStatus,
  fetchRmeStops,
  fetchRmeTrailing,
  fetchHreBacktests,
  fetchHrePaper,
  fetchHreReplays,
  fetchHreShadow,
  fetchHreStatus,
  fetchMleOrders,
  fetchMlePositions,
  fetchMleQuote,
  fetchMleReceipts,
  fetchMleStatus,
  fetchPairs,
  fetchPortfolio,
  fetchDeploymentReadiness,
  fetchDeploymentStatus,
  fetchPublicConfig,
  fetchTaeAgents,
  fetchTaeAttribution,
  fetchTaeStatus,
  formatTaeMetric,
  fetchScreening,
  fetchWieClusters,
  fetchWieGraph,
  formatUsd,
  shortAddress,
  tokenLabel,
} from "@/lib/api";
import { NAV_SECTIONS, sectionByHref } from "@/lib/nav";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ slug: string }>;
};

export default async function SectionPage({ params }: Props) {
  const { slug } = await params;
  const section = sectionByHref(`/${slug}`);
  if (!section || section.href === "/") {
    notFound();
  }

  const index = NAV_SECTIONS.findIndex((item) => item.id === section.id) + 1;

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">
          {String(index).padStart(2, "0")}
        </p>
        <h2 className="mt-1 text-2xl font-semibold">{section.label}</h2>
        <p className="mt-2 max-w-3xl text-sm text-terminal-muted">{section.summary}</p>
        <p className="mt-1 font-mono text-xs text-terminal-muted">Live backend data</p>
      </div>
      <SectionBody slug={slug} emptyReason={section.emptyReason} />
    </div>
  );
}

function TaeBookPanel({
  title,
  book,
}: {
  title: string;
  book: {
    result_label: string;
    live_realized_pnl: boolean;
    capital_state: string;
    total_portfolio_value: { value: string | null; available: boolean; state: string; reason: string | null };
    available_capital: { value: string | null; available: boolean; state: string; reason: string | null };
    invested_capital: { value: string | null; available: boolean; state: string; reason: string | null };
    pnl: {
      realized: { value: string | null; available: boolean; state: string; reason: string | null };
      unrealized: { value: string | null; available: boolean; state: string; reason: string | null };
      daily: { value: string | null; available: boolean; state: string; reason: string | null };
      weekly: { value: string | null; available: boolean; state: string; reason: string | null };
      monthly: { value: string | null; available: boolean; state: string; reason: string | null };
      lifetime: { value: string | null; available: boolean; state: string; reason: string | null };
    };
    performance: {
      win_rate: { value: string | null; available: boolean; state: string; reason: string | null };
      profit_factor: { value: string | null; available: boolean; state: string; reason: string | null };
      max_drawdown: { value: string | null; available: boolean; state: string; reason: string | null };
      average_trade_duration_seconds: {
        value: string | null;
        available: boolean;
        state: string;
        reason: string | null;
      };
      sample_state: string;
    };
    costs: {
      transaction_costs_usd: { value: string | null; available: boolean; state: string; reason: string | null };
      expected_slippage_bps: { value: string | null; available: boolean; state: string; reason: string | null };
      realized_slippage_bps: { value: string | null; available: boolean; state: string; reason: string | null };
    };
    empty_reason: string | null;
  };
}) {
  return (
    <section className="rounded border border-terminal-line bg-terminal-panel p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        <p className="font-mono text-xs uppercase text-terminal-muted">
          {book.result_label} · live realized PnL {book.live_realized_pnl ? "yes" : "no"}
        </p>
      </div>
      <div className="mt-3 grid gap-3 md:grid-cols-3">
        <MetricTile label="Total value" value={formatTaeMetric(book.total_portfolio_value)} />
        <MetricTile label="Available capital" value={formatTaeMetric(book.available_capital)} />
        <MetricTile label="Invested capital" value={formatTaeMetric(book.invested_capital)} />
        <MetricTile label="Realized PnL" value={formatTaeMetric(book.pnl.realized)} />
        <MetricTile label="Unrealized PnL" value={formatTaeMetric(book.pnl.unrealized)} />
        <MetricTile label="Daily PnL" value={formatTaeMetric(book.pnl.daily)} />
        <MetricTile label="Weekly PnL" value={formatTaeMetric(book.pnl.weekly)} />
        <MetricTile label="Monthly PnL" value={formatTaeMetric(book.pnl.monthly)} />
        <MetricTile label="Lifetime PnL" value={formatTaeMetric(book.pnl.lifetime)} />
        <MetricTile label="Win rate" value={formatTaeMetric(book.performance.win_rate)} />
        <MetricTile label="Profit factor" value={formatTaeMetric(book.performance.profit_factor)} />
        <MetricTile label="Max drawdown" value={formatTaeMetric(book.performance.max_drawdown)} />
        <MetricTile
          label="Avg duration (s)"
          value={formatTaeMetric(book.performance.average_trade_duration_seconds)}
        />
        <MetricTile label="Transaction costs" value={formatTaeMetric(book.costs.transaction_costs_usd)} />
        <MetricTile label="Expected slippage" value={formatTaeMetric(book.costs.expected_slippage_bps)} />
        <MetricTile label="Realized slippage" value={formatTaeMetric(book.costs.realized_slippage_bps)} />
      </div>
      <p className="mt-3 font-mono text-xs text-terminal-muted">
        capital {book.capital_state} · sample {book.performance.sample_state}
      </p>
      {book.empty_reason ? (
        <p className="mt-2 text-sm text-terminal-muted">{book.empty_reason}</p>
      ) : null}
    </section>
  );
}

function MetricTile({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="font-mono text-xs text-terminal-muted">{label}</p>
      <p className="mt-1 text-sm">{value}</p>
    </div>
  );
}

function TaeAttributionTable({
  title,
  rows,
  empty,
}: {
  title: string;
  rows: {
    book: string;
    key: string;
    family?: string;
    result_label: string;
    realized_pnl?: { value: string | null; available: boolean; state: string; reason: string | null };
    sample_state: string;
    underperforming?: boolean;
    accuracy?: { value: string | null; available: boolean; state: string; reason: string | null };
  }[];
  empty: string;
}) {
  if (rows.length === 0) {
    return <EmptyState title={title} detail={empty} />;
  }
  return (
    <section className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
      <div className="px-4 py-3">
        <h3 className="text-sm font-semibold">{title}</h3>
      </div>
      <table className="terminal-table w-full text-left text-sm">
        <thead className="font-mono text-xs uppercase text-terminal-muted">
          <tr>
            <th className="px-4 py-3">Key</th>
            <th>Book</th>
            <th>Label</th>
            <th>Realized PnL</th>
            <th>Sample</th>
            <th>Flag</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.book}-${row.key}`} className="border-t border-terminal-line">
              <td className="px-4 py-2">{row.key}</td>
              <td>{row.book}</td>
              <td>{row.result_label}</td>
              <td className="font-mono">
                {row.accuracy
                  ? formatTaeMetric(row.accuracy)
                  : formatTaeMetric(row.realized_pnl)}
              </td>
              <td className="font-mono">{row.sample_state}</td>
              <td>{row.underperforming ? "underperforming" : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function PositionTable({
  rows,
}: {
  rows: {
    id: string;
    symbol: string | null;
    quantity: string | null;
    avg_entry_price_usd: string | null;
    status: string;
    result_label: string;
  }[];
}) {
  return (
    <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
      <table className="terminal-table w-full text-left text-sm">
        <thead className="font-mono text-xs uppercase text-terminal-muted">
          <tr>
            <th className="px-4 py-3">Token</th>
            <th>Quantity</th>
            <th>Entry</th>
            <th>Status</th>
            <th>Label</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t border-terminal-line">
              <td className="px-4 py-2">{row.symbol ?? "—"}</td>
              <td className="font-mono">{row.quantity ?? "unavailable"}</td>
              <td className="font-mono">{row.avg_entry_price_usd ?? "unavailable"}</td>
              <td>{row.status}</td>
              <td>{row.result_label}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BalanceTable({
  rows,
}: {
  rows: { asset_symbol: string; balance: string | null; result_label: string }[];
}) {
  return (
    <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
      <table className="terminal-table w-full text-left text-sm">
        <thead className="font-mono text-xs uppercase text-terminal-muted">
          <tr>
            <th className="px-4 py-3">Asset</th>
            <th>Balance</th>
            <th>Label</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.asset_symbol}-${row.result_label}`} className="border-t border-terminal-line">
              <td className="px-4 py-2">{row.asset_symbol}</td>
              <td className="font-mono">{row.balance ?? "unavailable"}</td>
              <td>{row.result_label}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function backtestSample(row: {
  kind: string;
  metrics: Record<string, unknown> | null;
}): string {
  const metrics = row.metrics;
  if (!metrics) {
    return "unavailable";
  }
  if (typeof metrics.reason === "string" && metrics.reason) {
    return metrics.reason;
  }
  if (typeof metrics.sample_state === "string" && metrics.sample_state) {
    return metrics.sample_state;
  }
  if (row.kind === "walk_forward") {
    const oos = metrics.out_of_sample;
    if (oos && typeof oos === "object" && "sample_state" in oos) {
      return `out-of-sample ${String((oos as { sample_state?: unknown }).sample_state)}`;
    }
    return "walk-forward windows recorded; simulated PnL unavailable";
  }
  if (row.kind === "regime") {
    return "six-regime report recorded; missing regimes stay insufficient_coverage";
  }
  return "unavailable";
}

function formatMetric(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "unavailable";
  }
  return value;
}

function formatQuoteImpact(value: string | undefined): string {
  if (value === undefined || value === "") {
    return "unavailable";
  }
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return value;
  }
  return parsed.toFixed(6);
}

function WalletTable({ wallets, showRank = false }: { wallets: HtisWallet[]; showRank?: boolean }) {
  return (
    <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
      <table className="terminal-table w-full text-left text-sm">
        <thead className="font-mono text-xs uppercase text-terminal-muted">
          <tr>
            {showRank ? <th className="px-4 py-3">Rank</th> : null}
            <th className={showRank ? undefined : "px-4 py-3"}>Wallet</th>
            <th>Status</th>
            <th>Complete</th>
            <th>Realized PnL</th>
            <th>Win rate</th>
            <th>Trades</th>
            <th>Classifications</th>
            <th>Reputation</th>
            <th>Profitable</th>
          </tr>
        </thead>
        <tbody>
          {wallets.map((wallet) => {
            const perf = wallet.performance;
            const profitable =
              perf?.profitable === true &&
              perf.includes_unrealized_only !== true &&
              wallet.data_complete
                ? "yes"
                : "no";
            return (
              <tr key={wallet.id} className="border-t border-terminal-line">
                {showRank ? <td className="px-4 py-2 font-mono">{wallet.rank ?? "—"}</td> : null}
                <td className={`font-mono text-xs ${showRank ? "" : "px-4 py-2"}`} title={wallet.address}>
                  <Link href={`/wallets/${wallet.address}`} className="text-terminal-accent">
                    {shortAddress(wallet.address)}
                  </Link>
                  {wallet.label ? (
                    <span className="ml-2 text-terminal-muted">{wallet.label}</span>
                  ) : null}
                </td>
                <td>{wallet.reconstruction_status}</td>
                <td>{wallet.data_complete ? "yes" : "incomplete"}</td>
                <td className="font-mono">{formatUsd(perf?.realized_pnl_usd)}</td>
                <td className="font-mono">{formatMetric(perf?.win_rate)}</td>
                <td className="font-mono">{perf?.trade_count ?? "unavailable"}</td>
                <td className="wrap font-mono text-xs">
                  {(wallet.classifications || []).join(", ") || "—"}
                </td>
                <td className="font-mono">{wallet.reputation_score ?? "unscored"}</td>
                <td>{profitable}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

async function SectionBody({ slug, emptyReason }: { slug: string; emptyReason: string }) {
  try {
    if (slug === "scanner") {
      const [scan, pairs] = await Promise.all([fetchMcieScanner(), fetchPairs()]);
      if (scan.tokens.length === 0 && pairs.pairs.length === 0) {
        return (
          <EmptyState
            title="Live Token Scanner"
            detail={scan.empty_reason || emptyReason}
          />
        );
      }
      return (
        <div className="space-y-4">
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Token</th>
                  <th>Mint / contract</th>
                  <th>Price USD</th>
                  <th>Volume 60m</th>
                  <th>Liquidity USD</th>
                  <th>Top 10 ex-infra</th>
                  <th>Mint revoked</th>
                  <th>Verdict</th>
                  <th>Opportunity</th>
                </tr>
              </thead>
              <tbody>
                {scan.tokens.map((token) => {
                  const top10 = token.holder_distribution?.top10_pct_ex_infra;
                  return (
                    <tr key={token.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        <Link href={`/tokens/${token.address}`} className="text-terminal-accent">
                          {tokenLabel(token.symbol, token.name, token.address)}
                        </Link>
                      </td>
                      <td className="font-mono text-xs" title={token.address}>
                        <Link href={`/tokens/${token.address}`}>{shortAddress(token.address)}</Link>
                      </td>
                      <td className="font-mono">{formatUsd(token.price_usd)}</td>
                      <td className="font-mono">{formatUsd(token.volume_60m_usd)}</td>
                      <td className="font-mono">{formatUsd(token.liquidity_usd)}</td>
                      <td className="font-mono">
                        {typeof top10 === "string" ? `${(Number(top10) * 100).toFixed(2)}%` : "unverified"}
                      </td>
                      <td>
                        {token.mint_authority_revoked === null
                          ? "unverified"
                          : token.mint_authority_revoked
                            ? "yes"
                            : "no"}
                      </td>
                      <td className="font-mono uppercase">{token.verdict}</td>
                      <td className="font-mono">
                        {token.opportunity_status === "scored" && token.opportunity_score
                          ? token.opportunity_score
                          : token.opportunity_status || "unscored"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Pair</th>
                  <th>Venue</th>
                  <th>Base</th>
                  <th>Quote</th>
                  <th>Chain</th>
                </tr>
              </thead>
              <tbody>
                {pairs.pairs.map((pair) => (
                  <tr key={pair.id} className="border-t border-terminal-line">
                    <td className="px-4 py-2 font-mono text-xs">
                      <Link href={`/pairs/${pair.pair_address}`} className="text-terminal-accent">
                        {pair.pair_address}
                      </Link>
                    </td>
                    <td>{pair.venue}</td>
                    <td>{pair.base_symbol || pair.base_address.slice(0, 8)}</td>
                    <td>{pair.quote_symbol || pair.quote_address.slice(0, 8)}</td>
                    <td>{pair.chain}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      );
    }

    if (slug === "launches") {
      const data = await fetchMcieLaunches();
      if (data.launches.length === 0) {
        return <EmptyState title="New Token Launches" detail={data.empty_reason || emptyReason} />;
      }
      return (
        <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
          <table className="terminal-table w-full text-left text-sm">
            <thead className="font-mono text-xs uppercase text-terminal-muted">
              <tr>
                <th className="px-4 py-3">Token</th>
                <th>Launchpad</th>
                <th>Mint</th>
                <th>Deployer</th>
                <th>Migration</th>
                <th>Verdict</th>
                <th>Mint revoked</th>
              </tr>
            </thead>
            <tbody>
              {data.launches.map((launch) => (
                <tr key={launch.id} className="border-t border-terminal-line">
                  <td className="px-4 py-2">
                    <Link href={`/tokens/${launch.token_address}`} className="text-terminal-accent">
                      {tokenLabel(launch.symbol, launch.name, launch.token_address)}
                    </Link>
                  </td>
                  <td>{launch.launchpad}</td>
                  <td className="font-mono text-xs" title={launch.token_address}>
                    <Link href={`/tokens/${launch.token_address}`}>
                      {shortAddress(launch.token_address)}
                    </Link>
                  </td>
                  <td className="font-mono text-xs" title={launch.deployer ?? undefined}>
                    {launch.deployer ? (
                      <Link href={`/wallets/${launch.deployer}`} className="text-terminal-accent">
                        {shortAddress(launch.deployer)}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td>{launch.migration?.status ?? "unverified"}</td>
                  <td className="font-mono uppercase">{launch.verdict ?? "pending"}</td>
                  <td>
                    {launch.mint_authority_revoked === null
                      ? "unverified"
                      : launch.mint_authority_revoked
                        ? "yes"
                        : "no"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    if (slug === "security") {
      const [data, screening] = await Promise.all([fetchMcieSecurity(), fetchScreening()]);
      if (data.tokens.length === 0) {
        return <EmptyState title="Token Security Intelligence" detail={data.empty_reason || emptyReason} />;
      }
      return (
        <div className="space-y-4">
          <pre className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel p-4 font-mono text-xs text-terminal-muted">
            {JSON.stringify(screening.thresholds, null, 2)}
          </pre>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Token</th>
                  <th>Verdict</th>
                  <th>Mint</th>
                  <th>Freeze</th>
                  <th>Holders</th>
                  <th>LP lock/burn</th>
                  <th>Sellability</th>
                  <th>Unverified</th>
                </tr>
              </thead>
              <tbody>
                {data.tokens.map((token) => {
                  const checks = token.security_assessment?.checks ?? {};
                  const label = (key: string) => checks[key]?.status ?? "unverified";
                  return (
                    <tr key={token.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        <Link href={`/tokens/${token.address}`} className="text-terminal-accent">
                          {tokenLabel(token.symbol, token.name, token.address)}
                        </Link>
                      </td>
                      <td className="font-mono uppercase">{token.verdict}</td>
                      <td>{label("mint_authority")}</td>
                      <td>{label("freeze_authority")}</td>
                      <td>{label("holder_concentration")}</td>
                      <td>{label("lp_lock_or_burn")}</td>
                      <td>{label("sellability")}</td>
                      <td className="wrap font-mono text-xs">
                        {(token.screening?.unverified ?? []).join(", ") || "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      );
    }

    if (slug === "smart-money") {
      const data = await fetchHtisSmartMoney();
      if (data.wallets.length === 0) {
        return <EmptyState title="Smart-Money Tracker" detail={data.empty_reason || emptyReason} />;
      }
      return (
        <div className="space-y-4">
          <p className="text-sm text-terminal-muted">
            Qualified wallets come from complete realized reconstruction. Open a wallet to inspect
            rankings, graph membership, and incomplete-history flags.
          </p>
          <WalletTable wallets={data.wallets} showRank />
        </div>
      );
    }

    if (slug === "wallets") {
      const [data, clusters] = await Promise.all([fetchHtisWallets(), fetchWieClusters()]);
      if (data.wallets.length === 0) {
        return <EmptyState title="Wallet Intelligence" detail={data.empty_reason || emptyReason} />;
      }
      return (
        <div className="space-y-4">
          <WalletTable wallets={data.wallets} />
          {clusters.clusters.length === 0 ? (
            <EmptyState
              title="Wallet clusters"
              detail={clusters.empty_reason || "No wallet clusters have been persisted yet."}
            />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Cluster</th>
                    <th>Type</th>
                    <th>Confidence</th>
                    <th>Members</th>
                    <th>Fingerprint / method</th>
                  </tr>
                </thead>
                <tbody>
                  {clusters.clusters.map((cluster) => (
                    <tr key={cluster.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono text-xs">{cluster.name}</td>
                      <td>{cluster.cluster_type}</td>
                      <td>{cluster.confidence}</td>
                      <td className="font-mono">{cluster.member_count}</td>
                      <td className="text-terminal-muted">{cluster.method}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (slug === "graph") {
      const [graph, clusters] = await Promise.all([fetchWieGraph("weak"), fetchWieClusters("weak")]);
      if (graph.edges.length === 0 && clusters.clusters.length === 0) {
        return (
          <EmptyState
            title="Wallet Relationship Graph"
            detail={graph.empty_reason || emptyReason}
          />
        );
      }
      return <RelationshipGraph initialGraph={graph} clusters={clusters.clusters} />;
    }

    if (slug === "traders") {
      const data = await fetchHtisRankings();
      if (data.rankings.length === 0) {
        return <EmptyState title="Trader Rankings" detail={data.empty_reason || emptyReason} />;
      }
      return (
        <div className="space-y-4">
          <p className="text-sm text-terminal-muted">
            Rankings use reconstructed realized PnL only. Unrealized gains are excluded. Wallet
            rows open the profile, relationship graph, and smart-money tracker.
          </p>
          <WalletTable wallets={data.rankings} showRank />
        </div>
      );
    }

    if (slug === "strategies") {
      const [strategies, comparison, regime, signals, opportunities, attribution] = await Promise.all(
        [
          fetchMseStrategies(),
          fetchMseComparison(),
          fetchMseRegime(),
          fetchMseSignals(),
          fetchMseOpportunities(),
          fetchTaeAttribution("strategy"),
        ],
      );
      if (strategies.strategies.length === 0) {
        return (
          <EmptyState
            title="Strategy Management"
            detail={strategies.empty_reason || emptyReason}
          />
        );
      }
      return (
        <div className="space-y-4">
          <section className="grid gap-3 md:grid-cols-3">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Market regime</p>
              <p className="mt-2 text-lg">{regime.regime}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                confidence {regime.confidence ?? "unavailable"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Validated ranks</p>
              <p className="mt-2 text-lg">{comparison.validated}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                insufficient sample {comparison.insufficient_sample}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Opportunity scores</p>
              <p className="mt-2 text-lg">
                {opportunities.opportunities.filter((row) => row.opportunity_status === "scored").length}
              </p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                blocked{" "}
                {
                  opportunities.opportunities.filter((row) => row.opportunity_status === "blocked")
                    .length
                }
              </p>
            </div>
          </section>
          <p className="text-sm text-terminal-muted">{comparison.guardrail}</p>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Strategy</th>
                  <th>Family</th>
                  <th>Enabled</th>
                  <th>Regime</th>
                  <th>State</th>
                  <th>Rank</th>
                  <th>Confidence</th>
                  <th>Sample</th>
                </tr>
              </thead>
              <tbody>
                {strategies.strategies.map((strategy) => {
                  const history = strategy.performance_history || {};
                  const sample =
                    typeof history.sample_size === "number" ? String(history.sample_size) : "0";
                  return (
                    <tr key={strategy.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">{strategy.name}</td>
                      <td>{strategy.family}</td>
                      <td>{strategy.is_enabled ? "yes" : "no"}</td>
                      <td>{strategy.market_regime}</td>
                      <td>{strategy.evaluation_state}</td>
                      <td className="font-mono">{strategy.comparison_rank ?? "—"}</td>
                      <td className="font-mono">{strategy.confidence_score ?? "unscored"}</td>
                      <td className="font-mono">{sample}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="grid gap-3 lg:grid-cols-3">
            {strategies.strategies.map((strategy) => (
              <pre
                key={`${strategy.id}-rules`}
                className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel p-4 font-mono text-xs text-terminal-muted"
              >
                {JSON.stringify(
                  {
                    name: strategy.name,
                    entry_rules: strategy.entry_rules,
                    exit_rules: strategy.exit_rules,
                    sizing_rules: strategy.sizing_rules,
                    risk_params: strategy.risk_params,
                    realized_pnl: strategy.realized_pnl,
                  },
                  null,
                  2,
                )}
              </pre>
            ))}
          </div>
          <TaeAttributionTable
            title="TAE strategy attribution"
            rows={attribution.rows}
            empty="Strategy attribution stays insufficient_sample until verified closed trades exist."
          />
          {signals.signals.length === 0 ? (
            <EmptyState title="Strategy signals" detail={signals.empty_reason || emptyReason} />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Time</th>
                    <th>Strategy</th>
                    <th>Token</th>
                    <th>Direction</th>
                    <th>Confidence</th>
                    <th>Reasons</th>
                  </tr>
                </thead>
                <tbody>
                  {signals.signals.map((signal) => (
                    <tr key={signal.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono text-xs">{signal.emitted_at}</td>
                      <td>{signal.strategy}</td>
                      <td className="font-mono text-xs">
                        {signal.symbol || (signal.address ? shortAddress(signal.address) : "—")}
                      </td>
                      <td>{signal.direction}</td>
                      <td className="font-mono">{signal.confidence ?? "—"}</td>
                      <td className="wrap font-mono text-xs">
                        {(signal.payload?.reasons ?? []).join(", ") || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {opportunities.opportunities.length === 0 ? (
            <EmptyState
              title="Opportunity scores"
              detail={opportunities.empty_reason || emptyReason}
            />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Token</th>
                    <th>Verdict</th>
                    <th>Status</th>
                    <th>Score</th>
                    <th>Reasons</th>
                  </tr>
                </thead>
                <tbody>
                  {opportunities.opportunities.map((row) => (
                    <tr key={row.token_id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        {tokenLabel(row.symbol, row.name, row.address)}
                      </td>
                      <td className="font-mono uppercase">{row.verdict}</td>
                      <td>{row.opportunity_status}</td>
                      <td className="font-mono">{row.opportunity_score ?? "blocked"}</td>
                      <td className="wrap font-mono text-xs">
                        {(row.opportunity_detail?.reasons ?? []).join(", ") || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (slug === "chains") {
      const [data, health, checkpoints, analytics] = await Promise.all([
        fetchChains(),
        fetchAdapterHealth(),
        fetchCheckpoints(),
        fetchChainAnalytics(),
      ]);
      const healthBySlug = Object.fromEntries(health.adapters.map((row) => [row.slug, row]));
      return (
        <div className="space-y-4">
          <section className="grid gap-3 md:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Adapters up</p>
              <p className="mt-2 text-lg">{analytics.adapters_up}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Production priority</p>
              <p className="mt-2 text-lg">{analytics.production_priority}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Registered chains</p>
              <p className="mt-2 text-lg">{analytics.chains.length}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Ingested tokens</p>
              <p className="mt-2 text-lg">
                {analytics.chains.reduce((sum, row) => sum + row.token_count, 0)}
              </p>
            </div>
          </section>
          <p className="text-sm text-terminal-muted">{analytics.note}</p>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Chain</th>
                  <th>Family</th>
                  <th>Adapter</th>
                  <th>Tokens</th>
                  <th>Pairs</th>
                  <th>Launches</th>
                  <th>Volume 60m</th>
                  <th>Liquidity</th>
                  <th>Execution</th>
                  <th>Latest ref</th>
                </tr>
              </thead>
              <tbody>
                {analytics.chains.map((chain) => (
                  <tr key={chain.id} className="border-t border-terminal-line">
                    <td className="px-4 py-2">
                      {chain.name}
                      {chain.is_production_priority ? (
                        <span className="ml-2 font-mono text-xs text-terminal-accent">priority</span>
                      ) : null}
                    </td>
                    <td>{chain.family}</td>
                    <td className="text-terminal-muted">
                      {healthBySlug[chain.slug]?.status || chain.adapter_status}
                    </td>
                    <td className="font-mono">{chain.token_count}</td>
                    <td className="font-mono">{chain.pair_count}</td>
                    <td className="font-mono">{chain.launch_count}</td>
                    <td className="font-mono">
                      {chain.volume_state === "sampled" ? formatUsd(chain.volume_60m_usd) : "unavailable"}
                    </td>
                    <td className="font-mono">
                      {chain.liquidity_state === "sampled"
                        ? formatUsd(chain.liquidity_usd)
                        : "unavailable"}
                    </td>
                    <td className="font-mono text-xs">
                      {chain.execution_supported ? "supported" : "readiness only"}
                    </td>
                    <td className="font-mono text-xs">
                      {healthBySlug[chain.slug]?.latest_ref || chain.latest_ref || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Chain</th>
                  <th>Native</th>
                  <th>Enabled</th>
                  <th>Priority</th>
                </tr>
              </thead>
              <tbody>
                {data.chains.map((chain) => (
                  <tr key={chain.id} className="border-t border-terminal-line">
                    <td className="px-4 py-2">{chain.name}</td>
                    <td className="font-mono">{chain.native_symbol}</td>
                    <td>{chain.is_enabled ? "yes" : "no"}</td>
                    <td>{chain.is_production_priority ? "solana-priority" : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Checkpoint</th>
                  <th>Worker</th>
                  <th>Cursor</th>
                  <th>Heartbeat</th>
                </tr>
              </thead>
              <tbody>
                {checkpoints.checkpoints.map((row) => (
                  <tr key={`${row.worker_name}-${row.chain_slug}`} className="border-t border-terminal-line">
                    <td className="px-4 py-2">{row.chain_slug}</td>
                    <td>{row.worker_name}</td>
                    <td className="font-mono text-xs">{row.cursor}</td>
                    <td className="font-mono text-xs">{row.heartbeat_at ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      );
    }

    if (slug === "alerts") {
      const status = await fetchAalStatus();
      return <AlertsCenter initial={status} />;
    }

    if (slug === "audit") {
      return <AuditLog emptyReason={emptyReason} />;
    }

    if (slug === "monitoring") {
      const [health, status] = await Promise.all([fetchAalHealth(), fetchAalStatus()]);
      return <SystemHealth health={health} status={status} />;
    }

    if (slug === "settings") {
      const [config, readiness, deployment] = await Promise.all([
        fetchPublicConfig(),
        fetchDeploymentReadiness(),
        fetchDeploymentStatus(),
      ]);
      return (
        <div className="space-y-4">
          <SystemConfig config={config} />
          <LiveReadinessGate readiness={readiness} />
          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Production deployment status</h3>
            <p className="mt-2 text-sm text-terminal-muted">{deployment.note}</p>
            <dl className="mt-3 grid gap-2 md:grid-cols-3">
              <div>
                <dt className="font-mono text-xs text-terminal-muted">Environment</dt>
                <dd className="text-sm">{deployment.environment}</dd>
              </div>
              <div>
                <dt className="font-mono text-xs text-terminal-muted">Restart policy</dt>
                <dd className="text-sm">{deployment.restart_policy}</dd>
              </div>
              <div>
                <dt className="font-mono text-xs text-terminal-muted">Reconciliation</dt>
                <dd className="text-sm">
                  {deployment.last_reconciliation_balanced === null
                    ? "unavailable"
                    : deployment.last_reconciliation_balanced
                      ? "balanced"
                      : "mismatched"}
                </dd>
              </div>
            </dl>
          </section>
        </div>
      );
    }

    if (slug === "trading") {
      const [status, proposals, rme, mle, readiness] = await Promise.all([
        fetchMaeStatus(),
        fetchMaeProposals(),
        fetchRmeStatus(),
        fetchMleStatus(),
        fetchDeploymentReadiness(),
      ]);
      return (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Operational mode</p>
              <p className="mt-2 text-lg">{rme.mode}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">MAE runtime</p>
              <p className="mt-2 text-lg">{status.runtime_status}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Grok configured</p>
              <p className="mt-2 text-lg">{status.grok_configured ? "yes" : "no"}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Trade proposals</p>
              <p className="mt-2 text-lg">{status.counts.proposals ?? 0}</p>
            </div>
          </div>
          <p className="text-sm text-terminal-muted">{status.note}</p>
          <p className="text-sm text-terminal-muted">{rme.note}</p>
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">MLE heartbeat</p>
              <p className="mt-2 text-lg">{mle.heartbeat_ok ? "fresh" : "stale"}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Live broadcast</p>
              <p className="mt-2 text-lg">{mle.broadcast_allowed ? "allowed" : "blocked"}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Live orders</p>
              <p className="mt-2 text-lg">{mle.counts.live_orders ?? 0}</p>
            </div>
          </div>
          <p className="text-sm text-terminal-muted">{mle.note}</p>
          {mle.gate_reasons.length > 0 ? (
            <p className="font-mono text-xs text-terminal-muted">{mle.gate_reasons.join(" · ")}</p>
          ) : null}
          <LiveReadinessGate readiness={readiness} />
          <RiskControls mode={rme.mode} />
          {proposals.proposals.length === 0 ? (
            <EmptyState
              title="Trade proposals"
              detail={proposals.empty_reason || emptyReason}
            />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Token</th>
                    <th>Side</th>
                    <th>Score</th>
                    <th>Status</th>
                    <th>Mode</th>
                  </tr>
                </thead>
                <tbody>
                  {proposals.proposals.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">{tokenLabel(row.symbol, null, row.address)}</td>
                      <td className="font-mono uppercase">{row.side}</td>
                      <td className="font-mono">{row.analyst_score ?? "—"}</td>
                      <td>{row.status}</td>
                      <td>{row.mode}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (slug === "agents") {
      const [status, decisions, executions] = await Promise.all([
        fetchMaeStatus(),
        fetchMaeDecisions(),
        fetchMaeExecutions(),
      ]);
      return (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Runtime</p>
              <p className="mt-2 text-lg">{status.runtime_status}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Heartbeat</p>
              <p className="mt-2 text-lg">{status.heartbeat_ok ? "fresh" : "stale"}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Tokens used</p>
              <p className="mt-2 text-lg">{status.costs.total_tokens}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">API cost USD</p>
              <p className="mt-2 text-lg">
                {status.costs.cost_available ? status.costs.cost_usd : "unavailable"}
              </p>
            </div>
          </div>
          <p className="text-sm text-terminal-muted">{status.note}</p>
          <div className="grid gap-3 md:grid-cols-3">
            {status.agents.map((agent) => (
              <div key={agent.name} className="rounded border border-terminal-line bg-terminal-panel p-4">
                <p className="font-mono text-xs uppercase text-terminal-accent">{agent.name}</p>
                <p className="mt-2 text-sm">{agent.status}</p>
                <p className="mt-1 font-mono text-xs text-terminal-muted">
                  {agent.last_seen_at ?? "no heartbeat yet"}
                </p>
              </div>
            ))}
          </div>
          {decisions.decisions.length === 0 ? (
            <EmptyState
              title="Agent decisions"
              detail={decisions.empty_reason || status.empty_reason || emptyReason}
            />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Agent</th>
                    <th>Token</th>
                    <th>Decision</th>
                    <th>Score</th>
                    <th>Provenance</th>
                    <th>Model</th>
                    <th>When</th>
                  </tr>
                </thead>
                <tbody>
                  {decisions.decisions.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono uppercase">{row.agent_name}</td>
                      <td>{row.address ? tokenLabel(row.symbol, null, row.address) : "—"}</td>
                      <td>{row.decision}</td>
                      <td className="font-mono">{row.score ?? "—"}</td>
                      <td className="font-mono text-xs">
                        {String(row.provenance.source ?? "unknown")}
                        {row.provenance.fallback ? " · fallback" : ""}
                      </td>
                      <td className="font-mono text-xs">{row.model_name ?? "none"}</td>
                      <td className="font-mono text-xs">{row.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {executions.executions.length > 0 ? (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Execution</th>
                    <th>Token</th>
                    <th>Status</th>
                    <th>Fallback</th>
                    <th>Cache</th>
                    <th>Tokens</th>
                    <th>Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {executions.executions.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono uppercase">{row.agent_name}</td>
                      <td>{row.address ? tokenLabel(row.symbol, null, row.address) : "—"}</td>
                      <td>{row.status}</td>
                      <td>{row.used_fallback ? "yes" : "no"}</td>
                      <td>{row.cache_hit ? "hit" : "miss"}</td>
                      <td className="font-mono">
                        {(row.prompt_tokens ?? 0) + (row.completion_tokens ?? 0)}
                      </td>
                      <td className="font-mono">{row.cost_usd ?? "unavailable"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </div>
      );
    }

    if (slug === "risk") {
      const [status, assessments, stops, trailing, signer, readiness] = await Promise.all([
        fetchRmeStatus(),
        fetchRmeAssessments(),
        fetchRmeStops(),
        fetchRmeTrailing(),
        fetchRmeSigner(),
        fetchDeploymentReadiness(),
      ]);
      return (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Mode</p>
              <p className="mt-2 text-lg">{status.mode}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Exposure USD</p>
              <p className="mt-2 text-lg">
                {status.exposure.exposure_available
                  ? (status.exposure.exposure_usd ?? "0")
                  : "unavailable"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Capital USD</p>
              <p className="mt-2 text-lg">
                {status.exposure.capital_available
                  ? status.exposure.capital_usd
                  : "unavailable"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Signer</p>
              <p className="mt-2 text-lg">{signer.status}</p>
            </div>
          </div>
          <p className="text-sm text-terminal-muted">{status.note}</p>
          <p className="text-sm text-terminal-muted">{signer.note}</p>
          <LiveReadinessGate readiness={readiness} />
          <RiskControls mode={status.mode} />
          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Deterministic limits</h3>
            <pre className="mt-3 overflow-x-auto font-mono text-xs text-terminal-muted">
              {JSON.stringify(status.limits, null, 2)}
            </pre>
          </section>
          {assessments.assessments.length === 0 ? (
            <EmptyState
              title="Risk assessments"
              detail={assessments.empty_reason || emptyReason}
            />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Token</th>
                    <th>Phase</th>
                    <th>Decision</th>
                    <th>Size USD</th>
                    <th>Assessed</th>
                  </tr>
                </thead>
                <tbody>
                  {assessments.assessments.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        {row.address
                          ? tokenLabel(row.symbol, null, row.address)
                          : (row.token_id ?? "unscoped")}
                      </td>
                      <td className="font-mono">{row.phase}</td>
                      <td>{row.decision}</td>
                      <td className="font-mono">{row.sized_usd ?? "—"}</td>
                      <td className="font-mono text-xs">{row.assessed_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {stops.events.length === 0 ? (
            <EmptyState title="Stop-loss events" detail={stops.empty_reason || "No stop-loss events are recorded."} />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Position</th>
                    <th>Status</th>
                    <th>Trigger price</th>
                    <th>Triggered</th>
                  </tr>
                </thead>
                <tbody>
                  {stops.events.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono text-xs">{row.position_id}</td>
                      <td>{row.status}</td>
                      <td className="font-mono">{row.trigger_price_usd ?? "unavailable"}</td>
                      <td className="font-mono text-xs">{row.triggered_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {trailing.events.length === 0 ? (
            <EmptyState
              title="Trailing-stop events"
              detail={trailing.empty_reason || "No trailing-stop events are recorded."}
            />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Position</th>
                    <th>Event</th>
                    <th>Trail</th>
                    <th>High water</th>
                  </tr>
                </thead>
                <tbody>
                  {trailing.events.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono text-xs">{row.position_id}</td>
                      <td>{row.event_type}</td>
                      <td className="font-mono">{row.trail_pct ?? "—"}</td>
                      <td className="font-mono">{row.high_water_mark_usd ?? "unavailable"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (slug === "backtesting") {
      const [status, backtests, replays] = await Promise.all([
        fetchHreStatus(),
        fetchHreBacktests(),
        fetchHreReplays(),
      ]);
      return (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Coverage</p>
              <p className="mt-2 text-lg">{status.coverage.sufficient ? "sufficient" : "insufficient"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                priced rows {status.coverage.priced_rows} · tokens {status.coverage.priced_tokens}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Observation window</p>
              <p className="mt-2 text-sm">
                {status.coverage.first_observed_at ?? "unavailable"} →{" "}
                {status.coverage.last_observed_at ?? "unavailable"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Backtests</p>
              <p className="mt-2 text-lg">{status.counts.backtests}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">label simulated</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">HRE heartbeat</p>
              <p className="mt-2 text-lg">{status.heartbeat_ok ? "fresh" : "stale"}</p>
            </div>
          </div>
          <p className="text-sm text-terminal-muted">{status.note}</p>
          <p className="text-sm text-terminal-muted">{status.coverage.note}</p>
          {status.coverage.reasons.length > 0 ? (
            <ul className="list-disc space-y-1 pl-5 text-sm text-terminal-muted">
              {status.coverage.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          ) : null}
          <HreControls />
          {replays.replays.length > 0 ? (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Replay</th>
                    <th>Status</th>
                    <th>Events</th>
                    <th>Label</th>
                  </tr>
                </thead>
                <tbody>
                  {replays.replays.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono text-xs">{row.id}</td>
                      <td>{row.status}</td>
                      <td className="font-mono">{String(row.summary.events ?? "unavailable")}</td>
                      <td>{row.result_label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="Historical replay" detail={replays.empty_reason || emptyReason} />
          )}
          {backtests.backtests.length === 0 ? (
            <EmptyState title="Historical backtesting" detail={backtests.empty_reason || emptyReason} />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Kind</th>
                    <th>Family</th>
                    <th>Status</th>
                    <th>Label</th>
                    <th>Simulated PnL</th>
                    <th>Finished</th>
                    <th>Sample</th>
                  </tr>
                </thead>
                <tbody>
                  {backtests.backtests.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line align-top">
                      <td className="px-4 py-2">{row.kind}</td>
                      <td>{String(row.params.family ?? row.metrics?.family ?? "—")}</td>
                      <td>{row.status}</td>
                      <td>{row.result_label}</td>
                      <td className="font-mono">
                        {row.metrics && row.metrics.simulated_pnl_usd
                          ? String(row.metrics.simulated_pnl_usd)
                          : "unavailable"}
                      </td>
                      <td className="font-mono text-xs">
                        {row.finished_at ? row.finished_at.replace("T", " ").slice(0, 19) : "unavailable"}
                      </td>
                      <td className="wrap max-w-md py-2 font-mono text-xs">
                        {backtestSample(row)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (slug === "paper") {
      const [paper, shadow] = await Promise.all([fetchHrePaper(), fetchHreShadow()]);
      return (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Paper cash</p>
              <p className="mt-2 text-lg">{paper.account.cash_usd ?? "unavailable"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                {paper.account.capital_source} · label paper
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Paper equity</p>
              <p className="mt-2 text-lg">{paper.account.equity_usd ?? "unavailable"}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Paper realized PnL</p>
              <p className="mt-2 text-lg">
                {paper.account.paper_realized_pnl_usd ?? "unavailable"}
              </p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">never live profit</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Shadow PnL</p>
              <p className="mt-2 text-lg">{shadow.simulated_pnl_usd ?? "unavailable"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                qualified wallets {shadow.qualified_wallets} · label shadow
              </p>
            </div>
          </div>
          <p className="text-sm text-terminal-muted">{paper.note}</p>
          {paper.positions.length > 0 ? (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Paper position</th>
                    <th>Quantity</th>
                    <th>Entry</th>
                    <th>Label</th>
                  </tr>
                </thead>
                <tbody>
                  {paper.positions.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        {row.address ? tokenLabel(row.symbol, null, row.address) : row.id}
                      </td>
                      <td className="font-mono">{row.quantity}</td>
                      <td className="font-mono">{row.avg_entry_price_usd ?? "unavailable"}</td>
                      <td>{row.result_label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          {paper.trades.length === 0 ? (
            <EmptyState title="Paper trading" detail={paper.empty_reason || emptyReason} />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Paper trade</th>
                    <th>Status</th>
                    <th>Fill</th>
                    <th>Fees</th>
                    <th>Label</th>
                  </tr>
                </thead>
                <tbody>
                  {paper.trades.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        {row.side} · {row.executed_at}
                      </td>
                      <td>{row.status}</td>
                      <td className="font-mono">{row.simulated_fill_price_usd ?? "unavailable"}</td>
                      <td className="font-mono">{row.fees_usd ?? "unavailable"}</td>
                      <td>{row.result_label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {shadow.trades.length === 0 ? (
            <EmptyState title="Shadow portfolio" detail={shadow.empty_reason || emptyReason} />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Shadow trade</th>
                    <th>Status</th>
                    <th>Fill</th>
                    <th>Label</th>
                  </tr>
                </thead>
                <tbody>
                  {shadow.trades.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">{row.side}</td>
                      <td>{row.status}</td>
                      <td className="font-mono">{row.simulated_fill_price_usd ?? "unavailable"}</td>
                      <td>{row.result_label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (slug === "positions") {
      const data = await fetchMlePositions();
      return (
        <div className="space-y-4">
          {data.live.length === 0 ? (
            <EmptyState title="Live positions" detail={data.empty_reason || emptyReason} />
          ) : (
            <PositionTable rows={data.live} />
          )}
          <div>
            <h3 className="text-sm font-semibold">Paper positions</h3>
            <p className="mt-1 text-sm text-terminal-muted">
              Paper positions are labeled paper and are never live fills.
            </p>
          </div>
          {data.paper.length === 0 ? (
            <EmptyState title="Paper positions" detail="No paper positions are open." />
          ) : (
            <PositionTable rows={data.paper} />
          )}
        </div>
      );
    }

    if (slug === "history") {
      const [orders, receipts, tae] = await Promise.all([
        fetchMleOrders(),
        fetchMleReceipts(),
        fetchTaeStatus(),
      ]);
      return (
        <div className="space-y-4">
          <TaeBookPanel title="Live costs and slippage" book={tae.books.live} />
          {orders.orders.length === 0 ? (
            <EmptyState title="Trade history" detail={orders.empty_reason || emptyReason} />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Token</th>
                    <th>Chain</th>
                    <th>Side</th>
                    <th>Status</th>
                    <th>Label</th>
                    <th>Tx</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.orders.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">{row.symbol ?? "—"}</td>
                      <td>{row.chain}</td>
                      <td>{row.side}</td>
                      <td>{row.status}</td>
                      <td>{row.result_label}</td>
                      <td className="font-mono text-xs">{row.tx_hash ?? "unavailable"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {receipts.receipts.length === 0 ? (
            <EmptyState
              title="Receipts"
              detail={receipts.empty_reason || "No transaction receipts are recorded."}
            />
          ) : (
            <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Signature</th>
                    <th>Status</th>
                    <th>Label</th>
                  </tr>
                </thead>
                <tbody>
                  {receipts.receipts.map((row) => (
                    <tr key={row.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2 font-mono text-xs">{row.tx_hash}</td>
                      <td>{row.confirmation_status}</td>
                      <td>{row.result_label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (slug === "portfolio") {
      const [data, quote, mle, tae] = await Promise.all([
        fetchPortfolio(),
        fetchMleQuote(),
        fetchMleStatus(),
        fetchTaeStatus(),
      ]);
      return (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Live PnL</p>
              <p className="mt-2 text-lg">
                {data.pnl_available ? (data.pnl ?? "available") : "unavailable"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Live positions</p>
              <p className="mt-2 text-lg">{data.live_positions ?? 0}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Broadcast</p>
              <p className="mt-2 text-lg">{mle.broadcast_allowed ? "allowed" : "blocked"}</p>
            </div>
          </div>
          <p className="text-sm text-terminal-muted">{data.empty_reason}</p>
          <TaeBookPanel title="Live book" book={tae.books.live} />
          <TaeBookPanel title="Paper book" book={tae.books.paper} />
          <TaeBookPanel title="Shadow book" book={tae.books.shadow} />
          <TaeBookPanel title="Simulated book" book={tae.books.simulated} />
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Jupiter quote preview</p>
            <p className="mt-2 text-sm">
              {quote.available
                ? `${quote.venue ?? "jupiter"} SOL to USDC out ${quote.out_amount ?? "unavailable"} · impact ${formatQuoteImpact(quote.price_impact_pct)}`
                : quote.reason || "quote unavailable"}
            </p>
            <p className="mt-1 font-mono text-xs text-terminal-muted">
              {quote.result_label} · live fill {quote.live_fill ? "yes" : "no"}
            </p>
          </div>
          {(data.live_balances ?? []).length === 0 ? (
            <EmptyState
              title="Live balances"
              detail="No live chain balances are recorded. Missing balances are never invented."
            />
          ) : (
            <BalanceTable rows={data.live_balances ?? []} />
          )}
          {(data.paper_balances ?? []).length > 0 ? (
            <BalanceTable rows={data.paper_balances ?? []} />
          ) : null}
        </div>
      );
    }

    if (slug === "analytics") {
      const [tae, strategies, wallets, chains, agents] = await Promise.all([
        fetchTaeStatus(),
        fetchTaeAttribution("strategy"),
        fetchTaeAttribution("wallet"),
        fetchTaeAttribution("chain"),
        fetchTaeAgents(),
      ]);
      return (
        <div className="space-y-4">
          <p className="text-sm text-terminal-muted">{tae.note}</p>
          <p className="font-mono text-xs text-terminal-muted">
            heartbeat {tae.heartbeat_ok ? "fresh" : "stale"} · live PnL{" "}
            {tae.live_pnl_available ? "available" : "unavailable"}
          </p>
          <TaeBookPanel title="Live book" book={tae.books.live} />
          <TaeBookPanel title="Paper book" book={tae.books.paper} />
          <TaeBookPanel title="Shadow book" book={tae.books.shadow} />
          <TaeBookPanel title="Simulated book" book={tae.books.simulated} />
          <TaeAttributionTable
            title="Strategy attribution"
            rows={strategies.rows}
            empty="Strategy attribution stays insufficient_sample until verified closed trades exist."
          />
          <TaeAttributionTable
            title="Wallet-following attribution"
            rows={wallets.rows}
            empty="Wallet-following attribution stays insufficient_sample until qualified wallets produce shadow fills."
          />
          <TaeAttributionTable
            title="Chain attribution"
            rows={chains.rows}
            empty="Chain attribution stays insufficient_sample until verified closed trades exist."
          />
          <TaeAttributionTable
            title="Agent accuracy"
            rows={agents.agents}
            empty="Agent accuracy stays insufficient_sample until decisions link to downstream outcomes."
          />
        </div>
      );
    }
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Unable to load live backend data";
    return <EmptyState title="Backend unavailable" detail={detail} />;
  }

  return <EmptyState title="Awaiting live data" detail={emptyReason} />;
}
