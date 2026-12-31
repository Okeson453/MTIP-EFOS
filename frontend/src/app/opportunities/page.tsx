import { Banner, EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import {
  fetchCrossChain,
  fetchMseOpportunities,
  fetchMseRegime,
  fetchOpportunityRankings,
} from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { OpportunityBoard } from "@/components/opportunities/OpportunityBoard";

export const dynamic = "force-dynamic";

export default async function OpportunitiesPage() {
  const loaded = await loadPage(async () => {
    const [opportunities, regime, rankings, crossChain] = await Promise.all([
      fetchMseOpportunities(),
      fetchMseRegime(),
      fetchOpportunityRankings(),
      fetchCrossChain(),
    ]);
    return { opportunities, regime, rankings, crossChain };
  });
  if (!loaded.data) {
    return <ErrorState title="Opportunity board" detail={loaded.error || "Backend unavailable"} retryHref="/opportunities" />;
  }
  const rows = loaded.data.opportunities.opportunities;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Quantitative & AI"
        title="Opportunity Intelligence Board"
        detail={loaded.data.opportunities.note}
      />
      <Banner tone="info">
        Regime {loaded.data.regime.regime} · confidence {loaded.data.regime.confidence ?? "unavailable"}
      </Banner>
      <p className="text-xs text-muted-foreground">{loaded.data.rankings.note}</p>
      {loaded.data.rankings.rankings.length === 0 ? (
        <EmptyState
          title="Ranked opportunities"
          detail={loaded.data.rankings.empty_reason || "No opportunity rankings are persisted yet."}
        />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.rankings.rankings.slice(0, 20).map((row) => (
            <li key={row.token_id}>
              #{row.rank} {row.token_id}: {row.status} · score {row.score ?? "unavailable"} · confidence{" "}
              {row.confidence ?? "unavailable"} ·{" "}
              {row.rejection_reasons.join(", ") || "no rejection reasons"}
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-muted-foreground">{loaded.data.crossChain.note}</p>
      {loaded.data.crossChain.links.length === 0 ? (
        <EmptyState
          title="Cross-chain links"
          detail={
            loaded.data.crossChain.empty_reason || "No cross-chain correlations are persisted yet."
          }
        />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.crossChain.links.slice(0, 12).map((row) => (
            <li key={`${row.left_token_id}:${row.right_token_id}:${row.link_type}`}>
              {row.link_type}: {row.left_token_id} ↔ {row.right_token_id} · confidence {row.confidence}
            </li>
          ))}
        </ul>
      )}
      {rows.length === 0 ? (
        <EmptyState title="Opportunities" detail={loaded.data.opportunities.empty_reason || "No opportunity rows yet."} />
      ) : (
        <OpportunityBoard rows={rows} />
      )}
    </div>
  );
}
