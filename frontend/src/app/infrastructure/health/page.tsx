import { Banner, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchAalHealth, fetchHealth, fetchReady, fetchSubsystems } from "@/lib/api";
import { fetchMaeHeartbeats, fetchMetricsText, fetchReconciliation } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { HealthOps } from "@/components/health/HealthOps";

export const dynamic = "force-dynamic";

export default async function HealthPage() {
  const loaded = await loadPage(async () => {
    const [health, ready, aal, subsystems, heartbeats, reconciliation, metrics] = await Promise.all([
      fetchHealth(),
      fetchReady(),
      fetchAalHealth(),
      fetchSubsystems(),
      fetchMaeHeartbeats(),
      fetchReconciliation(),
      fetchMetricsText(),
    ]);
    return { health, ready, aal, subsystems, heartbeats, reconciliation, metrics };
  });
  if (!loaded.data) {
    return <ErrorState title="System Health" detail={loaded.error || "Backend unavailable"} retryHref="/infrastructure/health" />;
  }
  const { health, ready, aal, subsystems, heartbeats, reconciliation, metrics } = loaded.data;
  const metricLines = metrics.split("\n").filter((line) => line && !line.startsWith("#"));
  const metricSummary = metricLines.slice(0, 12);
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Infrastructure & Governance"
        title="System Health"
        detail="Service health, worker heartbeats, dead-letter inspection, and reconciliation drift. Metrics stay on GET /metrics."
      />
      <Banner tone={aal.status === "ok" || aal.status === "healthy" ? "up" : "warn"}>
        API {health.status} · ready {ready.status} · AAL {aal.status}
      </Banner>
      <section className="overflow-x-auto rounded border border-border bg-card">
        <table className="terminal-table">
          <thead>
            <tr>
              <th>Dependency</th>
              <th>Status</th>
              <th>Detail</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(ready.checks).map(([name, check]) => (
              <tr key={name}>
                <td>{name}</td>
                <td>{check.status}</td>
                <td>{check.detail || "none"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Version" value={health.version} />
        <Kpi label="Stale workers" value={String(aal.stale_workers.length)} />
        <Kpi label="Reconciliation" value={String(reconciliation.balanced ?? reconciliation.status ?? "unavailable")} />
      </section>
      <section className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {aal.workers.map((worker) => (
          <article key={worker.name} className="rounded border border-border bg-card p-3">
            <p className="text-sm">{worker.name}</p>
            <StatusBadge label={worker.status} />
          </article>
        ))}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Subsystems</h2>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {subsystems.subsystems.map((item) => (
            <li key={item.code} className="flex justify-between text-sm">
              <span>{item.name}</span>
              <StatusBadge label={item.status} />
            </li>
          ))}
        </ul>
      </section>
      <p className="text-sm text-muted-foreground">MAE heartbeats {heartbeats.heartbeats.length}.</p>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Prometheus metrics</h2>
        <p className="mt-2 text-sm text-muted-foreground">GET /metrics returns process telemetry. Values below are the live scrape, not fabricated history.</p>
        <ul className="mt-3 space-y-1 font-mono text-xs">
          {metricSummary.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <details className="mt-3">
          <summary className="cursor-pointer text-sm">Raw metrics</summary>
          <pre className="mt-2 max-h-80 overflow-auto font-mono text-[11px] text-muted-foreground">{metrics}</pre>
        </details>
      </section>
      <HealthOps />
    </div>
  );
}
