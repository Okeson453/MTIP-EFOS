import Link from "next/link";
import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchStrategy } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function StrategyDetailPage({ params }: { params: Promise<{ strategyId: string }> }) {
  const { strategyId } = await params;
  const loaded = await loadPage(() => fetchStrategy(strategyId));
  if (loaded.error) {
    return <ErrorState title="Strategy detail" detail={loaded.error} retryHref={`/strategies/${strategyId}`} />;
  }
  const strategy = loaded.data;
  if (!strategy) {
    return <EmptyState title="Strategy detail" detail="No persisted strategy matches this id." />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Quantitative & AI"
        title={String(strategy.name ?? strategyId)}
        detail="Strategy detail comes from GET /api/v1/mse/strategies/{id}. Create remains unavailable."
      />
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Family" value={String(strategy.family ?? "unavailable")} />
        <Kpi label="Enabled" value={strategy.is_enabled ? "enabled" : "paused"} />
        <Kpi label="Evaluation" value={String(strategy.evaluation_state ?? "unavailable")} />
      </section>
      <pre className="overflow-x-auto rounded border border-border bg-card p-4 font-mono text-[11px] text-muted-foreground">
        {JSON.stringify(
          {
            entry_rules: strategy.entry_rules,
            exit_rules: strategy.exit_rules,
            sizing_rules: strategy.sizing_rules,
            risk_params: strategy.risk_params,
          },
          null,
          2,
        )}
      </pre>
      <div className="flex flex-wrap gap-3 text-sm">
        <Link href={`/backtesting?strategy=${encodeURIComponent(strategyId)}`} className="text-primary">
          Send to backtest
        </Link>
        <Link href={`/paper-trading?strategy=${encodeURIComponent(strategyId)}`} className="text-primary">
          Deploy to paper
        </Link>
      </div>
    </div>
  );
}
