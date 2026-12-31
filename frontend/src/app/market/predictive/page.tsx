import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchPredictive } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function PredictivePage() {
  const loaded = await loadPage(() => fetchPredictive());
  if (!loaded.data) {
    return <ErrorState title="Predictive Intelligence" detail={loaded.error || "Backend unavailable"} retryHref="/market/predictive" />;
  }
  const validation = loaded.data.validation;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Predictive Intelligence"
        detail="Walk-forward momentum, token lifecycle, and wallet reliability. Unvalidated models never influence live trading."
      />
      <section className="rounded border border-border bg-card p-4 text-sm">
        <p>{loaded.data.note}</p>
        <p className="mt-2">
          Validation: {validation ? (validation.validated ? "validated" : "not validated") : "unavailable"} · OOS{" "}
          {validation?.oos_hit_rate ?? "unavailable"} · baseline {validation?.baseline_hit_rate ?? "unavailable"} · live influence{" "}
          {String(validation?.influence_live ?? false)} · drift{" "}
          {validation?.evidence?.drift_detected == null
            ? "unavailable"
            : String(validation.evidence.drift_detected)}{" "}
          · calibrated {String(validation?.evidence?.calibrated ?? false)}
        </p>
      </section>
      {loaded.data.lifecycles.length === 0 ? (
        <EmptyState title="Lifecycle" detail="No lifecycle assessments are persisted yet." />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.lifecycles.slice(0, 20).map((row) => (
            <li key={row.token_id}>
              {row.token_id}: {row.stage}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
