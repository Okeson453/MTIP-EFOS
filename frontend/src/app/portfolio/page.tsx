import { Banner, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchPortfolio, fetchTaeStatus, formatDashboardMetric } from "@/lib/api";
import { fetchLedgerOrders, fetchLedgerPositions, fetchLedgerWallets, fetchTaeCosts, fetchTaePerformance, fetchTransactions } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { PortfolioBooks } from "@/components/portfolio/PortfolioBooks";
import { PortfolioOps } from "@/components/portfolio/PortfolioOps";

export const dynamic = "force-dynamic";

export default async function PortfolioPage() {
  const loaded = await loadPage(async () => {
    const [status, portfolio, live, paper, shadow, simulated, transactions, liveCosts, paperCosts, shadowCosts, simulatedCosts, wallets, positions, orders] =
      await Promise.all([
        fetchTaeStatus(),
        fetchPortfolio(),
        fetchTaePerformance("live"),
        fetchTaePerformance("paper"),
        fetchTaePerformance("shadow"),
        fetchTaePerformance("simulated"),
        fetchTransactions(),
        fetchTaeCosts("live"),
        fetchTaeCosts("paper"),
        fetchTaeCosts("shadow"),
        fetchTaeCosts("simulated"),
        fetchLedgerWallets(),
        fetchLedgerPositions(),
        fetchLedgerOrders(),
      ]);
    return { status, portfolio, live, paper, shadow, simulated, transactions, liveCosts, paperCosts, shadowCosts, simulatedCosts, wallets, positions, orders };
  });
  if (!loaded.data) {
    return <ErrorState title="Portfolio and Accounting" detail={loaded.error || "Backend unavailable"} retryHref="/portfolio" />;
  }
  const { status, portfolio, transactions } = loaded.data;
  const asCosts = (payload: Record<string, unknown>) => ({
    result_label: String(payload.result_label ?? "unavailable"),
    costs: (payload.costs ?? {}) as Record<string, { value: string | null; available: boolean; state: string }>,
  });
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Execution & Books"
        title="Portfolio and Accounting TAE"
        detail="Paper, shadow, and simulated PnL are never live profit. Missing values stay unavailable, unconfigured, or insufficient_sample."
      />
      <Banner tone={status.live_pnl_available ? "up" : "warn"}>
        Live PnL {status.live_pnl_available ? "available" : "unavailable"} · ledger live PnL {portfolio.pnl_available ? portfolio.pnl : "unavailable"}
      </Banner>
      <PortfolioOps />
      <PortfolioBooks
        books={status.books}
        performance={{
          live: loaded.data.live,
          paper: loaded.data.paper,
          shadow: loaded.data.shadow,
          simulated: loaded.data.simulated,
        }}
        transactions={transactions.transactions}
        costs={{
          live: asCosts(loaded.data.liveCosts),
          paper: asCosts(loaded.data.paperCosts),
          shadow: asCosts(loaded.data.shadowCosts),
          simulated: asCosts(loaded.data.simulatedCosts),
        }}
        wallets={loaded.data.wallets.wallets}
        positions={loaded.data.positions}
        orders={loaded.data.orders.orders}
      />
      <p className="text-sm text-muted-foreground">{status.note}</p>
      <p className="sr-only">{formatDashboardMetric(status.books.live.pnl.lifetime)}</p>
    </div>
  );
}
