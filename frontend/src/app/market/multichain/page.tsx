import { Banner, EmptyState, ErrorState, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchMultichainStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function MultichainPage() {
  const loaded = await loadPage(async () => fetchMultichainStatus());
  if (!loaded.data) {
    return (
      <ErrorState
        title="Cross-Chain Intelligence"
        detail={loaded.error || "Backend unavailable"}
        retryHref="/market/multichain"
      />
    );
  }
  const data = loaded.data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Cross-Chain Intelligence"
        detail="Phase 8 records come from persisted adapter probes, token discovery, identity evidence, and readiness checks. Live execution stays unauthorized."
      />
      <Banner tone="info">
        Primary execution network {data.primary_execution_network} · live execution authorized{" "}
        {data.live_execution_authorized ? "yes" : "no"} · model {data.model_version}
      </Banner>
      {data.readiness.length === 0 ? (
        <EmptyState
          title="Chain readiness"
          detail={data.empty_reason || "No Phase 8 readiness records have been persisted yet."}
        />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Chain</th>
                <th>Ingestion</th>
                <th>Intelligence</th>
                <th>Security</th>
                <th>Simulation</th>
                <th>Execution</th>
              </tr>
            </thead>
            <tbody>
              {data.readiness.map((row) => (
                <tr key={row.chain}>
                  <td>{row.chain}</td>
                  <td>
                    <StatusBadge label={row.ingestion} />
                  </td>
                  <td>{row.intelligence}</td>
                  <td>{row.security}</td>
                  <td>{row.simulation}</td>
                  <td>{row.execution}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Provider health</h2>
        {data.provider_health.length === 0 ? (
          <EmptyState title="Provider health" detail="No provider health records have been persisted yet." />
        ) : (
          <ul className="space-y-1 text-sm">
            {data.provider_health.slice(0, 12).map((row) => (
              <li key={`${row.chain}-${row.observed_at}`}>
                {row.chain} · {row.provider} · {row.status} · {row.observed_at}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Normalized events</h2>
        {data.events.length === 0 ? (
          <EmptyState title="Chain events" detail="No normalized chain events have been persisted yet." />
        ) : (
          <ul className="space-y-1 text-sm">
            {data.events.slice(0, 12).map((row) => (
              <li key={`${row.network}-${row.tx_id}-${row.observed_at}`}>
                {row.network} · {row.tx_id} · block {row.block_ref ?? "unavailable"} · {row.confirmation} ·{" "}
                {row.provider}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Token identity relationships</h2>
        {data.identities.length === 0 ? (
          <EmptyState
            title="Token relationships"
            detail="No cross-chain token relationships have been persisted yet."
          />
        ) : (
          <ul className="space-y-1 text-sm">
            {data.identities.slice(0, 12).map((row) => (
              <li key={`${row.left_chain}-${row.left_address}-${row.right_chain}-${row.right_address}`}>
                {row.left_chain}:{row.left_address} · {row.right_chain}:{row.right_address} · {row.relationship} ·
                identity claimed {row.identity_claimed ? "yes" : "no"} · {row.source}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Cross-chain wallets</h2>
        {data.wallets.length === 0 ? (
          <EmptyState
            title="Wallet relationships"
            detail="No cross-chain wallet relationships have been persisted yet."
          />
        ) : (
          <ul className="space-y-1 text-sm">
            {data.wallets.slice(0, 12).map((row) => (
              <li key={`${row.left_chain}-${row.left_address}-${row.right_chain}-${row.right_address}`}>
                {row.left_chain}:{row.left_address} · {row.right_chain}:{row.right_address} · {row.relationship} ·
                ownership verified {row.ownership_verified ? "yes" : "no"}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Opportunity feed</h2>
        {data.opportunities.length === 0 ? (
          <EmptyState
            title="Opportunities"
            detail="No cross-chain opportunity records have been persisted yet."
          />
        ) : (
          <ul className="space-y-1 text-sm">
            {data.opportunities.slice(0, 12).map((row) => (
              <li key={row.id}>
                {row.chain} · {row.token} · confidence {row.confidence ?? "unavailable"} · realizable arbitrage{" "}
                {row.realizable_arbitrage ? "yes" : "no"} · expires {row.expires_at ?? "unavailable"}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
