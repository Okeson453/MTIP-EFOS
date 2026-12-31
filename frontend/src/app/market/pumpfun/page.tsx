import Link from "next/link";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchPumpfunLaunches, fetchPumpfunStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { shortAddress, tokenLabel } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function PumpfunPage() {
  const loaded = await loadPage(async () => {
    const [status, launches] = await Promise.all([fetchPumpfunStatus(), fetchPumpfunLaunches()]);
    return { status, launches };
  });
  if (!loaded.data) {
    return <ErrorState title="Pump.fun Intelligence" detail={loaded.error || "Backend unavailable"} retryHref="/market/pumpfun" />;
  }
  const { status, launches } = loaded.data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Pump.fun Intelligence"
        detail="Persisted launches, bonding-curve state, creator evidence, and PumpSwap migration. Missing provider data stays unavailable."
      />
      <Banner tone={status.heartbeat_ok ? "up" : "warn"}>
        Provider {status.provider_status}. Direct execution is blocked; risk authorization remains required.
      </Banner>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Persisted tokens" value={String(status.tokens)} />
        <Kpi label="Decoded trades" value={String(status.trades)} />
        <Kpi label="Failed events" value={String(status.failed_events)} />
        <Kpi label="Feed" value={status.provider_status} hint={status.heartbeat_ok ? "heartbeat fresh" : "worker disconnected or stale"} />
      </section>
      {launches.launches.length === 0 ? (
        <EmptyState title="Pump.fun launches" detail={launches.empty_reason || status.empty_reason || "No Pump.fun launches are persisted yet."} />
      ) : (
        <section className="overflow-x-auto rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Latest persisted launches</h2>
          <table className="terminal-table mt-3">
            <thead>
              <tr>
                <th>Token</th>
                <th>Creator</th>
                <th>Lifecycle</th>
                <th>Curve</th>
                <th>PumpSwap</th>
                <th>Observed</th>
              </tr>
            </thead>
            <tbody>
              {launches.launches.map((row) => (
                <tr key={row.mint}>
                  <td>
                    <Link className="underline" href={`/market/tokens/solana/${row.mint}`}>
                      {tokenLabel(row.symbol, row.name, row.mint)}
                    </Link>
                  </td>
                  <td className="font-mono text-xs">{row.creator_wallet ? shortAddress(row.creator_wallet) : "unavailable"}</td>
                  <td><StatusBadge label={row.lifecycle} /></td>
                  <td className="font-mono text-xs">{row.bonding_curve ? shortAddress(row.bonding_curve) : "unavailable"}</td>
                  <td className="font-mono text-xs">{row.pumpswap_pool ? shortAddress(row.pumpswap_pool) : "unobserved"}</td>
                  <td className="text-xs">{row.last_observed_at || "unavailable"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
