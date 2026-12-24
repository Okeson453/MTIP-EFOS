import { ErrorState, PageHeader } from "@/components/ui/states";
import { fetchWieClusters, fetchWieGraph } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { ClusterGraph } from "@/components/wallets/ClusterGraph";

export const dynamic = "force-dynamic";

export default async function ClustersPage() {
  const loaded = await loadPage(async () => {
    const [graph, clusters] = await Promise.all([fetchWieGraph("weak"), fetchWieClusters("weak")]);
    return { graph, clusters };
  });
  if (!loaded.data) {
    return <ErrorState title="Wallet clusters" detail={loaded.error || "Backend unavailable"} retryHref="/wallets/clusters" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Wallet & Graph"
        title="Wallet Relationship Graph"
        detail="Edges are observed chain correlations with verified, probable, and weak strength. Identity attribution stays false."
      />
      <ClusterGraph graph={loaded.data.graph} clusters={loaded.data.clusters.clusters} />
    </div>
  );
}
