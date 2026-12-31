import Link from "next/link";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import { SignalChart } from "@/components/ui/SignalChart";
import {
  fetchAalStatus,
  fetchCapitalStatus,
  fetchDashboardStatus,
  fetchDeploymentReadiness,
  fetchHrePaper,
  fetchMaeStatus,
  fetchMseOpportunities,
  fetchMseStrategies,
  formatDashboardMetric,
  formatUsd,
  tokenLabel,
} from "@/lib/api";
import { fetchRmeExposure, fetchTaePerformance } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

function money(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "unavailable";
  }
  return formatUsd(String(value));
}

function metric(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "unavailable";
  }
  if (typeof value === "object") {
    const record = value as { value?: unknown; state?: unknown; available?: unknown };
    if (record.available === false || record.value === null || record.value === undefined) {
      return typeof record.state === "string" ? record.state : "unavailable";
    }
    return metric(record.value);
  }
  return String(value);
}

export default async function OverviewPage({
  searchParams,
}: {
  searchParams: Promise<{ chain?: string }>;
}) {
  const chain = (await searchParams).chain || "all";
  const loaded = await loadPage(async () => {
    const [dashboard, mae, opportunities, paper, alerts, readiness, capital, paperPerf, exposure, strategies] =
      await Promise.all([
        fetchDashboardStatus(),
        fetchMaeStatus(),
        fetchMseOpportunities(),
        fetchHrePaper(),
        fetchAalStatus(),
        fetchDeploymentReadiness(),
        fetchCapitalStatus(),
        fetchTaePerformance("paper"),
        fetchRmeExposure(),
        fetchMseStrategies(),
      ]);
    return { dashboard, mae, opportunities, paper, alerts, readiness, capital, paperPerf, exposure, strategies };
  });

  if (!loaded.data) {
    return <ErrorState title="Executive Overview" detail={loaded.error || "Backend unavailable"} retryHref="/" />;
  }

  const { dashboard, mae, opportunities, paper, alerts, readiness, capital, paperPerf, exposure, strategies } =
    loaded.data;
  const scored = opportunities.opportunities.filter(
    (row) => row.opportunity_status === "scored" && (chain === "all" || row.chain === chain),
  );
  const accounting = capital.accounting;
  const daily = capital.daily;
  const chart = capital.compounding_events.map((row, index) => ({
    label: row.observed_at || String(index),
    value:
      row.compounded_capital_usd != null && Number.isFinite(Number(row.compounded_capital_usd))
        ? Number(row.compounded_capital_usd)
        : null,
  }));

  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Command"
        title="Trading control center"
        detail={`Backend snapshots only. Missing prices, scores, and live PnL stay unavailable. Chain filter ${chain}. Paper, shadow, and live books stay separate.`}
      />
      <Banner tone={readiness.ready ? "up" : "warn"}>
        Mode {dashboard.trading_mode} · live readiness {readiness.ready ? "ready" : "blocked"} · broadcast{" "}
        {readiness.live_broadcast_allowed ? "allowed" : "blocked"}
        {readiness.blocked_reasons.length ? ` · ${readiness.blocked_reasons.join(", ")}` : ""}
      </Banner>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Total equity" value={money(accounting.current_equity_usd)} hint="paper accounting snapshot" />
        <Kpi label="Available capital" value={money(accounting.available_trading_capital_usd)} hint="backend accounting" />
        <Kpi label="Reserved capital" value={money(accounting.reserved_capital_usd)} hint="open reservations" />
        <Kpi label="Protected reserve" value={money(accounting.protected_reserve_usd)} hint="not deployable" />
        <Kpi label="Realized net PnL" value={money(accounting.realized_net_pnl_usd)} hint="paper realized, not live" />
        <Kpi label="Unrealized PnL" value={money(accounting.unrealized_pnl_usd)} hint="never treated as realized" />
        <Kpi
          label="Daily net return"
          value={daily.daily_net_return_pct == null ? "unavailable" : String(daily.daily_net_return_pct)}
          hint="start-of-day equity"
        />
        <Kpi label="Live PnL" value={formatDashboardMetric(dashboard.portfolio.live_pnl)} hint="unavailable until verified live fills" />
        <Kpi label="Paper positions" value={String(dashboard.portfolio.paper_positions)} hint="paper book" />
        <Kpi label="Live positions" value={String(dashboard.portfolio.live_positions)} hint="live book" />
        <Kpi
          label="Win rate"
          value={metric(paperPerf.performance.win_rate ?? paperPerf.pnl.win_rate?.value)}
          hint={`paper · ${paperPerf.pnl.win_rate?.state ?? "see performance book"}`}
        />
        <Kpi
          label="Max drawdown"
          value={metric(paperPerf.performance.max_drawdown ?? paperPerf.pnl.max_drawdown?.value)}
          hint="paper book"
        />
        <Kpi label="Active strategies" value={String(strategies.strategies.filter((row) => row.is_enabled).length)} />
        <Kpi label="Chain exposure" value={metric(exposure.exposure_usd ?? exposure.total_exposure_usd)} hint="RME exposure" />
        <Kpi label="System health" value={dashboard.health.status} hint={`stale workers ${dashboard.health.stale_workers.length}`} />
        <Kpi
          label="Market feed"
          value={dashboard.market.reliable ? "reliable" : "unreliable"}
          hint={
            dashboard.market.reliable
              ? dashboard.market.heartbeat_ok
                ? "market data reliable"
                : "heartbeat stale"
              : dashboard.market.reasons.join(", ") || "market data unreliable"
          }
        />
      </section>
      <SignalChart title="Compounded capital history" points={chart} />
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
