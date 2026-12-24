import Link from "next/link";
import { EmptyState } from "@/components/EmptyState";
import {
  fetchHtisWallet,
  fetchWieWallet,
  formatUsd,
  shortAddress,
} from "@/lib/api";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ address: string }>;
};

export default async function WalletDetailPage({ params }: Props) {
  const { address } = await params;
  try {
    const [profile, intelligence] = await Promise.all([
      fetchHtisWallet(address),
      fetchWieWallet(address),
    ]);
    if (!profile && !intelligence) {
      return (
        <EmptyState
          title="Wallet detail"
          detail="No reconstructed wallet matches this address. Incomplete history is never filled in."
        />
      );
    }
    const perf = profile?.performance;
    const profitable =
      perf?.profitable === true &&
      perf.includes_unrealized_only !== true &&
      profile?.data_complete
        ? "yes"
        : "no";
    return (
      <div className="space-y-6">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">Wallet</p>
          <h2 className="mt-1 text-2xl font-semibold">{shortAddress(address)}</h2>
          <p className="mt-2 font-mono text-xs text-terminal-muted">{address}</p>
        </div>
        <section className="grid gap-3 md:grid-cols-4">
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Reconstruction</p>
            <p className="mt-2 whitespace-nowrap text-lg">{profile?.reconstruction_status ?? "unavailable"}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Realized PnL</p>
            <p className="mt-2 whitespace-nowrap text-lg">{formatUsd(perf?.realized_pnl_usd)}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Complete history</p>
            <p className="mt-2 whitespace-nowrap text-lg">{profile?.data_complete ? "yes" : "incomplete"}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Profitable</p>
            <p className="mt-2 whitespace-nowrap text-lg">{profitable}</p>
          </div>
        </section>
        <p className="text-sm text-terminal-muted">
          Rankings and smart-money qualification use realized, fee-aware reconstruction only.
          Unrealized gains never qualify a wallet.
        </p>
        <p className="text-sm">
          <Link href="/wallets" className="text-terminal-accent">
            Wallet Intelligence
          </Link>
          {" · "}
          <Link href="/graph" className="text-terminal-accent">
            Relationship Graph
          </Link>
          {" · "}
          <Link href="/traders" className="text-terminal-accent">
            Trader Rankings
          </Link>
          {" · "}
          <Link href="/smart-money" className="text-terminal-accent">
            Smart-Money Tracker
          </Link>
        </p>
        {intelligence && intelligence.clusters.length > 0 ? (
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Cluster</th>
                  <th>Type</th>
                  <th>Confidence</th>
                </tr>
              </thead>
              <tbody>
                {intelligence.clusters.map((cluster) => (
                  <tr key={cluster.id} className="border-t border-terminal-line">
                    <td className="px-4 py-2">{cluster.name}</td>
                    <td>{cluster.cluster_type}</td>
                    <td>{cluster.confidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            title="Wallet clusters"
            detail="No persisted cluster membership is recorded for this wallet."
          />
        )}
        {intelligence && intelligence.token_links.length > 0 ? (
          <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
            <table className="terminal-table w-full text-left text-sm">
              <thead className="font-mono text-xs uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-3">Token</th>
                  <th>Role</th>
                  <th>Strength</th>
                </tr>
              </thead>
              <tbody>
                {intelligence.token_links.map((link) => (
                  <tr key={`${link.mint}-${link.role}`} className="border-t border-terminal-line">
                    <td className="px-4 py-2">
                      <Link href={`/tokens/${link.mint}`} className="text-terminal-accent">
                        {link.symbol || shortAddress(link.mint)}
                      </Link>
                    </td>
                    <td>{link.role}</td>
                    <td>{link.strength}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    );
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Unable to load wallet detail";
    return <EmptyState title="Backend unavailable" detail={detail} />;
  }
}
