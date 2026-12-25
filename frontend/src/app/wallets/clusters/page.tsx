import nextDynamic from "next/dynamic";
import { ErrorState, PageHeader } from "@/components/ui/states";
import { fetchWieClusters, fetchWieGraph } from "@/lib/api";
import { fetchCluster, fetchTokenLinks } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";

const ClusterGraph = nextDynamic(() =>
  import("@/components/wallets/ClusterGraph").then((mod) => mod.ClusterGraph),
);

export const dynamic = "force-dynamic";

export default async function ClustersPage({
  searchParams,
}: {
  searchParams: Promise<{ cluster?: string }>;
}) {
  const { cluster: clusterId } = await searchParams;
  const loaded = await loadPage(async () => {
    const [graph, clusters, tokenLinks, focused] = await Promise.all([
      fetchWieGraph("weak"),
      fetchWieClusters("weak"),
      fetchTokenLinks(),
      clusterId ? fetchCluster(clusterId) : Promise.resolve(null),
    ]);
    const listed = clusterId
      ? clusters.clusters.find((row) => String(row.id) === clusterId) ?? null
      : null;
    return { graph, clusters, tokenLinks, focused: focused ?? listed };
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
      <ClusterGraph
        graph={loaded.data.graph}
        clusters={loaded.data.clusters.clusters}
        tokenLinks={loaded.data.tokenLinks.links}
        focusedCluster={loaded.data.focused}
      />
    </div>
  );
}
