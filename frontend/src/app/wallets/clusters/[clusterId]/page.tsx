import Link from "next/link";
import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchCluster } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function ClusterDetailPage({ params }: { params: Promise<{ clusterId: string }> }) {
  const { clusterId } = await params;
  const loaded = await loadPage(() => fetchCluster(clusterId));
  if (loaded.error) {
    return <ErrorState title="Cluster detail" detail={loaded.error} retryHref={`/wallets/clusters/${clusterId}`} />;
  }
  const cluster = loaded.data;
  if (!cluster) {
    return <EmptyState title="Cluster detail" detail="No persisted cluster matches this id." />;
  }
  const members = Array.isArray(cluster.members) ? (cluster.members as { address: string; membership_confidence?: string; chain?: string }[]) : [];
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Wallet cluster"
        title={String(cluster.name ?? clusterId)}
        detail="Cluster membership comes from GET /api/v1/wie/clusters/{id}. Identity attribution stays false."
      />
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Type" value={String(cluster.cluster_type ?? "unavailable")} />
        <Kpi label="Confidence" value={String(cluster.confidence ?? "unavailable")} />
        <Kpi label="Members" value={String(cluster.member_count ?? members.length)} />
      </section>
      <h2 className="text-sm font-medium">Cluster membership</h2>
      <ul className="space-y-2 text-sm">
        {members.map((member) => (
          <li key={member.address}>
            <Link href={`/wallets/${member.chain || cluster.chain || "solana"}/${member.address}`} className="font-mono text-xs text-primary">
              {member.address}
            </Link>{" "}
            · {member.membership_confidence ?? "unverified"}
          </li>
        ))}
      </ul>
    </div>
  );
}
