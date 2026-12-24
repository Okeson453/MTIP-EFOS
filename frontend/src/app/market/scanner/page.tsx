import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchMcieScanner } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { ScannerBoard } from "@/components/market/ScannerBoard";

export const dynamic = "force-dynamic";

export default async function ScannerPage() {
  const loaded = await loadPage(() => fetchMcieScanner());
  if (!loaded.data) {
    return <ErrorState title="Live Token Scanner" detail={loaded.error || "Backend unavailable"} retryHref="/market/scanner" />;
  }
  const tokens = loaded.data.tokens;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Live Token Scanner"
        detail="MCIE scanner rows come from persisted assessments. Unverified checks stay unverified. Watchlist writes use the HTIS watchlist API."
      />
      {tokens.length === 0 ? (
        <EmptyState title="Live Token Scanner" detail={loaded.data.empty_reason || "No MCIE assessments yet."} />
      ) : (
        <ScannerBoard tokens={tokens} />
      )}
    </div>
  );
}
