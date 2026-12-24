import Link from "next/link";
import { EmptyState } from "@/components/EmptyState";
import { RiskControls } from "@/components/RiskControls";
import { StatusPill } from "@/components/StatusPill";
import {
  fetchHtisStatus,
  fetchIngestionStatus,
  fetchMcieScanner,
  fetchMcieStatus,
  fetchMaeStatus,
  fetchMseStatus,
  fetchReady,
  fetchAalStatus,
  fetchDashboardStatus,
  fetchHreStatus,
  fetchMleStatus,
  fetchRmeStatus,
  fetchSubsystems,
  fetchSystemStatus,
  fetchTaeStatus,
  fetchWieStatus,
  formatDashboardMetric,
  formatTaeMetric,
  formatUsd,
  tokenLabel,
} from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  let statusError: string | null = null;
  let system: Awaited<ReturnType<typeof fetchSystemStatus>> | null = null;
  let ready: Awaited<ReturnType<typeof fetchReady>> | null = null;
  let subsystems: Awaited<ReturnType<typeof fetchSubsystems>> | null = null;
  let ingestion: Awaited<ReturnType<typeof fetchIngestionStatus>> | null = null;
  let mcie: Awaited<ReturnType<typeof fetchMcieStatus>> | null = null;
  let scanner: Awaited<ReturnType<typeof fetchMcieScanner>> | null = null;
  let htis: Awaited<ReturnType<typeof fetchHtisStatus>> | null = null;
  let wie: Awaited<ReturnType<typeof fetchWieStatus>> | null = null;
  let mse: Awaited<ReturnType<typeof fetchMseStatus>> | null = null;
  let mae: Awaited<ReturnType<typeof fetchMaeStatus>> | null = null;
  let rme: Awaited<ReturnType<typeof fetchRmeStatus>> | null = null;
  let hre: Awaited<ReturnType<typeof fetchHreStatus>> | null = null;
  let mle: Awaited<ReturnType<typeof fetchMleStatus>> | null = null;
  let tae: Awaited<ReturnType<typeof fetchTaeStatus>> | null = null;
  let aal: Awaited<ReturnType<typeof fetchAalStatus>> | null = null;
  let dashboard: Awaited<ReturnType<typeof fetchDashboardStatus>> | null = null;

  try {
    [system, ready, subsystems, ingestion, mcie, scanner, htis, wie, mse, mae, rme, hre, mle, tae, aal, dashboard] =
      await Promise.all([
        fetchSystemStatus(),
        fetchReady(),
        fetchSubsystems(),
        fetchIngestionStatus(),
        fetchMcieStatus(),
        fetchMcieScanner(),
        fetchHtisStatus(),
        fetchWieStatus(),
        fetchMseStatus(),
        fetchMaeStatus(),
        fetchRmeStatus(),
        fetchHreStatus(),
        fetchMleStatus(),
        fetchTaeStatus(),
        fetchAalStatus(),
        fetchDashboardStatus(),
      ]);
  } catch (error) {
    statusError = error instanceof Error ? error.message : "Unable to reach the API";
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">01</p>
        <h2 className="mt-1 text-2xl font-semibold">Overview Dashboard</h2>
        <p className="mt-2 max-w-3xl text-sm text-terminal-muted">
          Live backend health, adapter integrity, MCIE screening, HTIS reconstruction, WIE
          relationship graphs, MSE opportunity scores, MAE agent status, deterministic RME
          controls, HRE replay coverage, TAE fail-closed analytics, and AAL alerts. Wallet profit is shown only
          from realized reconstruction. Opportunity scores stay blocked when security or market-data
          integrity fails. Agent decisions, exposure, signed transactions, and simulated PnL are
          never fabricated or presented as live profit.
        </p>
      </div>

      {statusError ? (
        <EmptyState title="Backend unavailable" detail={statusError} />
      ) : (
        <>
          <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <Link href="/scanner" className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Live market activity</p>
              <p className="mt-2 text-lg">{dashboard?.market.reliable ? "reliable" : "unreliable"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                tokens {dashboard?.market.tokens ?? "—"} · pairs {dashboard?.market.pairs ?? "—"} ·
                launches {dashboard?.market.launches ?? "—"}
              </p>
            </Link>
            <Link href="/strategies" className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Token scores</p>
              <p className="mt-2 text-lg">{dashboard?.scores.opportunity_scored ?? "—"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                blocked {dashboard?.scores.opportunity_blocked ?? "—"} · regime{" "}
                {dashboard?.scores.regime ?? "unknown"}
              </p>
            </Link>
            <Link href="/traders" className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Wallet scores</p>
              <p className="mt-2 text-lg">{dashboard?.scores.profitable_realized_wallets ?? "—"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                realized profitable wallets · tracked {dashboard?.scores.wallets ?? "—"}
              </p>
            </Link>
            <Link href="/portfolio" className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Live portfolio PnL</p>
              <p className="mt-2 text-lg">{formatDashboardMetric(dashboard?.portfolio.live_pnl)}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                live positions {dashboard?.portfolio.live_positions ?? 0} · paper labelled separately
              </p>
            </Link>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Trading mode</p>
              <p className="mt-2 text-lg">{rme?.mode ?? system?.trading_mode}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                signer {rme?.signer.status ?? "not_ready"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Platform version</p>
              <p className="mt-2 text-lg">{system?.version ?? "unavailable"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                phase {system?.phase ?? "—"} · paper remains the safe default
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Market data</p>
              <p className="mt-2 text-lg">
                {ingestion?.integrity.market_data_reliable ? "reliable" : "unreliable"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">New trades eligible</p>
              <p className="mt-2 text-lg">
                {ingestion?.integrity.new_trades_eligible ? "yes" : "blocked"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">MCIE reports</p>
              <p className="mt-2 text-lg">{mcie?.reports ?? "—"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                heartbeat {mcie?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">HTIS reconstructed</p>
              <p className="mt-2 text-lg">{htis?.reconstructed ?? "—"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                realized profitable {htis?.profitable_realized ?? "—"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">WIE relationships</p>
              <p className="mt-2 text-lg">{wie?.relationships ?? "—"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                clusters {wie?.clusters ?? "—"} · heartbeat {wie?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">MSE regime</p>
              <p className="mt-2 text-lg">{mse?.regime ?? "unknown"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                scored {mse?.opportunity_scored ?? "—"} · blocked {mse?.opportunity_blocked ?? "—"} ·
                heartbeat {mse?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">MAE agents</p>
              <p className="mt-2 text-lg">{mae?.runtime_status ?? "idle"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                decisions {mae?.counts.decisions ?? "—"} · proposals {mae?.counts.proposals ?? "—"} ·
                heartbeat {mae?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">HRE coverage</p>
              <p className="mt-2 text-lg">
                {hre?.coverage.sufficient ? "sufficient" : "insufficient"}
              </p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                backtests {hre?.counts.backtests ?? "—"} · paper {hre?.paper.result_label ?? "paper"} ·
                heartbeat {hre?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">MLE execution</p>
              <p className="mt-2 text-lg">{mle?.broadcast_allowed ? "live allowed" : "broadcast blocked"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                mode {mle?.mode ?? "paper"} · heartbeat {mle?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">TAE live portfolio</p>
              <p className="mt-2 text-lg">
                {formatTaeMetric(tae?.books.live.total_portfolio_value)}
              </p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                live PnL {tae?.live_pnl_available ? "available" : "unavailable"} · paper book{" "}
                {tae?.books.paper.capital_state ?? "unconfigured"} · heartbeat{" "}
                {tae?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">AAL notifications</p>
              <p className="mt-2 text-lg">{aal?.counts.unacknowledged ?? "—"}</p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                critical {aal?.counts.critical ?? "—"} · Telegram {aal?.telegram.status ?? "unconfigured"} ·
                health {aal?.health.status ?? "unknown"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">RME exposure</p>
              <p className="mt-2 text-lg">
                {rme?.exposure.exposure_available
                  ? (rme.exposure.exposure_usd ?? "0")
                  : "unavailable"}
              </p>
              <p className="mt-1 font-mono text-xs text-terminal-muted">
                capital {rme?.exposure.capital_available ? rme.exposure.capital_usd : "unavailable"} ·
                heartbeat {rme?.heartbeat_ok ? "fresh" : "stale"}
              </p>
            </div>
          </section>

          {rme ? <RiskControls mode={rme.mode} /> : null}

          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Dependency readiness</h3>
            <div className="mt-3 flex flex-wrap gap-2">
              {ready
                ? Object.entries(ready.checks).map(([name, check]) => (
                    <StatusPill key={name} label={name} status={check.status} />
                  ))
                : null}
              {ingestion
                ? Object.entries(ingestion.integrity.feeds).map(([name, status]) => (
                    <StatusPill key={name} label={name} status={status} />
                  ))
                : null}
            </div>
            {ingestion && ingestion.integrity.reasons.length > 0 ? (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-terminal-muted">
                {ingestion.integrity.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            ) : null}
          </section>

          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Subsystems</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="py-2">Code</th>
                    <th>Name</th>
                    <th>Phase</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {subsystems?.subsystems.map((item) => (
                    <tr key={item.code} className="border-t border-terminal-line">
                      <td className="py-2 font-mono text-terminal-accent">{item.code}</td>
                      <td>{item.name}</td>
                      <td>{item.phase}</td>
                      <td className="text-terminal-muted">{item.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {scanner && scanner.tokens.length > 0 ? (
            <section className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="terminal-table w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Token</th>
                    <th>Volume 60m</th>
                    <th>Liquidity USD</th>
                    <th>Verdict</th>
                    <th>Risk</th>
                    <th>Opportunity</th>
                  </tr>
                </thead>
                <tbody>
                  {scanner.tokens.slice(0, 12).map((token) => (
                    <tr key={token.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        <Link href={`/tokens/${token.address}`} className="text-terminal-accent">
                          {tokenLabel(token.symbol, token.name, token.address)}
                        </Link>
                      </td>
                      <td className="font-mono">{formatUsd(token.volume_60m_usd)}</td>
                      <td className="font-mono">{formatUsd(token.liquidity_usd)}</td>
                      <td className="font-mono uppercase">{token.verdict}</td>
                      <td className="text-terminal-muted">{token.risk_classification}</td>
                      <td className="font-mono">
                        {token.opportunity_status === "scored" && token.opportunity_score
                          ? token.opportunity_score
                          : token.opportunity_status || "unscored"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ) : (
            <EmptyState
              title="MCIE scanner"
              detail={
                scanner?.empty_reason ||
                "No MCIE assessments yet. The worker writes only verified or explicitly unverified results."
              }
            />
          )}
        </>
      )}
    </div>
  );
}
