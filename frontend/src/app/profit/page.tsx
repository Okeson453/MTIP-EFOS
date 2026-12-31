import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchMomentumStatus, fetchProfitStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function ProfitPage() {
  const loaded = await loadPage(() => fetchProfitStatus());
  if (!loaded.data) {
    return <ErrorState title="Adaptive Profit Capture" detail={loaded.error || "Backend unavailable"} retryHref="/profit" />;
  }
  const data = loaded.data;
  const momentum = await loadPage(() => fetchMomentumStatus());
  const momentumByPosition = new Map(
    (momentum.data?.assessments ?? [])
      .filter((row) => row.position_id)
      .map((row) => [row.position_id as string, row]),
  );
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Execution & Books"
        title="Adaptive Profit Capture"
        detail="Profit decisions use executable sell quotes. Displayed marks are not treated as realizable proceeds."
      />
      <p className="text-xs text-muted-foreground">{data.note}</p>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Partial fraction" value={data.config.partial_fraction} />
        <Kpi label="Quote max age" value={`${data.config.max_quote_age_seconds}s`} />
        <Kpi
          label="Strategy max duration"
          value={
            data.config.strategy_max_duration_seconds == null
              ? "none"
              : `${data.config.strategy_max_duration_seconds}s`
          }
        />
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Position state</h2>
        {data.positions.length === 0 ? (
          <EmptyState title="Profit states" detail="No position profit states are persisted yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.positions.map((row) => {
              const continuation = momentumByPosition.get(row.position_id);
              return (
                <li key={row.position_id}>
                  {row.position_id} · {row.state} · remaining {row.remaining_quantity ?? "unavailable"} ·
                  trail {row.trail_pct ?? "unavailable"}
                  {continuation
                    ? ` · ${continuation.classification} · ${continuation.action} · score ${continuation.score ?? "unavailable"}`
                    : " · momentum unavailable"}
                </li>
              );
            })}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Executable sell quotes</h2>
        {data.quotes.length === 0 ? (
          <EmptyState title="Sell quotes" detail="No executable sell quotes are persisted yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.quotes.map((row) => (
              <li key={`${row.token_id}-${row.observed_at}`}>
                {row.token_id} · {row.source} · proceeds {row.proceeds_usd ?? "unavailable"} ·{" "}
                {row.stale ? "stale or unavailable" : "fresh"}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Exit decision history</h2>
        {data.decisions.length === 0 ? (
          <EmptyState title="Decisions" detail="No profit decisions are persisted yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.decisions.map((row) => (
              <li key={`${row.position_id}-${row.observed_at}`}>
                {row.action} · {row.state} · confidence {row.confidence ?? "unavailable"}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Capital available after exits</h2>
        {data.releases.length === 0 ? (
          <EmptyState title="Capital release" detail="No confirmed capital releases are persisted yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.releases.map((row) => (
              <li key={row.position_id}>
                {row.position_id} · released {row.released_usd ?? "unavailable"} ·{" "}
                {row.confirmed ? "confirmed" : "unconfirmed"}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
