import Link from "next/link";
import { EmptyState } from "@/components/EmptyState";
import { fetchPairDetail, formatUsd, shortAddress, tokenLabel } from "@/lib/api";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ address: string }>;
};

export default async function PairDetailPage({ params }: Props) {
  const { address } = await params;
  try {
    const pair = await fetchPairDetail(address);
    if (!pair) {
      return (
        <EmptyState
          title="Pair detail"
          detail="No ingested trading pair matches this address. Missing pairs are never invented."
        />
      );
    }
    return (
      <div className="space-y-6">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">Pair</p>
          <h2 className="mt-1 text-2xl font-semibold">{pair.pair_address}</h2>
          <p className="mt-2 text-sm text-terminal-muted">
            {pair.chain} · {pair.venue}
          </p>
          <p className="mt-1 text-sm text-terminal-muted">{pair.note}</p>
        </div>
        <section className="grid gap-3 md:grid-cols-3">
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Base price USD</p>
            <p className="mt-2 whitespace-nowrap text-lg">{formatUsd(pair.base.price_usd)}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Base volume 60m</p>
            <p className="mt-2 whitespace-nowrap text-lg">{formatUsd(pair.base.volume_60m_usd)}</p>
          </div>
          <div className="rounded border border-terminal-line bg-terminal-panel p-4">
            <p className="font-mono text-xs text-terminal-muted">Base verdict</p>
            <p className="mt-2 whitespace-nowrap text-lg uppercase">{pair.base.verdict}</p>
          </div>
        </section>
        <section className="rounded border border-terminal-line bg-terminal-panel p-4">
          <h3 className="text-sm font-semibold">Tokens</h3>
          <p className="mt-2 text-sm">
            Base{" "}
            <Link href={`/tokens/${pair.base.address}`} className="text-terminal-accent">
              {tokenLabel(pair.base.symbol, pair.base.name, pair.base.address)}
            </Link>
            {" · "}
            Quote {tokenLabel(pair.quote.symbol, pair.quote.name, pair.quote.address)}
          </p>
          <p className="mt-2 text-sm">
            <Link href="/scanner" className="text-terminal-accent">
              Live Token Scanner
            </Link>
            {" · "}
            <Link href={`/tokens/${pair.base.address}`} className="text-terminal-accent">
              Token security
            </Link>
          </p>
        </section>
        {pair.pool ? (
          <section className="rounded border border-terminal-line bg-terminal-panel p-4">
            <h3 className="text-sm font-semibold">Liquidity pool</h3>
            <p className="mt-2 font-mono text-xs">{pair.pool.pool_address}</p>
            <p className="mt-1 text-sm text-terminal-muted">
              {pair.pool.dex} · locked{" "}
              {pair.pool.lp_locked === null ? "unverified" : pair.pool.lp_locked ? "yes" : "no"} · burned{" "}
              {pair.pool.lp_burned === null ? "unverified" : pair.pool.lp_burned ? "yes" : "no"}
            </p>
          </section>
        ) : (
          <EmptyState
            title="Liquidity pool"
            detail="No ingested pool is linked to this pair. LP lock stays unverified."
          />
        )}
        <p className="font-mono text-xs text-terminal-muted">
          first seen {pair.first_seen_at ?? "unavailable"} · {shortAddress(pair.pair_address)}
        </p>
      </div>
    );
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Unable to load pair detail";
    return <EmptyState title="Backend unavailable" detail={detail} />;
  }
}
