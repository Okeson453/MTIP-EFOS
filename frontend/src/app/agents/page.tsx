import Link from "next/link";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchMaeChallenges, fetchMaeDecisions, fetchMaeExecutions, fetchMaeStatus } from "@/lib/api";
import { fetchMaeHeartbeats } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { MaeRunButton } from "@/components/agents/MaeRunButton";

export const dynamic = "force-dynamic";

export default async function AgentsPage() {
  const loaded = await loadPage(async () => {
    const [status, decisions, executions, heartbeats, challenges] = await Promise.all([
      fetchMaeStatus(),
      fetchMaeDecisions(),
      fetchMaeExecutions(),
      fetchMaeHeartbeats(),
      fetchMaeChallenges(),
    ]);
    return { status, decisions, executions, heartbeats, challenges };
  });
  if (!loaded.data) {
    return <ErrorState title="Six-agent command center" detail={loaded.error || "Backend unavailable"} retryHref="/agents" />;
  }
  const { status, decisions, executions, heartbeats, challenges } = loaded.data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Quantitative & AI"
        title="Six-Agent Command Center"
        detail="Scout to Filter to Analyst to Risk to Executor to Logger. Placeholder outputs are never shown."
      />
      <Banner tone={status.grok_configured ? "up" : "warn"}>
        {status.grok_configured
          ? "Grok is configured for this runtime."
          : "Deterministic fallback is active because the xAI key is unset. Runtime status degraded_no_xai_key."}
      </Banner>
      <MaeRunButton />
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Runtime" value={status.runtime_status} />
        <Kpi label="Tokens" value={String(status.costs.total_tokens)} />
        <Kpi label="API cost" value={status.costs.cost_available ? status.costs.cost_usd || "unavailable" : "unavailable"} />
      </section>
      <ol className="grid gap-2 md:grid-cols-6">
        {status.handoff.map((name, index) => {
          const agent = status.agents.find((item) => item.name === name);
          return (
            <li key={name} className="rounded border border-border bg-card p-3">
              <p className="font-mono text-[11px] text-muted-foreground">0{index + 1}</p>
              <Link href={`/agents/${name}`} className="text-sm text-primary">
                {name}
              </Link>
              <p className="mt-1 text-xs">{agent?.status ?? "unavailable"}</p>
              <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                analyzed {String(agent?.detail.analyzed ?? "unavailable")} · skipped {String(agent?.detail.skipped ?? "unavailable")}
              </p>
              <p className="font-mono text-[11px] text-muted-foreground">latency ms unavailable</p>
            </li>
          );
        })}
      </ol>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Heartbeats</h2>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {heartbeats.heartbeats.map((row) => (
            <li key={row.agent_name} className="flex items-center justify-between text-sm">
              <span>{row.agent_name}</span>
              <StatusBadge label={row.status} />
            </li>
          ))}
        </ul>
      </section>
      <section className="overflow-x-auto rounded border border-border bg-card">
        <h2 className="px-4 pt-4 text-sm font-medium">Live handoff stream</h2>
        <table className="terminal-table">
          <thead>
            <tr>
              <th>Agent</th>
              <th>Decision</th>
              <th>Token</th>
              <th>Provenance</th>
              <th>When</th>
            </tr>
          </thead>
          <tbody>
            {decisions.decisions.slice(0, 20).map((row) => (
              <tr key={row.id}>
                <td>
                  <Link href={`/agents/decisions/${row.id}`} className="text-primary">
                    {row.agent_name}
                  </Link>
                </td>
                <td>{row.decision}</td>
                <td>{row.symbol || row.address || "—"}</td>
                <td className="font-mono text-xs">{String(row.provenance.source ?? "unknown")}</td>
                <td className="num">{row.created_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="px-4 py-3 text-xs text-muted-foreground">{executions.executions.length} recent executions loaded.</p>
      </section>
      <p className="text-xs text-muted-foreground">{challenges.note}</p>
      {challenges.challenges.length === 0 ? (
        <EmptyState
          title="Decision Checker"
          detail={challenges.empty_reason || "No Decision Checker reviews have been persisted yet."}
        />
      ) : (
        <ul className="space-y-1 text-sm">
          {challenges.challenges.slice(0, 12).map((row) => (
            <li key={`${row.token_id}:${row.observed_at}`}>
              {row.token_id}: {row.allow ? "allow" : "challenge"} · {row.reasons.join(", ") || "none"}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
