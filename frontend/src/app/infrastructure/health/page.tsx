import { Banner, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchAalHealth, fetchHealth, fetchReady, fetchSubsystems } from "@/lib/api";
import { fetchMaeHeartbeats, fetchReconciliation } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { HealthOps } from "@/components/health/HealthOps";

export const dynamic = "force-dynamic";

export default async function HealthPage() {
  const loaded = await loadPage(async () => {
    const [health, ready, aal, subsystems, heartbeats, reconciliation] = await Promise.all([
      fetchHealth(),
      fetchReady(),
      fetchAalHealth(),
      fetchSubsystems(),
      fetchMaeHeartbeats(),
      fetchReconciliation(),
    ]);
    return { health, ready, aal, subsystems, heartbeats, reconciliation };
  });
  if (!loaded.data) {
    return <ErrorState title="System Health" detail={loaded.error || "Backend unavailable"} retryHref="/infrastructure/health" />;
  }
  const { health, ready, aal, subsystems, heartbeats, reconciliation } = loaded.data;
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
      <HealthOps />
    </div>
  );
}
