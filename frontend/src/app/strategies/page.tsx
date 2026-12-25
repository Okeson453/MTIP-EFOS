import nextDynamic from "next/dynamic";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchMseComparison, fetchMseSignals, fetchMseStrategies } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { StrategyBoard } from "@/components/strategies/StrategyBoard";
import { numericChartPoints } from "@/lib/ui-logic";

const SignalChart = nextDynamic(() =>
  import("@/components/ui/SignalChart").then((mod) => mod.SignalChart),
);

export const dynamic = "force-dynamic";

export default async function StrategiesPage() {
  const loaded = await loadPage(async () => {
    const [strategies, comparison, signals] = await Promise.all([fetchMseStrategies(), fetchMseComparison(), fetchMseSignals()]);
    return { strategies, comparison, signals };
  });
  if (!loaded.data) {
    return <ErrorState title="Strategies" detail={loaded.error || "Backend unavailable"} retryHref="/strategies" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Quantitative & AI"
        title="Strategy Management"
        detail="The MSE API can enable or pause a persisted strategy. It does not expose strategy creation. Evaluation stays insufficient-sample until out-of-sample evidence is large enough."
      />
      {loaded.data.strategies.strategies.length === 0 ? (
        <EmptyState title="Strategies" detail={loaded.data.strategies.empty_reason || "No strategies persisted."} />
      ) : (
        <StrategyBoard strategies={loaded.data.strategies.strategies} />
      )}
      <SignalChart
        title="MSE factor attribution"
        points={loaded.data.comparison.strategies.flatMap((strategy) => {
          const factors = numericChartPoints(strategy.risk_params, strategy.name);
          if (strategy.confidence_score !== null) {
            factors.unshift({
              label: `${strategy.name}.confidence`,
              value: Number(strategy.confidence_score),
              state: strategy.evaluation_state,
            });
          }
          return factors;
        }).slice(0, 12)}
        color="var(--chart-4)"
      />
      <p className="text-sm text-muted-foreground">
        Comparison validated {loaded.data.comparison.validated} · insufficient sample {loaded.data.comparison.insufficient_sample}. Signals {loaded.data.signals.signals.length}.
      </p>
    </div>
  );
}
