import nextDynamic from "next/dynamic";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import {
  fetchMseComparison,
  fetchMseSelection,
  fetchMseSignals,
  fetchMseStrategies,
  fetchMseTournament,
  fetchTournamentStatus,
} from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { StrategyBoard } from "@/components/strategies/StrategyBoard";
import { numericChartPoints } from "@/lib/ui-logic";

const SignalChart = nextDynamic(() =>
  import("@/components/ui/SignalChart").then((mod) => mod.SignalChart),
);

export const dynamic = "force-dynamic";

export default async function StrategiesPage() {
  const loaded = await loadPage(async () => {
    const [strategies, comparison, signals, selection, tournament, registry] = await Promise.all([
      fetchMseStrategies(),
      fetchMseComparison(),
      fetchMseSignals(),
      fetchMseSelection(),
      fetchMseTournament(),
      fetchTournamentStatus(),
    ]);
    return { strategies, comparison, signals, selection, tournament, registry };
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
      <p className="text-xs text-muted-foreground">{loaded.data.selection.note}</p>
      {loaded.data.selection.selections.length === 0 ? (
        <EmptyState
          title="Strategy selection"
          detail={loaded.data.selection.empty_reason || "No regime-based strategy selections have been persisted yet."}
        />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.selection.selections.slice(0, 12).map((row) => (
            <li key={row.token_id}>
              {row.token_id}: {row.regime} · {row.selected_families.join(", ") || "none selected"} · short venue{" "}
              {row.short_supported ? "supported" : "unsupported"}
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-muted-foreground">{loaded.data.registry.note}</p>
      {loaded.data.registry.registry.length === 0 ? (
        <EmptyState title="Strategy registry" detail="No Phase 7 registry entries are persisted yet." />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.registry.registry.map((row) => (
            <li key={row.strategy_id}>
              {row.name} · {row.category} · v{row.version} · {row.status}
            </li>
          ))}
        </ul>
      )}
      {loaded.data.registry.leaderboard.length === 0 ? (
        <EmptyState title="Tournament leaderboard" detail="No Phase 7 tournament evaluations are persisted yet." />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.registry.leaderboard.slice(0, 12).map((row) => (
            <li key={`${row.strategy_id}-${row.rank}`}>
              rank {row.rank ?? "unavailable"} · {row.strategy_id} · {row.status} · realized{" "}
              {String(row.metrics.net_realized_pnl_usd ?? "unavailable")}
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-muted-foreground">
        Optimization experiments {loaded.data.registry.experiments.length}. Allocation recommendations
        stay unauthorized until RME reserves capital.
      </p>
      <p className="text-xs text-muted-foreground">{loaded.data.tournament.note}</p>
      {loaded.data.tournament.runs.length === 0 ? (
        <EmptyState
          title="Strategy tournament"
          detail={loaded.data.tournament.empty_reason || "No strategy tournament runs have been persisted yet."}
        />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.tournament.runs.slice(0, 12).map((row) => (
            <li key={`${row.strategy_id}:${row.stage}`}>
              {row.strategy}: {row.stage} · paper {row.paper_eligible ? "eligible" : "held"} · live{" "}
              {row.live_authorized ? "authorized" : "not authorized"}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
