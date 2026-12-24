import Link from "next/link";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import {
  fetchAalStatus,
  fetchDashboardStatus,
  fetchDeploymentReadiness,
  fetchHrePaper,
  fetchMaeStatus,
  fetchMseOpportunities,
  formatDashboardMetric,
  formatUsd,
  tokenLabel,
} from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function OverviewPage({
  searchParams,
}: {
  searchParams: Promise<{ chain?: string }>;
}) {
  const chain = (await searchParams).chain || "all";
  const loaded = await loadPage(async () => {
    const [dashboard, mae, opportunities, paper, alerts, readiness] = await Promise.all([
      fetchDashboardStatus(),
      fetchMaeStatus(),
      fetchMseOpportunities(),
      fetchHrePaper(),
      fetchAalStatus(),
      fetchDeploymentReadiness(),
    ]);
    return { dashboard, mae, opportunities, paper, alerts, readiness };
  });

  if (!loaded.data) {
    return <ErrorState title="Executive Overview" detail={loaded.error || "Backend unavailable"} retryHref="/" />;
  }

  const { dashboard, mae, opportunities, paper, alerts, readiness } = loaded.data;
  const scored = opportunities.opportunities.filter(
    (row) => row.opportunity_status === "scored" && (chain === "all" || row.chain === chain),
  );

  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Command"
        title="Executive Overview"
        detail={`Live platform state from persisted backend snapshots. Missing prices, scores, and live PnL stay unavailable. Chain filter ${chain}.`}
      />
      <Banner tone={readiness.ready ? "up" : "warn"}>
        Live readiness {readiness.ready ? "ready" : "blocked"} · mode {readiness.mode} · broadcast{" "}
        {readiness.live_broadcast_allowed ? "allowed" : "blocked"}
        {readiness.blocked_reasons.length ? ` · ${readiness.blocked_reasons.join(", ")}` : ""}
      </Banner>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi
          label="Market"
          value={String(dashboard.market.tokens)}
          hint={`${dashboard.market.reliable ? "reliable" : "unreliable"} · ${dashboard.market.pairs} pairs`}
        />
        <Kpi label="Opportunity scored" value={String(dashboard.scores.opportunity_scored)} hint={`blocked ${dashboard.scores.opportunity_blocked}`} />
        <Kpi label="Live PnL" value={formatDashboardMetric(dashboard.portfolio.live_pnl)} hint="never inferred from paper" />
        <Kpi label="Paper value" value={formatDashboardMetric(dashboard.portfolio.paper_value)} hint="label paper" />
      </section>
      <section className="rounded border border-border bg-card p-4">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-sm font-medium">Six-agent status</h2>
          <StatusBadge label={mae.runtime_status} />
        </div>
        <p className="mt-2 text-sm text-muted-foreground">
          Grok {mae.grok_configured ? "configured" : "unset"} · fallback remains labelled. Agents cannot sign or broadcast.
        </p>
        <div className="mt-3 grid gap-2 sm:grid-cols-3 xl:grid-cols-6">
          {mae.agents.map((agent) => (
            <Link key={agent.name} href={`/agents/${agent.name}`} className="rounded border border-border p-3">
              <p className="font-mono text-xs uppercase text-primary">{agent.name}</p>
              <p className="mt-1 text-sm">{agent.status}</p>
            </Link>
          ))}
        </div>
      </section>
      <section className="grid gap-3 lg:grid-cols-2">
        <div className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">High-conviction opportunities</h2>
          {scored.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">
              No scored opportunities. Fail-closed blocks stay blocked when MCIE or price evidence is missing.
            </p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {scored.slice(0, 6).map((row) => (
                <li key={row.token_id}>
                  <Link href={`/opportunities/${row.token_id}`} className="text-primary">
                    {tokenLabel(row.symbol, row.name, row.address)}
                  </Link>{" "}
                  <span className="font-mono">{row.opportunity_score}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Open paper positions</h2>
          <p className="mt-1 text-xs text-muted-foreground">PAPER TRADING BOOK — SIMULATED EXECUTION ONLY</p>
          {paper.positions.length === 0 ? (
            <EmptyState title="Paper positions" detail={paper.empty_reason || "No paper positions are open."} />
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {paper.positions.map((row) => (
                <li key={row.id} className="font-mono">
                  {row.symbol || row.address} · {row.quantity} · {row.result_label}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Live activity and alert feed</h2>
        {alerts.alerts.length === 0 ? (
          <p className="mt-3 text-sm text-muted-foreground">{alerts.empty_reason || "No alerts recorded."}</p>
        ) : (
          <ul className="mt-3 space-y-2 text-sm">
            {alerts.alerts.slice(0, 8).map((alert) => (
              <li key={alert.id}>
                <span className="font-mono text-xs uppercase text-warn">{alert.severity}</span> {alert.title}
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 font-mono text-xs text-muted-foreground">
          paper cash {formatUsd(paper.account.cash_usd)} · realized {formatUsd(paper.account.paper_realized_pnl_usd)} · never live profit
        </p>
      </section>
    </div>
  );
}
