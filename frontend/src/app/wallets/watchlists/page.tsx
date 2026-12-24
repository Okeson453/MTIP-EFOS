import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchWatchlists } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { WatchlistBoard } from "@/components/wallets/WatchlistBoard";

export const dynamic = "force-dynamic";

export default async function WatchlistsPage() {
  const loaded = await loadPage(() => fetchWatchlists());
  if (!loaded.data) {
    return <ErrorState title="Watchlists" detail={loaded.error || "Backend unavailable"} retryHref="/wallets/watchlists" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Wallet & Graph"
        title="Watchlists"
        detail="Watchlists come from GET /api/v1/htis/watchlists. Member removal is not a backend action."
      />
      {loaded.data.watchlists.length === 0 ? (
        <EmptyState title="Watchlists" detail="No watchlists have been created yet." />
      ) : null}
      <WatchlistBoard watchlists={loaded.data.watchlists} />
    </div>
  );
}
