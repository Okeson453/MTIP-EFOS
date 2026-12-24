import Link from "next/link";
import { Banner, EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchHtisWallet, fetchWieWallet, formatUsd } from "@/lib/api";
import { fetchWalletFunding, fetchWalletReputation } from "@/lib/more-api";
import { clientHistory } from "@/lib/wallet-history";
import { loadPage } from "@/lib/page-load";
import { WalletActions } from "@/components/wallets/WalletActions";

export const dynamic = "force-dynamic";

export default async function WalletDetailPage({
  params,
}: {
  params: Promise<{ chain: string; address: string }>;
}) {
  const { address } = await params;
  const loaded = await loadPage(async () => {
    const [profile, intelligence, funding, reputation] = await Promise.all([
      fetchHtisWallet(address),
      fetchWieWallet(address),
      fetchWalletFunding(address),
      fetchWalletReputation(address),
    ]);
    return { profile, intelligence, funding, reputation };
  });
  if (loaded.error) {
    return <ErrorState title="Wallet intelligence" detail={loaded.error} retryHref={`/wallets/solana/${address}`} />;
  }
  const profile = loaded.data?.profile;
  const intelligence = loaded.data?.intelligence;
  if (!profile && !intelligence) {
    return <EmptyState title="Wallet detail" detail="No reconstructed wallet matches this address." />;
  }
  const history = clientHistory(profile?.performance);
  const funding = loaded.data?.funding;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Wallet intelligence"
        title={profile?.label || address}
        detail="Forensic profile from HTIS reconstruction and WIE relationships. Identity is not attributed."
      />
      <Banner tone={profile?.data_complete ? "up" : "warn"}>
        Completeness {profile?.data_complete ? "complete" : "incomplete"} · reconstruction {profile?.reconstruction_status ?? "unavailable"}
      </Banner>
      <p className="font-mono text-xs text-muted-foreground">{address}</p>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Realized PnL" value={formatUsd(profile?.performance?.realized_pnl_usd)} />
        <Kpi label="Win rate" value={profile?.performance?.win_rate ?? "unavailable"} />
        <Kpi label="Trades" value={String(profile?.performance?.trade_count ?? "unavailable")} />
        <Kpi label="Reputation" value={loaded.data?.reputation?.reputation_score ?? "unavailable"} />
      </section>
      <WalletActions address={address} tags={profile?.tags ?? []} monitored={Boolean(profile?.is_monitored)} />
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Reconstruction snapshot</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          A full equity curve is not stored as a separate series. The chart plots only persisted realized and unrealized figures from the latest reconstruction window.
        </p>
        <svg viewBox="0 0 320 80" className="mt-3 h-20 w-full" role="img" aria-label="Reconstruction snapshot">
          <polyline fill="none" stroke="var(--chart-1)" strokeWidth="2" points={history} />
        </svg>
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Reconstructed trade history</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          HTIS stores reconstruction aggregates, not a per-fill trade tape. Trade count {profile?.performance?.trade_count ?? "unavailable"} · window{" "}
          {profile?.performance?.window ?? "unavailable"} · profit factor {profile?.performance?.profit_factor ?? "unavailable"}.
        </p>
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Funding provenance</h2>
        {!funding || ((funding.inbound?.length ?? 0) === 0 && (funding.outbound?.length ?? 0) === 0) ? (
          <p className="mt-2 text-sm text-muted-foreground">{funding?.empty_reason || "No funding provenance has been observed for this wallet."}</p>
        ) : (
          <ul className="mt-3 space-y-2 font-mono text-xs">
            {(funding.inbound ?? []).map((row) => (
              <li key={`in-${row.source}`}>
                in {row.source} · {row.relationship_type} · {row.strength}
              </li>
            ))}
            {(funding.outbound ?? []).map((row) => (
              <li key={`out-${row.target}`}>
                out {row.target} · {row.relationship_type} · {row.strength}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Cluster membership</h2>
        {intelligence && intelligence.clusters.length > 0 ? (
          <ul className="mt-3 space-y-2 text-sm">
            {intelligence.clusters.map((cluster) => (
              <li key={cluster.id}>
                <Link href={`/wallets/clusters?cluster=${cluster.id}`} className="text-primary">
                  {cluster.name}
                </Link>{" "}
                · {cluster.cluster_type} · {cluster.confidence}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-muted-foreground">No persisted cluster membership is recorded for this wallet.</p>
        )}
      </section>
    </div>
  );
}
