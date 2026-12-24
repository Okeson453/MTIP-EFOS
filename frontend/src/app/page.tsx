import { EmptyState } from "@/components/EmptyState";
import { StatusPill } from "@/components/StatusPill";
import {
  fetchIngestionStatus,
  fetchReady,
  fetchSubsystems,
  fetchSystemStatus,
  fetchTokens,
  formatUsd,
  tokenLabel,
} from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  let statusError: string | null = null;
  let system: Awaited<ReturnType<typeof fetchSystemStatus>> | null = null;
  let ready: Awaited<ReturnType<typeof fetchReady>> | null = null;
  let subsystems: Awaited<ReturnType<typeof fetchSubsystems>> | null = null;
  let ingestion: Awaited<ReturnType<typeof fetchIngestionStatus>> | null = null;
  let tokens: Awaited<ReturnType<typeof fetchTokens>> | null = null;

  try {
    [system, ready, subsystems, ingestion, tokens] = await Promise.all([
      fetchSystemStatus(),
      fetchReady(),
      fetchSubsystems(),
      fetchIngestionStatus(),
      fetchTokens(),
    ]);
  } catch (error) {
    statusError = error instanceof Error ? error.message : "Unable to reach the API";
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">01</p>
        <h2 className="mt-1 text-2xl font-semibold">Overview Dashboard</h2>
        <p className="mt-2 max-w-3xl text-sm text-terminal-muted">
          Live backend health, adapter integrity, and ingested market records. PnL stays blank until
          deterministic accounting exists. Missing prices are shown as unavailable.
        </p>
      </div>

      {statusError ? (
        <EmptyState title="Backend unavailable" detail={statusError} />
      ) : (
        <>
          <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Trading mode</p>
              <p className="mt-2 text-lg">{system?.trading_mode}</p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Market data</p>
              <p className="mt-2 text-lg">
                {ingestion?.integrity.market_data_reliable ? "reliable" : "unreliable"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">New trades eligible</p>
              <p className="mt-2 text-lg">
                {ingestion?.integrity.new_trades_eligible ? "yes" : "blocked"}
              </p>
            </div>
            <div className="rounded border border-terminal-line bg-terminal-panel p-4">
              <p className="font-mono text-xs text-terminal-muted">Ingested tokens</p>
              <p className="mt-2 text-lg">{ingestion?.counts.tokens ?? system?.counts.tokens ?? "—"}</p>
            </div>
          </section>

          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Dependency readiness</h3>
            <div className="mt-3 flex flex-wrap gap-2">
              {ready
                ? Object.entries(ready.checks).map(([name, check]) => (
                    <StatusPill key={name} label={name} status={check.status} />
                  ))
                : null}
              {ingestion
                ? Object.entries(ingestion.integrity.feeds).map(([name, status]) => (
                    <StatusPill key={name} label={name} status={status} />
                  ))
                : null}
            </div>
            {ingestion && ingestion.integrity.reasons.length > 0 ? (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-terminal-muted">
                {ingestion.integrity.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            ) : null}
          </section>

          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Subsystems</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="py-2">Code</th>
                    <th>Name</th>
                    <th>Phase</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {subsystems?.subsystems.map((item) => (
                    <tr key={item.code} className="border-t border-terminal-line">
                      <td className="py-2 font-mono text-terminal-accent">{item.code}</td>
                      <td>{item.name}</td>
                      <td>{item.phase}</td>
                      <td className="text-terminal-muted">{item.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {tokens && tokens.tokens.length > 0 ? (
            <section className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
              <table className="w-full text-left text-sm">
                <thead className="font-mono text-xs uppercase text-terminal-muted">
                  <tr>
                    <th className="px-4 py-3">Token</th>
                    <th>Chain</th>
                    <th>Price USD</th>
                    <th>Liquidity USD</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody>
                  {tokens.tokens.slice(0, 12).map((token) => (
                    <tr key={token.id} className="border-t border-terminal-line">
                      <td className="px-4 py-2">
                        {tokenLabel(token.symbol, token.name, token.address)}
                      </td>
                      <td>{token.chain}</td>
                      <td className="font-mono">{formatUsd(token.price_usd)}</td>
                      <td className="font-mono">{formatUsd(token.liquidity_usd)}</td>
                      <td className="text-terminal-muted">{token.performance_source ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ) : (
            <EmptyState
              title="Market activity"
              detail={
                tokens?.empty_reason ||
                "No live token records are available yet. The ingestion worker writes only real provider data."
              }
            />
          )}
        </>
      )}
    </div>
  );
}
