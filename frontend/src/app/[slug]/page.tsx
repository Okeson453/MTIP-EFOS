import { notFound } from "next/navigation";
import { EmptyState } from "@/components/EmptyState";
import {
  fetchAdapterHealth,
  fetchAgentStatus,
  fetchAuditEvents,
  fetchChains,
  fetchCheckpoints,
  fetchLaunches,
  fetchPairs,
  fetchPortfolio,
  fetchPublicConfig,
  fetchTokens,
  formatUsd,
  tokenLabel,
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
    if (slug === "scanner") {
      const [tokens, pairs] = await Promise.all([fetchTokens(), fetchPairs()]);
      if (tokens.tokens.length === 0 && pairs.pairs.length === 0) {
        return (
          <EmptyState
            title="Live Token Scanner"
            detail={tokens.empty_reason || emptyReason}
          />
        );
      }
      return (
        <div className="space-y-4">
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Token</th>
                  <th>Chain</th>
                  <th>Mint / contract</th>
                  <th>Price USD</th>
                  <th>Liquidity USD</th>
                  <th>Mint revoked</th>
                </tr>
              </thead>
              <tbody>
                {tokens.tokens.map((token) => (
                  <tr key={token.id} className="border-t border-terminal-line">
                    <td className="px-4 py-2">{tokenLabel(token.symbol, token.name, token.address)}</td>
                    <td>{token.chain}</td>
                    <td className="font-mono text-xs">{token.address}</td>
                    <td className="font-mono">{formatUsd(token.price_usd)}</td>
                    <td className="font-mono">{formatUsd(token.liquidity_usd)}</td>
                    <td>
                      {token.mint_authority_revoked === null
                        ? "unverified"
                        : token.mint_authority_revoked
                          ? "yes"
                          : "no"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Pair</th>
                  <th>Venue</th>
                  <th>Base</th>
                  <th>Quote</th>
                  <th>Chain</th>
                </tr>
              </thead>
              <tbody>
                {pairs.pairs.map((pair) => (
                  <tr key={pair.id} className="border-t border-terminal-line">
                    <td className="px-4 py-2 font-mono text-xs">{pair.pair_address}</td>
                    <td>{pair.venue}</td>
                    <td>{pair.base_symbol || pair.base_address.slice(0, 8)}</td>
                    <td>{pair.quote_symbol || pair.quote_address.slice(0, 8)}</td>
                    <td>{pair.chain}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      );
    }

    if (slug === "launches") {
      const data = await fetchLaunches();
      if (data.launches.length === 0) {
        return <EmptyState title="New Token Launches" detail={data.empty_reason || emptyReason} />;
      }
      return (
        <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
          <table className="w-full text-left text-sm">
            <thead className="font-mono text-xs uppercase text-terminal-muted">
              <tr>
                <th className="px-4 py-3">Token</th>
                <th>Launchpad</th>
                <th>Mint</th>
                <th>Deployer</th>
                <th>Launched</th>
                <th>Mint revoked</th>
              </tr>
            </thead>
            <tbody>
              {data.launches.map((launch) => (
                <tr key={launch.id} className="border-t border-terminal-line">
                  <td className="px-4 py-2">
                    {tokenLabel(launch.symbol, launch.name, launch.token_address)}
                  </td>
                  <td>{launch.launchpad}</td>
                  <td className="font-mono text-xs">{launch.token_address}</td>
                  <td className="font-mono text-xs">{launch.deployer ?? "—"}</td>
                  <td className="font-mono text-xs">{launch.launched_at ?? "unavailable"}</td>
                  <td>
                    {launch.mint_authority_revoked === null
                      ? "unverified"
                      : launch.mint_authority_revoked
                        ? "yes"
                        : "no"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    if (slug === "chains") {
      const [data, health, checkpoints] = await Promise.all([
        fetchChains(),
        fetchAdapterHealth(),
        fetchCheckpoints(),
      ]);
      const healthBySlug = Object.fromEntries(health.adapters.map((row) => [row.slug, row]));
      return (
        <div className="space-y-4">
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
                  <th>Latest ref</th>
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
                    <td className="text-terminal-muted">
                      {healthBySlug[chain.slug]?.status || chain.adapter_status}
                    </td>
                    <td className="font-mono text-xs">
                      {healthBySlug[chain.slug]?.latest_ref || chain.latest_ref || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Checkpoint</th>
                  <th>Worker</th>
                  <th>Cursor</th>
                  <th>Heartbeat</th>
                </tr>
              </thead>
              <tbody>
                {checkpoints.checkpoints.map((row) => (
                  <tr key={`${row.worker_name}-${row.chain_slug}`} className="border-t border-terminal-line">
                    <td className="px-4 py-2">{row.chain_slug}</td>
                    <td>{row.worker_name}</td>
                    <td className="font-mono text-xs">{row.cursor}</td>
                    <td className="font-mono text-xs">{row.heartbeat_at ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
