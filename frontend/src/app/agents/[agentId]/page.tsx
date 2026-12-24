import Link from "next/link";
import { EmptyState, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchMaeDecisions, fetchMaeExecutions, fetchMaeStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

const AGENTS = ["scout", "filter", "analyst", "risk", "executor", "logger"];

export default async function AgentDetailPage({ params }: { params: Promise<{ agentId: string }> }) {
  const { agentId } = await params;
  if (!AGENTS.includes(agentId)) {
    return <EmptyState title="Agent detail" detail="Unknown agent. The command center exposes scout, filter, analyst, risk, executor, and logger only." />;
  }
  const loaded = await loadPage(async () => {
    const [status, decisions, executions] = await Promise.all([fetchMaeStatus(), fetchMaeDecisions(), fetchMaeExecutions()]);
    return { status, decisions, executions };
  });
  if (!loaded.data) {
    return <ErrorState title="Agent detail" detail={loaded.error || "Backend unavailable"} retryHref={`/agents/${agentId}`} />;
  }
  const agent = loaded.data.status.agents.find((item) => item.name === agentId);
  const rows = loaded.data.decisions.decisions.filter((row) => row.agent_name === agentId);
  const runs = loaded.data.executions.executions.filter((row) => row.agent_name === agentId);
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Decision provenance"
        title={`${agentId} agent`}
        detail="Structured input and output come from persisted MAE decisions. Fallback provenance stays labelled."
      />
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Status" value={agent?.status ?? "unavailable"} />
        <Kpi label="Last seen" value={agent?.last_seen_at ?? "unavailable"} />
        <Kpi label="Grok" value={loaded.data.status.grok_configured ? "configured" : "fallback"} />
      </section>
      <StatusBadge label={loaded.data.status.grok_configured ? "grok" : "deterministic fallback"} />
      {rows.length === 0 ? (
        <EmptyState title="Decisions" detail="No decisions for this agent in the latest page." />
      ) : (
        <div className="space-y-3">
          {rows.slice(0, 8).map((row) => (
            <article key={row.id} className="rounded border border-border bg-card p-4">
              <p className="font-mono text-xs text-muted-foreground">{row.created_at}</p>
              <p className="mt-1 text-sm">
                {row.decision} · {row.symbol || row.address || "unscoped"}
              </p>
              <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-muted-foreground">
                {JSON.stringify({ provenance: row.provenance, evidence: row.evidence, model: row.model_name }, null, 2)}
              </pre>
              <div className="mt-2 flex gap-3">
                <Link href={`/agents/decisions/${row.id}`} className="text-xs text-primary">
                  Open decision detail
                </Link>
                <Link href="/governance/audit" className="text-xs text-primary">
                  Open SHA-256 audit trail
                </Link>
              </div>
            </article>
          ))}
        </div>
      )}
      <p className="text-sm text-muted-foreground">{runs.length} executions for this agent in the latest page.</p>
    </div>
  );
}
