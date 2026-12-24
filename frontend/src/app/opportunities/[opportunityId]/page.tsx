import Link from "next/link";
import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchMaeDecisions, fetchMseOpportunities, tokenLabel } from "@/lib/api";
import { fetchOpportunityHistory } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function OpportunityDetailPage({ params }: { params: Promise<{ opportunityId: string }> }) {
  const { opportunityId } = await params;
  const loaded = await loadPage(async () => {
    const [board, history, decisions] = await Promise.all([
      fetchMseOpportunities(200),
      fetchOpportunityHistory(opportunityId),
      fetchMaeDecisions(),
    ]);
    return { board, history, decisions };
  });
  if (loaded.error) {
    return <ErrorState title="Opportunity detail" detail={loaded.error} retryHref={`/opportunities/${opportunityId}`} />;
  }
  const row = loaded.data?.board.opportunities.find((item) => item.token_id === opportunityId);
  if (!row) {
    return <EmptyState title="Opportunity detail" detail="No persisted opportunity matches this token id." />;
  }
  const components = (row.opportunity_detail as { components?: Record<string, unknown> }).components ?? {};
  const trail = (loaded.data?.decisions.decisions ?? []).filter((decision) => decision.token_id === opportunityId || decision.address === row.address);
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="MSE breakdown"
        title={tokenLabel(row.symbol, row.name, row.address)}
        detail="Score components appear only when the MSE payload includes them. Blocked scores stay blocked."
      />
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Score" value={row.opportunity_score ?? "blocked"} />
        <Kpi label="Status" value={row.opportunity_status} />
        <Kpi label="MCIE verdict" value={row.verdict} />
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Factor attribution</h2>
        {Object.keys(components).length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">No component scores are present for this opportunity.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {Object.entries(components).map(([key, value]) => (
              <li key={key} className="text-sm">
                <span className="font-mono text-xs text-muted-foreground">{key}</span> {String(value)}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Score history</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {(loaded.data?.history.history ?? []).map((item) => (
            <li key={item.scored_at} className="font-mono text-xs">
              {item.scored_at} · {item.status} · {item.score ?? "blocked"}
            </li>
          ))}
        </ul>
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Six-agent evaluation trail</h2>
        {trail.length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">No MAE decisions are linked to this token in the latest decision page.</p>
        ) : (
          <ul className="mt-3 space-y-2 text-sm">
            {trail.map((decision) => (
              <li key={decision.id}>
                <Link href={`/agents/${decision.agent_name}`} className="text-primary">
                  {decision.agent_name}
                </Link>{" "}
                · {decision.decision}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
