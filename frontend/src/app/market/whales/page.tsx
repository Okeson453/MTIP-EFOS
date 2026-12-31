import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchWhaleEvents } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { shortAddress } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function WhalesPage() {
  const loaded = await loadPage(() => fetchWhaleEvents());
  if (!loaded.data) {
    return <ErrorState title="Whale Tracker" detail={loaded.error || "Backend unavailable"} retryHref="/market/whales" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Whale Tracker"
        detail="Large-holder accumulation and distribution from persisted holder snapshots. Missing history stays empty. No identity is claimed."
      />
      {loaded.data.events.length === 0 ? (
        <EmptyState title="Whale Tracker" detail={loaded.data.empty_reason || "No whale events have been observed yet."} />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Event</th>
                <th>Wallet</th>
                <th>Share before</th>
                <th>Share after</th>
                <th>Conviction</th>
                <th>Observed</th>
              </tr>
            </thead>
            <tbody>
              {loaded.data.events.map((event) => (
                <tr key={event.id}>
                  <td>{event.event_type}</td>
                  <td className="font-mono text-xs">{event.wallet_address ? shortAddress(event.wallet_address) : "token-level"}</td>
                  <td>{event.share_before ?? "unavailable"}</td>
                  <td>{event.share_after ?? "unavailable"}</td>
                  <td>{event.conviction_score ?? "unavailable"}</td>
                  <td className="font-mono text-xs">{event.observed_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
