import { Banner, EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchMseOpportunities, fetchMseRegime } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { OpportunityBoard } from "@/components/opportunities/OpportunityBoard";

export const dynamic = "force-dynamic";

export default async function OpportunitiesPage() {
  const loaded = await loadPage(async () => {
    const [opportunities, regime] = await Promise.all([fetchMseOpportunities(), fetchMseRegime()]);
    return { opportunities, regime };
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
      {rows.length === 0 ? (
        <EmptyState title="Opportunities" detail={loaded.data.opportunities.empty_reason || "No opportunity rows yet."} />
      ) : (
        <OpportunityBoard rows={rows} />
      )}
    </div>
  );
}
