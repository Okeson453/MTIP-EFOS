import Link from "next/link";
import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchCopyTradeStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { CopyConfigForm } from "@/components/copytrade/CopyConfigForm";

export const dynamic = "force-dynamic";

export default async function CopyTradePage() {
  const loaded = await loadPage(() => fetchCopyTradeStatus());
  if (!loaded.data) {
    return (
      <ErrorState
        title="Copy Trading"
        detail={loaded.error || "Backend unavailable"}
        retryHref="/copytrade"
      />
    );
  }
  const data = loaded.data;
  const established = data.wallets.filter((row) => row.maturity === "established");
  const emerging = data.wallets.filter((row) => row.maturity === "emerging");
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Wallet & Graph"
        title="Copy Trading"
        detail="Qualified source-wallet activity can create paper proposals only. Live copy execution stays blocked."
      />
      <p className="text-xs text-muted-foreground">{data.note}</p>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Mode" value={data.config.mode} />
        <Kpi label="Enabled" value={data.config.enabled ? "yes" : "no"} />
        <Kpi label="Established" value={String(established.length)} />
        <Kpi label="Emerging" value={String(emerging.length)} />
      </section>
      <CopyConfigForm mode={data.config.mode} enabled={data.config.enabled} />
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Wallet discovery and reliability</h2>
        {data.wallets.length === 0 ? (
          <EmptyState title="Tracked wallets" detail="No evaluated copy-trading wallets are persisted yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.wallets.slice(0, 40).map((row) => (
              <li key={`${row.address}-${row.maturity}`}>
                {row.address ? (
                  <Link href={`/wallets/solana/${row.address}`} className="underline">
                    {row.address}
                  </Link>
                ) : (
                  "unverified wallet"
                )}{" "}
                · {row.maturity} · {row.qualification_status} · score{" "}
                {row.reliability_score ?? "unavailable"} · confidence {row.confidence ?? "unavailable"}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Active copy positions</h2>
        {data.positions.length === 0 ? (
          <EmptyState title="Copy positions" detail="No follower copy positions are persisted yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.positions.map((row) => (
              <li key={row.id}>
                {row.token_id} · {row.status} · {row.result_label} · entry{" "}
                {row.entry_price_usd ?? "unavailable"} · {row.hold_reason ?? "monitoring"}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Copy execution history</h2>
        {data.orders.length === 0 ? (
          <EmptyState title="Copy orders" detail="No copy orders have been recorded yet." />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.orders.map((row) => (
              <li key={row.id}>
                {row.status} · {row.result_label} · size {row.size_usd ?? "unavailable"} ·{" "}
                {row.reasons.join(", ") || "no rejection"}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Source versus follower performance</h2>
        {data.attributions.length === 0 ? (
          <EmptyState
            title="Attribution"
            detail="No source-versus-follower attribution rows are persisted yet."
          />
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {data.attributions.map((row) => (
              <li key={row.copy_order_id}>
                follower entry {row.follower_entry_price_usd ?? "unavailable"} · follower net PnL{" "}
                {row.follower_net_pnl_usd ?? "unavailable"}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
