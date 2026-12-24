import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchDeploymentReadiness, fetchMleOrders, fetchMlePositions, fetchMleQuote, fetchMleReceipts, fetchMleStatus, fetchRmeSigner } from "@/lib/api";
import { fetchMleAttempts, fetchMleVenues } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { ExecutionGate } from "@/components/execution/ExecutionGate";

export const dynamic = "force-dynamic";

export default async function ExecutionPage() {
  const loaded = await loadPage(async () => {
    const [readiness, status, quote, orders, positions, receipts, signer, venues, attempts] = await Promise.all([
      fetchDeploymentReadiness(),
      fetchMleStatus(),
      fetchMleQuote(),
      fetchMleOrders(),
      fetchMlePositions(),
      fetchMleReceipts(),
      fetchRmeSigner(),
      fetchMleVenues(),
      fetchMleAttempts(),
    ]);
    return { readiness, status, quote, orders, positions, receipts, signer, venues, attempts };
  });
  if (!loaded.data) {
    return <ErrorState title="Live Execution" detail={loaded.error || "Backend unavailable"} retryHref="/execution" />;
  }
  const { readiness, status, quote, orders, positions, receipts, signer, venues } = loaded.data;
  const liveOrders = orders.orders.filter((row) => row.mode === "live");
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Execution & Books"
        title="Live Execution and Orders"
        detail="Paper fills stay on the paper ledger. Live orders and positions stay empty while broadcast is blocked."
      />
      <Banner tone={readiness.ready ? "up" : "danger"}>
        LIVE EXECUTION BLOCKED — ready: {String(readiness.ready)}. Broadcast {status.broadcast_allowed ? "allowed" : "blocked"}.
      </Banner>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Five-gate readiness checklist</h2>
        <ul className="mt-3 space-y-1 font-mono text-xs">
          {Object.entries(readiness.checks).map(([name, check]) => (
            <li key={name}>
              {check.ok ? "ok" : "blocked"} · {name} · {check.detail}
            </li>
          ))}
        </ul>
        {readiness.blocked_reasons.length ? <p className="mt-2 text-sm text-warn">{readiness.blocked_reasons.join(", ")}</p> : null}
      </section>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Mode" value={status.mode} />
        <Kpi label="Signer" value={signer.ready ? "ready" : signer.status} />
        <Kpi label="Quote" value={quote.available ? "PREVIEW ONLY" : quote.reason || "unavailable"} hint={quote.note} />
      </section>
      <ExecutionGate ready={readiness.ready} />
      <p className="text-sm text-muted-foreground">Venues loaded: {venues.venues.length}. Quote result label {quote.result_label}. Live fill {String(quote.live_fill)}.</p>
      {liveOrders.length === 0 ? (
        <EmptyState title="Live orders" detail={orders.empty_reason || "No live orders. Paper orders are not shown on this live book."} />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Side</th>
                <th>Status</th>
                <th>Tx</th>
              </tr>
            </thead>
            <tbody>
              {liveOrders.map((row) => (
                <tr key={row.id}>
                  <td>{row.symbol || "—"}</td>
                  <td>{row.side}</td>
                  <td>{row.status}</td>
                  <td className="font-mono text-xs">{row.tx_hash || "unavailable"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {positions.live.length === 0 ? (
        <EmptyState title="Live positions" detail="No live positions. Paper positions are excluded from this book." />
      ) : (
        <ul className="space-y-2 text-sm">
          {positions.live.map((row) => (
            <li key={row.id} className="font-mono">
              {row.symbol || row.address} · {row.quantity} · {row.result_label}
            </li>
          ))}
        </ul>
      )}
      <p className="text-sm text-muted-foreground">Live receipts {receipts.receipts.length}.</p>
    </div>
  );
}
