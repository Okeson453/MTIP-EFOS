import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchMseComparison, fetchMseSignals, fetchMseStrategies } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { StrategyBoard } from "@/components/strategies/StrategyBoard";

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
      <p className="text-sm text-muted-foreground">
        Comparison validated {loaded.data.comparison.validated} · insufficient sample {loaded.data.comparison.insufficient_sample}. Signals {loaded.data.signals.signals.length}.
      </p>
    </div>
  );
}
