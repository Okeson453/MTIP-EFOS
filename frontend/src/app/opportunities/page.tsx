import { Banner, EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchMseOpportunities, fetchMseRegime, fetchOpportunityRankings } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { OpportunityBoard } from "@/components/opportunities/OpportunityBoard";

export const dynamic = "force-dynamic";

export default async function OpportunitiesPage() {
  const loaded = await loadPage(async () => {
    const [opportunities, regime, rankings] = await Promise.all([
      fetchMseOpportunities(),
      fetchMseRegime(),
      fetchOpportunityRankings(),
    ]);
    return { opportunities, regime, rankings };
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
      {rows.length === 0 ? (
        <EmptyState title="Opportunities" detail={loaded.data.opportunities.empty_reason || "No opportunity rows yet."} />
      ) : (
        <OpportunityBoard rows={rows} />
      )}
    </div>
  );
}
