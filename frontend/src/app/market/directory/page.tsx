import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchTokens } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { DirectoryBoard } from "@/components/market/DirectoryBoard";

export const dynamic = "force-dynamic";

export default async function TokenDirectoryPage() {
  const loaded = await loadPage(() => fetchTokens());
  if (!loaded.data) {
    return <ErrorState title="Token Directory" detail={loaded.error || "Backend unavailable"} retryHref="/market/directory" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Token Directory"
        detail="Directory rows come from GET /api/v1/tokens. Missing prices stay unavailable."
      />
      {loaded.data.tokens.length === 0 ? (
        <EmptyState title="Token Directory" detail={loaded.data.empty_reason || "No tokens have been ingested yet."} />
      ) : (
        <DirectoryBoard tokens={loaded.data.tokens} />
      )}
    </div>
  );
}
