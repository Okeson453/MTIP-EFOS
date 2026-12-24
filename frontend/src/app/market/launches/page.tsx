import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchMcieLaunches } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { LaunchesBoard } from "@/components/market/LaunchesBoard";

export const dynamic = "force-dynamic";

export default async function LaunchesPage() {
  const loaded = await loadPage(() => fetchMcieLaunches());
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
      {loaded.data.launches.length === 0 ? (
        <EmptyState title="New Token Launches" detail={loaded.data.empty_reason || "No launch events are recorded yet."} />
      ) : (
        <LaunchesBoard launches={loaded.data.launches} />
      )}
    </div>
  );
}
