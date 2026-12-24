import Link from "next/link";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchPairs, shortAddress } from "@/lib/api";
import { fetchPools } from "@/lib/more-api";
import { flag, loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function PairsPage() {
  const loaded = await loadPage(async () => {
    const [pairs, pools] = await Promise.all([fetchPairs(), fetchPools()]);
    return { pairs, pools };
  });
  if (!loaded.data) {
    return <ErrorState title="Pairs & Liquidity" detail={loaded.error || "Backend unavailable"} retryHref="/market/pairs" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Pairs & Liquidity"
        detail="Ingested pairs and pools only. LP lock and burn stay unverified when the pool record does not confirm them."
      />
      {loaded.data.pairs.pairs.length === 0 ? (
        <EmptyState title="Pairs" detail={loaded.data.pairs.empty_reason || "No pairs ingested."} />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Pair</th>
                <th>Venue</th>
                <th>Base</th>
                <th>Quote</th>
                <th>Chain</th>
              </tr>
            </thead>
            <tbody>
              {loaded.data.pairs.pairs.map((pair) => (
                <tr key={pair.id}>
                  <td>
                    <Link href={`/market/pairs/${pair.pair_address}`} className="font-mono text-xs text-primary">
                      {pair.pair_address}
                    </Link>
                  </td>
                  <td>{pair.venue}</td>
                  <td>{pair.base_symbol || shortAddress(pair.base_address)}</td>
                  <td>{pair.quote_symbol || shortAddress(pair.quote_address)}</td>
                  <td>{pair.chain}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <section className="overflow-x-auto rounded border border-border bg-card">
        <h2 className="px-4 pt-4 text-sm font-medium">Liquidity pools</h2>
        {loaded.data.pools.pools.length === 0 ? (
          <p className="px-4 py-3 text-sm text-muted-foreground">{loaded.data.pools.empty_reason || "No pools ingested."}</p>
        ) : (
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Pool</th>
                <th>DEX</th>
                <th>LP locked</th>
                <th>LP burned</th>
              </tr>
            </thead>
            <tbody>
              {loaded.data.pools.pools.map((pool) => (
                <tr key={pool.id}>
                  <td className="font-mono text-xs">{pool.pool_address}</td>
                  <td>{pool.dex}</td>
                  <td>{flag(pool.lp_locked)}</td>
                  <td>{flag(pool.lp_burned)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
