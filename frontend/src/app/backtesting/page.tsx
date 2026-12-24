import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchHreBacktests, fetchHreReplays, fetchHreStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { BacktestControls } from "@/components/backtesting/BacktestControls";

export const dynamic = "force-dynamic";

export default async function BacktestingPage() {
  const loaded = await loadPage(async () => {
    const [status, backtests, replays] = await Promise.all([fetchHreStatus(), fetchHreBacktests(), fetchHreReplays()]);
    return { status, backtests, replays };
  });
  if (!loaded.data) {
    return <ErrorState title="Backtesting Lab" detail={loaded.error || "Backend unavailable"} retryHref="/backtesting" />;
  }
  const { status, backtests, replays } = loaded.data;
  const latest = backtests.backtests[0];
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Quantitative & AI"
        title="Historical Backtesting Lab"
        detail="Simulated results are never live realized profit. Look-ahead and survivorship guards stay labelled from the HRE payload."
      />
      <Banner tone="warn">SIMULATED BACKTEST — NOT LIVE</Banner>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Coverage" value={status.coverage.sufficient ? "sufficient" : "insufficient_sample"} hint={status.coverage.note} />
        <Kpi label="Look-ahead guard" value={latest?.look_ahead_guard ? "on" : latest ? "off" : "unavailable"} />
        <Kpi label="Synthetic candles" value={status.coverage.synthetic_candles ? "yes" : "no"} />
      </section>
      <BacktestControls />
      {backtests.backtests.length === 0 ? (
        <EmptyState title="Backtests" detail={backtests.empty_reason || "No backtests have been launched."} />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Kind</th>
                <th>Status</th>
                <th>Label</th>
                <th>Look-ahead</th>
                <th>Finished</th>
              </tr>
            </thead>
            <tbody>
              {backtests.backtests.map((row) => (
                <tr key={row.id}>
                  <td>{row.kind}</td>
                  <td>{row.status}</td>
                  <td>{row.result_label}</td>
                  <td>{row.look_ahead_guard ? "guarded" : "unguarded"}</td>
                  <td className="num">{row.finished_at ?? "running"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {latest?.metrics ? (
        <section className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Latest metrics</h2>
          <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-muted-foreground">{JSON.stringify(latest.metrics, null, 2)}</pre>
          <p className="mt-2 text-sm text-muted-foreground">
            Walk-forward, out-of-sample, and Monte Carlo figures appear only when the persisted metrics include them. Missing sample adequacy stays insufficient_sample.
          </p>
        </section>
      ) : null}
      <p className="text-sm text-muted-foreground">Replays {replays.replays.length}. {status.coverage.reasons.join("; ")}</p>
    </div>
  );
}
