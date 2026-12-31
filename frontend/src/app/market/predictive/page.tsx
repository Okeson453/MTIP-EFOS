import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchPredictive, fetchPredictStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function PredictivePage() {
  const loaded = await loadPage(() => fetchPredictive());
  const phase6 = await loadPage(() => fetchPredictStatus());
  if (!loaded.data) {
    return (
      <ErrorState
        title="Predictive Intelligence"
        detail={loaded.error || "Backend unavailable"}
        retryHref="/market/predictive"
      />
    );
  }
  const validation = loaded.data.validation;
  const intel = phase6.data;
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
      {intel ? (
        <>
          <p className="text-xs text-muted-foreground">{intel.note}</p>
          <section className="grid gap-3 sm:grid-cols-4">
            <Kpi label="Phase 6 scores" value={String(intel.scores.length)} />
            <Kpi label="Lifecycle rows" value={String(intel.lifecycles.length)} />
            <Kpi label="Prediction hit rate" value={intel.performance.hit_rate ?? "unavailable"} />
            <Kpi
              label="Live influence"
              value={intel.performance.influence_live ? "enabled" : "disabled"}
            />
          </section>
          <section className="rounded border border-border bg-card p-4">
            <h2 className="text-sm font-medium">Momentum intelligence</h2>
            {intel.scores.length === 0 ? (
              <EmptyState title="Scores" detail="No Phase 6 momentum scores are persisted yet." />
            ) : (
              <ul className="mt-3 space-y-2 text-sm">
                {intel.scores.slice(0, 20).map((row) => (
                  <li key={row.token_id}>
                    {row.address ?? row.token_id} · score {row.score ?? "unavailable"} · confidence{" "}
                    {row.confidence ?? "unavailable"} · direction {row.direction ?? "unavailable"} ·{" "}
                    {row.model_version}
                    <pre className="mt-1 overflow-x-auto text-xs text-muted-foreground">
                      {JSON.stringify(
                        {
                          positive: row.evidence.positive_indicators,
                          negative: row.evidence.negative_indicators,
                          freshness: row.evidence.freshness,
                          liquidity: row.evidence.liquidity,
                          penalties: row.evidence.penalties,
                        },
                        null,
                        2,
                      )}
                    </pre>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="rounded border border-border bg-card p-4">
            <h2 className="text-sm font-medium">Lifecycle classification</h2>
            {intel.lifecycles.length === 0 ? (
              <EmptyState title="Lifecycle" detail="No Phase 6 lifecycle predictions are persisted yet." />
            ) : (
              <ul className="mt-3 space-y-1 text-sm">
                {intel.lifecycles.slice(0, 20).map((row) => (
                  <li key={row.token_id}>
                    {row.address ?? row.token_id} · {row.stage} · next {row.expected_next_stage ?? "unavailable"} ·
                    probability {row.transition_probability ?? "unavailable"} · time in stage{" "}
                    {row.time_in_stage_seconds ?? "unavailable"}s · confidence {row.confidence ?? "unavailable"}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="rounded border border-border bg-card p-4">
            <h2 className="text-sm font-medium">Lifecycle timeline</h2>
            {intel.transitions.length === 0 ? (
              <EmptyState title="Transitions" detail="No lifecycle transitions are persisted yet." />
            ) : (
              <ul className="mt-3 space-y-1 text-sm">
                {intel.transitions.map((row) => (
                  <li key={`${row.token_id}-${row.observed_at}`}>
                    {row.token_id} · {row.from_stage ?? "unknown"} → {row.to_stage} · {row.observed_at}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="rounded border border-border bg-card p-4">
            <h2 className="text-sm font-medium">Liquidity and reversal alerts</h2>
            {intel.alerts.length === 0 ? (
              <EmptyState title="Alerts" detail="No momentum alerts are persisted yet." />
            ) : (
              <ul className="mt-3 space-y-1 text-sm">
                {intel.alerts.map((row) => (
                  <li key={`${row.token_id}-${row.kind}-${row.observed_at}`}>
                    {row.kind} · {row.severity} · {row.token_id} · {row.observed_at}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="rounded border border-border bg-card p-4 text-sm">
            <h2 className="text-sm font-medium">Prediction performance</h2>
            <p className="mt-2">
              Sample {intel.performance.sample_size} · hit rate {intel.performance.hit_rate ?? "unavailable"} ·
              false positives {intel.performance.false_positives} · false negatives{" "}
              {intel.performance.false_negatives} · validated {String(intel.performance.validated)}
            </p>
          </section>
        </>
      ) : (
        <EmptyState
          title="Phase 6 intelligence"
          detail={phase6.error || "Phase 6 predictive status is unavailable."}
        />
      )}
      {loaded.data.lifecycles.length === 0 ? (
        <EmptyState title="Legacy lifecycle" detail="No earlier lifecycle assessments are persisted yet." />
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
