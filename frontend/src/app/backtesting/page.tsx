import nextDynamic from "next/dynamic";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import Link from "next/link";
import { fetchHreBacktests, fetchHreReplays, fetchHreStatus } from "@/lib/api";
import { fetchHreCoverage } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { BacktestControls } from "@/components/backtesting/BacktestControls";
import { numericChartPoints } from "@/lib/ui-logic";

const SignalChart = nextDynamic(() =>
  import("@/components/ui/SignalChart").then((mod) => mod.SignalChart),
);

export const dynamic = "force-dynamic";

export default async function BacktestingPage({
  searchParams,
}: {
  searchParams: Promise<{ strategy?: string }>;
}) {
  const { strategy } = await searchParams;
  const loaded = await loadPage(async () => {
    const [status, backtests, replays, coverage] = await Promise.all([
      fetchHreStatus(),
      fetchHreBacktests(),
      fetchHreReplays(),
      fetchHreCoverage(),
    ]);
    return { status, backtests, replays, coverage };
  });
  if (!loaded.data) {
    return <ErrorState title="Backtesting Lab" detail={loaded.error || "Backend unavailable"} retryHref="/backtesting" />;
  }
  const { status, backtests, replays, coverage } = loaded.data;
  const latest = backtests.backtests[0];
  const metricPoints = numericChartPoints(latest?.metrics ?? {}).slice(0, 12);
  const coveragePoints = numericChartPoints({
    priced_tokens: coverage.priced_tokens,
    tokens_with_min_bars: coverage.tokens_with_min_bars,
    transactions: coverage.transactions,
    launches: coverage.launches,
    wallets: coverage.wallets,
  });
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Quantitative & AI"
        title="Historical Backtesting Lab"
        detail="Simulated results are never live realized profit. Look-ahead and survivorship guards stay labelled from the HRE payload."
      />
      <Banner tone="warn">SIMULATED BACKTEST — NOT LIVE</Banner>
      {strategy ? <Banner tone="info">Strategy context {strategy} was passed from the strategy detail view.</Banner> : null}
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Coverage" value={coverage.sufficient ? "sufficient" : "insufficient_sample"} hint={String(coverage.note ?? status.coverage.note)} />
        <Kpi label="Priced tokens" value={String(coverage.priced_tokens ?? status.coverage.priced_tokens)} />
        <Kpi label="Synthetic candles" value={coverage.synthetic_candles ? "yes" : "no"} />
      </section>
      <BacktestControls strategyId={strategy} />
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
                  <td>
                    <Link href={`/backtesting/${row.id}`} className="text-primary">
                      {row.kind}
                    </Link>
                  </td>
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
      <div className="grid gap-3 lg:grid-cols-2">
        <SignalChart title="HRE coverage counts" points={coveragePoints} color="var(--chart-2)" />
        <SignalChart title="Latest persisted backtest metrics" points={metricPoints} color="var(--chart-3)" />
      </div>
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
