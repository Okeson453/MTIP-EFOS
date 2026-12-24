import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchDeploymentReadiness, fetchMaeProposals, fetchMleOrders, fetchMlePositions, fetchMleQuote, fetchMleReceipts, fetchMleStatus, fetchRmeSigner } from "@/lib/api";
import { fetchMleAttempts, fetchMleReadiness, fetchMleReconciliation, fetchMleVenues } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { ExecutionGate } from "@/components/execution/ExecutionGate";

export const dynamic = "force-dynamic";

export default async function ExecutionPage() {
  const loaded = await loadPage(async () => {
    const [readiness, status, quote, orders, positions, receipts, signer, venues, attempts, mleReadiness, reconciliation, proposals] = await Promise.all([
      fetchDeploymentReadiness(),
      fetchMleStatus(),
      fetchMleQuote(),
      fetchMleOrders(),
      fetchMlePositions(),
      fetchMleReceipts(),
      fetchRmeSigner(),
      fetchMleVenues(),
      fetchMleAttempts(),
      fetchMleReadiness(),
      fetchMleReconciliation(),
      fetchMaeProposals(),
    ]);
    return { readiness, status, quote, orders, positions, receipts, signer, venues, attempts, mleReadiness, reconciliation, proposals };
  });
  if (!loaded.data) {
    return <ErrorState title="Live Execution" detail={loaded.error || "Backend unavailable"} retryHref="/execution" />;
  }
  const { readiness, status, quote, orders, positions, receipts, signer, venues, attempts, mleReadiness, reconciliation, proposals } = loaded.data;
  const liveOrders = orders.orders.filter((row) => row.mode === "live");
  const attemptRows = Array.isArray(attempts.attempts)
    ? (attempts.attempts as { id: string; stage: string; status: string; reason: string | null; result_label: string; broadcast: boolean; created_at: string | null }[])
    : [];
  const proposalId = proposals.proposals[0]?.id ?? null;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Execution & Books"
        title="Live Execution and Orders"
        detail="Paper fills stay on the paper ledger. Live orders and positions stay empty while broadcast is blocked."
      />
      <Banner tone={readiness.ready ? "up" : "danger"}>
        LIVE EXECUTION BLOCKED — ready: {String(readiness.ready)}. Broadcast {status.broadcast_allowed ? "allowed" : "blocked"}. MLE broadcast_allowed {String(mleReadiness.broadcast_allowed)}.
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
        {Array.isArray(mleReadiness.gate_reasons) ? (
          <p className="mt-2 text-sm text-muted-foreground">{(mleReadiness.gate_reasons as string[]).join(", ")}</p>
        ) : null}
      </section>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Mode" value={status.mode} />
        <Kpi label="Signer" value={signer.ready ? "ready" : signer.status} />
        <Kpi label="Quote" value={quote.available ? "PREVIEW ONLY" : quote.reason || "unavailable"} hint={quote.note} />
      </section>
      <ExecutionGate ready={readiness.ready} proposalId={proposalId} />
      <p className="text-sm text-muted-foreground">Venues loaded: {venues.venues.length}. Quote result label {quote.result_label}. Live fill {String(quote.live_fill)}.</p>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">MLE reconciliation</h2>
        <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-muted-foreground">{JSON.stringify(reconciliation, null, 2)}</pre>
      </section>
      <section className="overflow-x-auto rounded border border-border bg-card">
        <h2 className="px-4 pt-4 text-sm font-medium">Execution attempts</h2>
        {attemptRows.length === 0 ? (
          <p className="px-4 py-3 text-sm text-muted-foreground">{String(attempts.empty_reason || "No execution attempts are recorded.")}</p>
        ) : (
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Stage</th>
                <th>Status</th>
                <th>Label</th>
                <th>Broadcast</th>
                <th>Reason</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {attemptRows.map((row) => (
                <tr key={row.id}>
                  <td>{row.stage}</td>
                  <td>{row.status}</td>
                  <td>{row.result_label}</td>
                  <td>{String(row.broadcast)}</td>
                  <td>{row.reason || "—"}</td>
                  <td className="num">{row.created_at ?? "unavailable"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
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
