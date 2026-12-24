import { EmptyState } from "@/components/EmptyState";
import { StatusPill } from "@/components/StatusPill";
import { fetchReady, fetchSubsystems, fetchSystemStatus } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  let statusError: string | null = null;
  let system: Awaited<ReturnType<typeof fetchSystemStatus>> | null = null;
  let ready: Awaited<ReturnType<typeof fetchReady>> | null = null;
  let subsystems: Awaited<ReturnType<typeof fetchSubsystems>> | null = null;

  try {
    [system, ready, subsystems] = await Promise.all([
      fetchSystemStatus(),
      fetchReady(),
      fetchSubsystems(),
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
          Live backend health and Phase 1 infrastructure status. Market activity, wallet scores, and
          PnL stay blank until later phases ingest and compute real data.
        </p>
      </div>

      {statusError ? (
        <EmptyState title="Backend unavailable" detail={statusError} />
      ) : (
        <>
          <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Trading mode</p>
              <p className="mt-2 text-lg">{system?.trading_mode}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Live trading</p>
              <p className="mt-2 text-lg">{system?.live_trading_enabled ? "enabled" : "disabled"}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Registered chains</p>
              <p className="mt-2 text-lg">{system?.counts.chains ?? "—"}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Recorded positions</p>
              <p className="mt-2 text-lg">{system?.counts.positions ?? "—"}</p>
            </div>
          </section>

          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Dependency readiness</h3>
            <div className="mt-3 flex flex-wrap gap-2">
              {ready
                ? Object.entries(ready.checks).map(([name, check]) => (
                    <StatusPill key={name} label={name} status={check.status} />
                  ))
                : null}
            </div>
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
        </>
      )}

      <EmptyState
        title="Market activity"
        detail="No live token, wallet, or PnL data is displayed. Phase 1 reports infrastructure status only."
      />
    </div>
  );
}
