import nextDynamic from "next/dynamic";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchBacktest } from "@/lib/more-api";
import { numericChartPoints } from "@/lib/ui-logic";
import { loadPage } from "@/lib/page-load";

const SignalChart = nextDynamic(() =>
  import("@/components/ui/SignalChart").then((mod) => mod.SignalChart),
);

export const dynamic = "force-dynamic";

export default async function BacktestDetailPage({ params }: { params: Promise<{ backtestId: string }> }) {
  const { backtestId } = await params;
  const loaded = await loadPage(() => fetchBacktest(backtestId));
  if (loaded.error) {
    return <ErrorState title="Backtest detail" detail={loaded.error} retryHref={`/backtesting/${backtestId}`} />;
  }
  const backtest = loaded.data;
  if (!backtest) {
    return <EmptyState title="Backtest detail" detail="No persisted backtest matches this id." />;
  }
  const metrics = (backtest.metrics ?? {}) as Record<string, unknown>;
  const points = numericChartPoints(metrics).slice(0, 12);
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Quantitative & AI"
        title="Backtest detail"
        detail="GET /api/v1/hre/backtests/{id}. Simulated results are never live realized profit."
      />
      <Banner tone="warn">SIMULATED BACKTEST — NOT LIVE</Banner>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Kind" value={String(backtest.kind ?? "unavailable")} />
        <Kpi label="Status" value={String(backtest.status ?? "unavailable")} />
        <Kpi label="Label" value={String(backtest.result_label ?? "simulated")} />
      </section>
      <SignalChart title="Persisted backtest metrics" points={points} color="var(--chart-3)" />
      <pre className="overflow-x-auto rounded border border-border bg-card p-4 font-mono text-[11px] text-muted-foreground">{JSON.stringify(metrics, null, 2)}</pre>
    </div>
  );
}
