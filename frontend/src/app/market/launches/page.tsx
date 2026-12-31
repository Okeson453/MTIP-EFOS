import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchLaunchHunt, fetchMcieLaunches, fetchPumpfunStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { LaunchesBoard } from "@/components/market/LaunchesBoard";

export const dynamic = "force-dynamic";

export default async function LaunchesPage() {
  const loaded = await loadPage(async () => {
    const [launches, hunt, pumpfun] = await Promise.all([
      fetchMcieLaunches(),
      fetchLaunchHunt(),
      fetchPumpfunStatus(),
    ]);
    return { launches, hunt, pumpfun };
  });
  if (!loaded.data) {
    return <ErrorState title="New Token Launches" detail={loaded.error || "Backend unavailable"} retryHref="/market/launches" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="New Token Launches"
        detail="Launch radar from persisted launchpad events and MCIE pre-screen verdicts. Missing migration status stays unverified."
      />
      <p className="text-xs text-muted-foreground">
        Pump.fun feed {loaded.data.pumpfun.provider_status}. Persisted Pump.fun tokens: {loaded.data.pumpfun.tokens}.
        Failed processing events: {loaded.data.pumpfun.failed_events}.
      </p>
      {loaded.data.hunt.candidates.length === 0 ? (
        <EmptyState title="LaunchHunter queue" detail={loaded.data.hunt.empty_reason || "No age-ranked launch candidates are persisted yet."} />
      ) : (
        <section className="overflow-x-auto rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">LaunchHunter queue</h2>
          <p className="mt-1 text-xs text-muted-foreground">{loaded.data.hunt.note}</p>
          <table className="terminal-table mt-3">
            <thead>
              <tr>
                <th>Rank</th>
                <th>Token</th>
                <th>Launchpad</th>
                <th>Age seconds</th>
                <th>Liquidity</th>
              </tr>
            </thead>
            <tbody>
              {loaded.data.hunt.candidates.slice(0, 20).map((row) => (
                <tr key={row.token_id}>
                  <td>{row.hunt_rank}</td>
                  <td className="font-mono text-xs">{row.symbol || row.address}</td>
                  <td>{row.launchpad || "unverified"}</td>
                  <td>{row.token_age_seconds ?? "unavailable"}</td>
                  <td>{row.liquidity_usd ?? "unavailable"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {loaded.data.launches.launches.length === 0 ? (
        <EmptyState title="New Token Launches" detail={loaded.data.launches.empty_reason || "No launch events are recorded yet."} />
      ) : (
        <LaunchesBoard launches={loaded.data.launches.launches} />
      )}
    </div>
  );
}
