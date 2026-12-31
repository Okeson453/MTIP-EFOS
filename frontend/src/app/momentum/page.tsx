import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchMomentumStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

function evidenceValue(evidence: Record<string, unknown>, path: string[]): string {
  let current: unknown = evidence;
  for (const key of path) {
    if (!current || typeof current !== "object") {
      return "unavailable";
    }
    current = (current as Record<string, unknown>)[key];
  }
  if (current == null || current === "") {
    return "unavailable";
  }
  return String(current);
}

export default async function MomentumPage() {
  const loaded = await loadPage(() => fetchMomentumStatus());
  if (!loaded.data) {
    return (
      <ErrorState
        title="Momentum Continuation"
        detail={loaded.error || "Backend unavailable"}
        retryHref="/momentum"
      />
    );
  }
  const data = loaded.data;
  const open = data.assessments.filter((row) => row.position_id);
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Execution & Books"
        title="Momentum Continuation"
        detail="HOLD and EXIT recommendations come from persisted market evidence. Unsupported intervals stay unavailable."
      />
      <p className="text-xs text-muted-foreground">{data.note}</p>
      <section className="grid gap-3 sm:grid-cols-4">
        <Kpi label="Open-position assessments" value={String(open.length)} />
        <Kpi label="Market regime" value={data.market_regime.regime ?? "unavailable"} />
        <Kpi
          label="Calibration sample"
          value={String(data.calibration.sample_size)}
        />
        <Kpi
          label="Live parameter retune"
          value={data.calibration.auto_live_parameter_change ? "enabled" : "disabled"}
        />
      </section>
      {data.assessments.length === 0 ? (
        <EmptyState
          title="Momentum assessments"
          detail="No momentum continuation assessments are persisted yet."
        />
      ) : (
        <section className="space-y-3">
          {data.assessments.slice(0, 30).map((row) => (
            <article key={row.token_id} className="rounded border border-border bg-card p-4 text-sm">
              <p>
                {row.address ?? row.token_id} · {row.classification} · {row.action} · score{" "}
                {row.score ?? "unavailable"} · confidence {row.confidence ?? "unavailable"}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                Direction {row.direction ?? "unavailable"} · regime {row.regime ?? "unavailable"} ·{" "}
                {row.observed_at}
              </p>
              <ul className="mt-2 grid gap-1 text-xs text-muted-foreground sm:grid-cols-2">
                <li>Buy count {evidenceValue(row.evidence, ["pressure", "buy_count"])}</li>
                <li>Sell count {evidenceValue(row.evidence, ["pressure", "sell_count"])}</li>
                <li>
                  Volume acceleration{" "}
                  {evidenceValue(row.evidence, ["timeframes", "volume_acceleration"])}
                </li>
                <li>
                  Whale independent accumulation{" "}
                  {evidenceValue(row.evidence, ["whale", "independent_accumulation"])}
                </li>
                <li>Liquidity {evidenceValue(row.evidence, ["liquidity", "status"])}</li>
                <li>
                  Sellable quantity {evidenceValue(row.evidence, ["capacity", "sellable_quantity"])}
                </li>
                <li>Trailing protection {evidenceValue(row.evidence, ["trail_pct"])}</li>
                <li>Holding seconds {evidenceValue(row.evidence, ["holding", "hold_seconds"])}</li>
                <li>Net return {evidenceValue(row.evidence, ["net_return"])}</li>
                <li>Exit recommendation {row.action}</li>
              </ul>
              <pre className="mt-2 overflow-x-auto text-xs text-muted-foreground">
                {JSON.stringify(row.evidence, null, 2)}
              </pre>
            </article>
          ))}
        </section>
      )}
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Decision history</h2>
        {data.decisions.length === 0 ? (
          <EmptyState title="Decisions" detail="No momentum decisions are persisted yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.decisions.map((row) => (
              <li key={`${row.token_id}-${row.observed_at}`}>
                {row.action} · {row.classification} · confidence {row.confidence ?? "unavailable"}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
