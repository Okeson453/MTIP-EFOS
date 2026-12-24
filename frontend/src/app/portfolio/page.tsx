import { Banner, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchPortfolio, fetchTaeStatus, formatDashboardMetric } from "@/lib/api";
import { fetchTaePerformance, fetchTransactions } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { PortfolioBooks } from "@/components/portfolio/PortfolioBooks";

export const dynamic = "force-dynamic";

export default async function PortfolioPage() {
  const loaded = await loadPage(async () => {
    const [status, portfolio, live, paper, shadow, simulated, transactions] = await Promise.all([
      fetchTaeStatus(),
      fetchPortfolio(),
      fetchTaePerformance("live"),
      fetchTaePerformance("paper"),
      fetchTaePerformance("shadow"),
      fetchTaePerformance("simulated"),
      fetchTransactions(),
    ]);
    return { status, portfolio, live, paper, shadow, simulated, transactions };
  });
  if (!loaded.data) {
    return <ErrorState title="Portfolio and Accounting" detail={loaded.error || "Backend unavailable"} retryHref="/portfolio" />;
  }
  const { status, portfolio, transactions } = loaded.data;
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
      <PortfolioBooks
        books={status.books}
        performance={{
          live: loaded.data.live,
          paper: loaded.data.paper,
          shadow: loaded.data.shadow,
          simulated: loaded.data.simulated,
        }}
        transactions={transactions.transactions}
      />
      <p className="text-sm text-muted-foreground">{status.note}</p>
      <p className="sr-only">{formatDashboardMetric(status.books.live.pnl.lifetime)}</p>
    </div>
  );
}
