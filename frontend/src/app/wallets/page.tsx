import Link from "next/link";
import { EmptyState, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchHtisRankings, fetchHtisSmartMoney, fetchHtisStatus } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { WalletBoard } from "@/components/wallets/WalletBoard";

export const dynamic = "force-dynamic";

export default async function WalletsPage() {
  const loaded = await loadPage(async () => {
    const [status, smart, rankings] = await Promise.all([fetchHtisStatus(), fetchHtisSmartMoney(), fetchHtisRankings()]);
    return { status, smart, rankings };
  });
  if (!loaded.data) {
    return <ErrorState title="Smart-Money Tracker" detail={loaded.error || "Backend unavailable"} retryHref="/wallets" />;
  }
  const rows = loaded.data.rankings.rankings;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <PageHeader
          kicker="Wallet & Graph"
          title="Smart-Money Tracker"
          detail="Rankings use reconstructed realized PnL only. Unrealized gains and incomplete history never qualify a wallet."
        />
        <Link href="/wallets/new" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground">
          Add Wallet
        </Link>
      </div>
      <section className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Tracked wallets" value={String(loaded.data.status.wallets ?? rows.length)} />
        <Kpi label="Smart-money qualified" value={String(loaded.data.smart.wallets.length)} />
        <Kpi label="Ranked" value={String(rows.length)} />
      </section>
      {rows.length === 0 ? (
        <EmptyState title="Trader rankings" detail={loaded.data.rankings.empty_reason || "No reconstructed rankings yet."} />
      ) : (
        <WalletBoard rows={rows} />
      )}
    </div>
  );
}
