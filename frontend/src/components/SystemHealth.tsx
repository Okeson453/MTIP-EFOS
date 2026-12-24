import { EmptyState } from "@/components/EmptyState";
import { StatusPill } from "@/components/StatusPill";
import type { AalHealth, AalStatus } from "@/lib/api";

export function SystemHealth({
  health,
  status,
}: {
  health: AalHealth | null;
  status: AalStatus | null;
}) {
  if (!health) {
    return <EmptyState title="System Health" detail="Unable to load worker heartbeat aggregation." />;
  }
  return (
    <div className="space-y-4">
      <section className="grid gap-3 md:grid-cols-3">
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Overall</p>
          <p className="mt-2 text-lg">{health.status}</p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Stale workers</p>
          <p className="mt-2 text-lg">{health.stale_workers.length}</p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Portfolio unmanaged risk</p>
          <p className="mt-2 text-lg">{health.portfolio_unmanaged_risk ? "yes" : "no"}</p>
        </div>
      </section>
      <p className="text-sm text-terminal-muted">{health.note}</p>
      {health.portfolio_unmanaged_risk ? (
        <EmptyState
          title="Outage detected"
          detail="RME, MAE, or MLE heartbeat is stale. The portfolio must not be treated as managed."
        />
      ) : null}
      <section className="rounded border border-terminal-line bg-terminal-panel p-4">
        <h3 className="text-sm font-semibold">Worker heartbeats</h3>
        <div className="mt-3 flex flex-wrap gap-2">
          {health.workers.map((worker) => (
            <StatusPill key={worker.name} label={worker.name} status={worker.status} />
          ))}
        </div>
      </section>
      {status ? (
        <section className="rounded border border-terminal-line bg-terminal-panel p-4">
          <h3 className="text-sm font-semibold">AAL worker</h3>
          <p className="mt-2 text-sm">
            heartbeat {status.heartbeat_ok ? "fresh" : "stale"} · open alerts {status.counts.open} ·
            Telegram {status.telegram.status}
          </p>
        </section>
      ) : null}
    </div>
  );
}
