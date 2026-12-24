import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchMaeDecision } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function DecisionDetailPage({ params }: { params: Promise<{ decisionId: string }> }) {
  const { decisionId } = await params;
  const loaded = await loadPage(() => fetchMaeDecision(decisionId));
  if (loaded.error) {
    return <ErrorState title="Decision detail" detail={loaded.error} retryHref={`/agents/decisions/${decisionId}`} />;
  }
  const decision = loaded.data;
  if (!decision) {
    return <EmptyState title="Decision detail" detail="No persisted MAE decision matches this id." />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Decision provenance"
        title={`${String(decision.agent_name ?? "agent")} decision`}
        detail="GET /api/v1/mae/decisions/{id}. Fallback provenance stays labelled."
      />
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Decision" value={String(decision.decision ?? "unavailable")} />
        <Kpi label="Model" value={String(decision.model_name ?? "deterministic fallback")} />
        <Kpi label="Token" value={String(decision.symbol || decision.address || "unscoped")} />
      </section>
      <pre className="overflow-x-auto rounded border border-border bg-card p-4 font-mono text-[11px] text-muted-foreground">
        {JSON.stringify({ provenance: decision.provenance, evidence: decision.evidence }, null, 2)}
      </pre>
    </div>
  );
}
