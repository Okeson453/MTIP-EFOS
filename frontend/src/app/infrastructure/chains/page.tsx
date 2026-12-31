import { Banner, ErrorState, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchAdapterHealth, fetchChainAnalytics, fetchCheckpoints, fetchIngestionStatus, fetchIntegrity, fetchMultichainStatus } from "@/lib/api";
import { fetchMleVenues, fetchRpcStatus } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { ChainProbe } from "@/components/chains/ChainProbe";

export const dynamic = "force-dynamic";

export default async function ChainsPage({
  searchParams,
}: {
  searchParams: Promise<{ chain?: string }>;
}) {
  const selected = (await searchParams).chain || "all";
  const loaded = await loadPage(async () => {
    const [analytics, adapters, ingestion, checkpoints, integrity, rpc, venues, multichain] = await Promise.all([
      fetchChainAnalytics(),
      fetchAdapterHealth(),
      fetchIngestionStatus(),
      fetchCheckpoints(),
      fetchIntegrity(),
      fetchRpcStatus(),
      fetchMleVenues(),
      fetchMultichainStatus(),
    ]);
    return { analytics, adapters, ingestion, checkpoints, integrity, rpc, venues, multichain };
  });
  if (!loaded.data) {
    return <ErrorState title="Multi-Chain and RPC" detail={loaded.error || "Backend unavailable"} retryHref="/infrastructure/chains" />;
  }
  const { analytics, adapters, rpc, multichain } = loaded.data;
  const visibleChains = selected === "all" ? analytics.chains : analytics.chains.filter((chain) => chain.slug === selected);
  const execution = visibleChains.filter((chain) => chain.execution_supported);
  const adaptersPresent = visibleChains.filter(
    (chain) =>
      Boolean(chain.capabilities?.signing) &&
      !chain.execution_supported &&
      chain.adapter_status === "up" &&
      chain.rpc_ok,
  );
  const adaptersUnverified = visibleChains.filter(
    (chain) =>
      Boolean(chain.capabilities?.signing) &&
      !chain.execution_supported &&
      (chain.adapter_status !== "up" || !chain.rpc_ok),
  );
  const reachability = visibleChains.filter(
    (chain) => !chain.execution_supported && !chain.capabilities?.signing,
  );
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Infrastructure & Governance"
        title="Multi-Chain and RPC"
        detail="Solana remains the primary execution network. Ethereum, BNB, Base, Arbitrum, and Polygon have independent adapters. Capability flags are not operational proof."
      />
      <Banner tone="info">
        MLE execution recorded {execution.length} · execution adapter verified {adaptersPresent.length} · execution adapter unverified {adaptersUnverified.length} · reachability-only {reachability.length} · RPC failover {rpc.failover_configured ? "configured" : "unconfigured"}
      </Banner>
      <div className="overflow-x-auto rounded border border-border bg-card">
        <table className="terminal-table">
          <thead>
            <tr>
              <th>Chain</th>
              <th>Adapter</th>
              <th>Latest ref</th>
              <th>RPC</th>
              <th>Execution</th>
              <th>Capabilities</th>
              <th>Tokens</th>
            </tr>
          </thead>
          <tbody>
            {visibleChains.map((chain) => (
              <tr key={chain.slug}>
                <td>{chain.name}</td>
                <td>
                  <StatusBadge label={chain.adapter_status} />
                </td>
                <td className="num">{chain.latest_ref ?? "unavailable"}</td>
                <td>{chain.rpc_ok ? "ok" : "down"}</td>
                <td>
                  {chain.execution_supported
                    ? "MLE execution recorded"
                    : chain.capabilities?.signing && chain.adapter_status === "up" && chain.rpc_ok
                      ? "execution adapter verified"
                      : chain.capabilities?.signing
                        ? "execution adapter unverified"
                        : "reachability-only"}
                </td>
                <td className="font-mono text-xs">
                  {chain.capabilities
                    ? Object.entries(chain.capabilities)
                        .filter(([, enabled]) => enabled)
                        .map(([name]) => name)
                        .join(", ") || "none"
                    : "unreported"}
                </td>
                <td className="num">{chain.token_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Phase 8 execution readiness</h2>
        {multichain.readiness.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            {multichain.empty_reason || "No Phase 8 readiness records have been persisted yet."}
          </p>
        ) : (
          <ul className="space-y-1 text-sm">
            {multichain.readiness.map((row) => (
              <li key={row.chain}>
                {row.chain} · ingestion {row.ingestion} · security {row.security} · simulation {row.simulation} ·
                execution {row.execution}
              </li>
            ))}
          </ul>
        )}
      </section>
      <ChainProbe chains={analytics.chains.map((chain) => chain.slug)} />
      <p className="text-sm text-muted-foreground">
        Adapters {adapters.adapters.length} · checkpoints {loaded.data.checkpoints.checkpoints.length} · venues {loaded.data.venues.venues.length}. Integrity and ingestion status are loaded from the existing public routes.
      </p>
    </div>
  );
}
