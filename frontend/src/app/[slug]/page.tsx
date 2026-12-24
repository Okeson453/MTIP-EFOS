import { notFound } from "next/navigation";
import { EmptyState } from "@/components/EmptyState";
import {
  fetchAgentStatus,
  fetchAuditEvents,
  fetchChains,
  fetchPortfolio,
  fetchPublicConfig,
} from "@/lib/api";
import { NAV_SECTIONS, sectionByHref } from "@/lib/nav";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ slug: string }>;
};

export default async function SectionPage({ params }: Props) {
  const { slug } = await params;
  const section = sectionByHref(`/${slug}`);
  if (!section || section.href === "/") {
    notFound();
  }

  const index = NAV_SECTIONS.findIndex((item) => item.id === section.id) + 1;

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">
          {String(index).padStart(2, "0")}
        </p>
        <h2 className="mt-1 text-2xl font-semibold">{section.label}</h2>
        <p className="mt-2 max-w-3xl text-sm text-terminal-muted">{section.summary}</p>
        <p className="mt-1 font-mono text-xs text-terminal-muted">Delivery phase {section.phase}</p>
      </div>
      <SectionBody slug={slug} emptyReason={section.emptyReason} />
    </div>
  );
}

async function SectionBody({ slug, emptyReason }: { slug: string; emptyReason: string }) {
  try {
    if (slug === "chains") {
      const data = await fetchChains();
      return (
        <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
          <table className="w-full text-left text-sm">
            <thead className="font-mono text-xs uppercase text-terminal-muted">
              <tr>
                <th className="px-4 py-3">Chain</th>
                <th>Family</th>
                <th>Native</th>
                <th>Enabled</th>
                <th>Priority</th>
                <th>Adapter</th>
              </tr>
            </thead>
            <tbody>
              {data.chains.map((chain) => (
                <tr key={chain.id} className="border-t border-terminal-line">
                  <td className="px-4 py-2">{chain.name}</td>
                  <td>{chain.family}</td>
                  <td className="font-mono">{chain.native_symbol}</td>
                  <td>{chain.is_enabled ? "yes" : "no"}</td>
                  <td>{chain.is_production_priority ? "solana-priority" : "—"}</td>
                  <td className="text-terminal-muted">{chain.adapter_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    if (slug === "audit") {
      const data = await fetchAuditEvents();
      if (data.events.length === 0) {
        return <EmptyState title="Audit log" detail={emptyReason} />;
      }
      return (
        <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
          <table className="w-full text-left text-sm">
            <thead className="font-mono text-xs uppercase text-terminal-muted">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Hash</th>
              </tr>
            </thead>
            <tbody>
              {data.events.map((event) => (
                <tr key={event.id} className="border-t border-terminal-line">
                  <td className="px-4 py-2 font-mono text-xs">{event.occurred_at}</td>
                  <td>{event.actor}</td>
                  <td>{event.action}</td>
                  <td className="font-mono text-xs text-terminal-muted">{event.event_hash.slice(0, 12)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    if (slug === "settings") {
      const config = await fetchPublicConfig();
      return (
        <pre className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel p-4 font-mono text-xs text-terminal-muted">
          {JSON.stringify(config, null, 2)}
        </pre>
      );
    }

    if (slug === "agents") {
      const data = await fetchAgentStatus();
      return (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-3">
            {data.agents.map((agent) => (
              <div key={agent.name} className="rounded border border-terminal-line bg-terminal-panel p-4">
                <p className="font-mono text-xs uppercase text-terminal-accent">{agent.name}</p>
                <p className="mt-2 text-sm text-terminal-muted">{agent.status}</p>
              </div>
            ))}
          </div>
          <EmptyState title="Agent outputs" detail={data.empty_reason} />
        </div>
      );
    }

    if (slug === "portfolio") {
      const data = await fetchPortfolio();
      return (
        <EmptyState
          title="Portfolio"
          detail={`${data.empty_reason} Recorded positions: ${data.positions}.`}
        />
      );
    }
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Unable to load live backend data";
    return <EmptyState title="Backend unavailable" detail={detail} />;
  }

  return <EmptyState title="Awaiting live data" detail={emptyReason} />;
}
