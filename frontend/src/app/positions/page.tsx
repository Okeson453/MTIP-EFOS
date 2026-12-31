import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchMlePositions, fetchMomentumStatus, fetchProfitStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function PositionsPage() {
  const loaded = await loadPage(async () => {
    const [positions, profit, momentum] = await Promise.all([
      fetchMlePositions(),
      fetchProfitStatus(),
      fetchMomentumStatus(),
    ]);
    return { positions, profit, momentum };
  });
  if (!loaded.data) {
    return <ErrorState title="Position management" detail={loaded.error || "Backend unavailable"} retryHref="/positions" />;
  }
  const { positions, profit, momentum } = loaded.data;
  const profitById = new Map(profit.positions.map((row) => [row.position_id, row]));
  const momentumById = new Map(
    momentum.assessments.filter((row) => row.position_id).map((row) => [row.position_id as string, row]),
  );
  const rows = [...positions.paper, ...positions.live];

  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Execution & Books"
        title="Position management"
        detail="Executable exit quotes are separate from displayed marks. A quoted token price is not a guaranteed sell price. Paper and live books stay labelled."
      />
      <Banner tone="info">
        Live execution {profit.live_execution ? "enabled" : "blocked"} · quote max age {profit.config.max_quote_age_seconds}s
      </Banner>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Paper positions" value={String(positions.paper.length)} />
        <Kpi label="Live positions" value={String(positions.live.length)} />
        <Kpi label="Profit states" value={String(profit.positions.length)} />
      </section>
      {rows.length === 0 ? (
        <EmptyState title="Open positions" detail={positions.empty_reason || "No paper or live positions are open."} />
      ) : (
        <section className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Book</th>
                <th>Token</th>
                <th>Entry</th>
                <th>Quantity</th>
                <th>Remaining</th>
                <th>Executable exit quote</th>
                <th>Momentum</th>
                <th>Trail</th>
                <th>Recommendation</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const state = profitById.get(row.id);
                const mom = momentumById.get(row.id);
                const quote = profit.quotes.find((item) => item.token_id === row.address);
                return (
                  <tr key={row.id}>
                    <td className="font-mono">{row.result_label || row.mode}</td>
                    <td>{row.symbol || row.address}</td>
                    <td className="num">{row.avg_entry_price_usd ?? "unavailable"}</td>
                    <td className="num">{row.quantity ?? "unavailable"}</td>
                    <td className="num">{state?.remaining_quantity ?? "unavailable"}</td>
                    <td className="num">
                      {quote?.proceeds_usd ?? "unavailable"}
                      {quote?.stale ? " · stale" : ""}
                      {quote ? ` · ${quote.source}` : ""}
                    </td>
                    <td>{mom ? `${mom.classification} · ${mom.score ?? "unavailable"}` : "unavailable"}</td>
                    <td className="num">{state?.trail_pct ?? "unavailable"}</td>
                    <td>{mom?.action ?? state?.state ?? "unavailable"}</td>
                    <td>{row.status}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      )}
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Partial exit history</h2>
        {profit.releases.length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">No confirmed profit releases are persisted.</p>
        ) : (
          <ul className="mt-2 space-y-1 text-sm">
            {profit.releases.map((row) => (
              <li key={`${row.position_id}-${row.released_usd}`}>
                {row.position_id} · released {row.released_usd ?? "unavailable"} · confirmed {row.confirmed ? "yes" : "no"} ·
                partial {row.partial ? "yes" : "no"}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
