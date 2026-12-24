import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchHrePaper, fetchHreShadow, fetchRmeStops, fetchRmeTrailing, formatUsd } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { PaperControls } from "@/components/paper/PaperControls";

export const dynamic = "force-dynamic";

export default async function PaperTradingPage({
  searchParams,
}: {
  searchParams: Promise<{ strategy?: string }>;
}) {
  const { strategy } = await searchParams;
  const loaded = await loadPage(async () => {
    const [paper, shadow, stops, trailing] = await Promise.all([fetchHrePaper(), fetchHreShadow(), fetchRmeStops(), fetchRmeTrailing()]);
    return { paper, shadow, stops, trailing };
  });
  if (!loaded.data) {
    return <ErrorState title="Paper Trading" detail={loaded.error || "Backend unavailable"} retryHref="/paper-trading" />;
  }
  const { paper, shadow, stops, trailing } = loaded.data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Execution & Books"
        title="Paper Trading"
        detail="Paper and shadow PnL are never shown as live realized profit."
      />
      <Banner tone="warn">PAPER TRADING BOOK — SIMULATED EXECUTION ONLY</Banner>
      {strategy ? <Banner tone="info">Strategy context {strategy} was passed for paper deployment. The paper API still runs the existing cycle, not a per-strategy order ticket.</Banner> : null}
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Paper cash" value={formatUsd(paper.account.cash_usd)} hint="label paper" />
        <Kpi label="Paper equity" value={formatUsd(paper.account.equity_usd)} hint="label paper" />
        <Kpi label="Paper realized PnL" value={formatUsd(paper.account.paper_realized_pnl_usd)} hint="never live profit" />
      </section>
      <PaperControls stops={stops.events.length} trailing={trailing.events.length} />
      {paper.positions.length === 0 ? (
        <EmptyState title="Open paper positions" detail={paper.empty_reason || "No paper positions are open."} />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Quantity</th>
                <th>Entry</th>
                <th>Label</th>
              </tr>
            </thead>
            <tbody>
              {paper.positions.map((row) => (
                <tr key={row.id}>
                  <td>{row.symbol || row.address}</td>
                  <td className="num">{row.quantity}</td>
                  <td className="num">{formatUsd(row.avg_entry_price_usd)}</td>
                  <td>{row.result_label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <section className="overflow-x-auto rounded border border-border bg-card">
        <h2 className="px-4 pt-4 text-sm font-medium">Simulated fill ledger</h2>
        <table className="terminal-table">
          <thead>
            <tr>
              <th>Side</th>
              <th>Status</th>
              <th>Fill</th>
              <th>Slippage bps</th>
              <th>When</th>
            </tr>
          </thead>
          <tbody>
            {paper.trades.map((row) => (
              <tr key={row.id}>
                <td>{row.side}</td>
                <td>{row.status}</td>
                <td className="num">{formatUsd(row.simulated_fill_price_usd)}</td>
                <td className="num">{row.slippage_bps ?? "unavailable"}</td>
                <td className="num">{row.executed_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <p className="text-sm text-muted-foreground">
        Shadow book {shadow.status} · simulated PnL {formatUsd(shadow.simulated_pnl_usd)} · never live profit. There is no manual close-position endpoint; paper exits follow the paper cycle and RME stops.
      </p>
    </div>
  );
}
