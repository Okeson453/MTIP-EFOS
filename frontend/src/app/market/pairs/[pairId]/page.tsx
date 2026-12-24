import Link from "next/link";
import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchPairDetail, formatUsd, tokenLabel } from "@/lib/api";
import { flag, loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function PairDetailPage({ params }: { params: Promise<{ pairId: string }> }) {
  const { pairId } = await params;
  const loaded = await loadPage(() => fetchPairDetail(pairId));
  if (loaded.error) {
    return <ErrorState title="Pair detail" detail={loaded.error} retryHref={`/market/pairs/${pairId}`} />;
  }
  const pair = loaded.data;
  if (!pair) {
    return <EmptyState title="Pair detail" detail="No ingested trading pair matches this address." />;
  }
  return (
    <div className="space-y-5">
      <PageHeader kicker={`${pair.chain} · ${pair.venue}`} title="Pair and liquidity detail" detail={pair.note} />
      <p className="font-mono text-xs text-muted-foreground">{pair.pair_address}</p>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Base price" value={formatUsd(pair.base.price_usd)} />
        <Kpi label="Base volume 60m" value={formatUsd(pair.base.volume_60m_usd)} />
        <Kpi label="Base verdict" value={pair.base.verdict} />
      </section>
      <section className="rounded border border-border bg-card p-4 text-sm">
        <p>
          Base{" "}
          <Link href={`/market/tokens/${pair.chain}/${pair.base.address}`} className="text-primary">
            {tokenLabel(pair.base.symbol, pair.base.name, pair.base.address)}
          </Link>
        </p>
        <p className="mt-1">Quote {tokenLabel(pair.quote.symbol, pair.quote.name, pair.quote.address)}</p>
      </section>
      {pair.pool ? (
        <section className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Liquidity pool</h2>
          <p className="mt-2 font-mono text-xs">{pair.pool.pool_address}</p>
          <p className="mt-2 text-sm">
            {pair.pool.dex} · locked {flag(pair.pool.lp_locked)} · burned {flag(pair.pool.lp_burned)}
          </p>
          <p className="mt-2 text-sm text-muted-foreground">
            Depth and slippage stay unavailable unless a persisted quote or pool reserve is present. This pair payload does not include reserve history.
          </p>
        </section>
      ) : (
        <EmptyState title="Liquidity pool" detail="No ingested pool is linked to this pair. LP lock stays unverified." />
      )}
    </div>
  );
}
