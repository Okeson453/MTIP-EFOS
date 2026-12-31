import { Banner, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchCapitalStatus, fetchPortfolio, fetchTaeStatus, formatDashboardMetric, formatUsd } from "@/lib/api";
import { fetchLedgerOrders, fetchLedgerPositions, fetchLedgerWallets, fetchTaeCosts, fetchTaePerformance, fetchTransactions } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { PortfolioBooks } from "@/components/portfolio/PortfolioBooks";
import { PortfolioOps } from "@/components/portfolio/PortfolioOps";

export const dynamic = "force-dynamic";

export default async function PortfolioPage() {
  const loaded = await loadPage(async () => {
    const [status, portfolio, live, paper, shadow, simulated, transactions, liveCosts, paperCosts, shadowCosts, simulatedCosts, wallets, positions, orders, capital] =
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
        fetchCapitalStatus(),
      ]);
    return { status, portfolio, live, paper, shadow, simulated, transactions, liveCosts, paperCosts, shadowCosts, simulatedCosts, wallets, positions, orders, capital };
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
      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Phase 9 accounting and compounding</h2>
        {loaded.data.capital.empty_reason ? (
          <p className="text-sm text-muted-foreground">{loaded.data.capital.empty_reason}</p>
        ) : (
          <ul className="space-y-1 text-sm">
            <li>Starting capital {String(loaded.data.capital.accounting.starting_capital_usd ?? "unavailable")}</li>
            <li>Start-of-day equity {String(loaded.data.capital.accounting.starting_of_day_equity_usd ?? "unavailable")}</li>
            <li>Current equity {String(loaded.data.capital.accounting.current_equity_usd ?? "unavailable")}</li>
            <li>Realized net PnL {String(loaded.data.capital.accounting.realized_net_pnl_usd ?? "unavailable")}</li>
            <li>
              Unrealized PnL{" "}
              {loaded.data.capital.accounting.unrealized_pnl_usd == null
                ? "unavailable"
                : formatUsd(String(loaded.data.capital.accounting.unrealized_pnl_usd))}
            </li>
            <li>Available capital {String(loaded.data.capital.accounting.available_trading_capital_usd ?? "unavailable")}</li>
            <li>Protected reserve {String(loaded.data.capital.accounting.protected_reserve_usd ?? "unavailable")}</li>
            <li>Reserved capital {String(loaded.data.capital.accounting.reserved_capital_usd ?? "unavailable")}</li>
            <li>Compounded capital {String(loaded.data.capital.accounting.compounded_capital_usd ?? "unavailable")}</li>
            <li>
              Daily net return{" "}
              {loaded.data.capital.daily.daily_net_return_pct == null
                ? "unavailable"
                : Number(loaded.data.capital.daily.daily_net_return_pct).toFixed(4)}
            </li>
            <li>Cashflow net {String(loaded.data.capital.accounting.cashflow_net_usd ?? "unavailable")}</li>
            <li>
              Deposits counted as profit{" "}
              {loaded.data.capital.accounting.deposits_counted_as_profit ? "yes" : "no"}
            </li>
            <li>
              Phase 9 reconciliation{" "}
              {String(
                (loaded.data.capital.accounting.reconciliation as { reconciled?: boolean } | undefined)
                  ?.reconciled ?? "unavailable",
              )}
              {(loaded.data.capital.accounting.reconciliation as { reason?: string } | undefined)?.reason
                ? ` · ${(loaded.data.capital.accounting.reconciliation as { reason?: string }).reason}`
                : ""}
            </li>
            <li>
              Phase 9 uses configured paper capital and classified cashflows. The TAE reconciliation line
              below reads the paper account ledger and can stay unconfigured until that account is written.
            </li>
            <li>
              Daily objective {loaded.data.capital.config.daily_objective_pct} · aspiration only ·
              reached on realized{" "}
              {String(
                (loaded.data.capital.daily.objective as { objective_reached_on_realized?: boolean } | undefined)
                  ?.objective_reached_on_realized ?? false,
              )}
            </li>
          </ul>
        )}
        {loaded.data.capital.cashflows.length === 0 ? (
          <p className="text-sm text-muted-foreground">No classified cashflows have been persisted yet.</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {loaded.data.capital.cashflows.map((row) => (
              <li key={`${row.kind}-${row.observed_at}`}>
                {row.kind} · {row.amount_usd} · trading profit {row.trading_profit ? "yes" : "no"} · {row.observed_at}
              </li>
            ))}
          </ul>
        )}
        {loaded.data.capital.reservations.length === 0 ? (
          <p className="text-sm text-muted-foreground">No active Phase 9 capital reservations.</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {loaded.data.capital.reservations.map((row) => (
              <li key={row.idempotency_key}>
                reservation {row.idempotency_key} · {row.amount_usd} · {row.status}
              </li>
            ))}
          </ul>
        )}
      </section>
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
