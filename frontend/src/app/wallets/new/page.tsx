import { PageHeader } from "@/components/ui/states";
import { fetchHtisJobs } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { WalletOnboardingForm } from "@/components/wallets/WalletOnboardingForm";
import { WalletImportForm } from "@/components/wallets/WalletImportForm";

export const dynamic = "force-dynamic";

export default async function WalletOnboardingPage() {
  const loaded = await loadPage(() => fetchHtisJobs());
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Wallet & Graph"
        title="Wallet Onboarding"
        detail="Registers a Solana wallet through POST /api/v1/htis/wallets. The API accepts address, label, tags, and monitored. Lookback depth is controlled by HTIS, not by this form."
      />
      <WalletOnboardingForm />
      <WalletImportForm />
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Queued reconstruction jobs</h2>
        {loaded.error ? <p className="mt-2 text-sm text-destructive">{loaded.error}</p> : null}
        <ul className="mt-3 space-y-2 text-sm">
          {(loaded.data?.jobs ?? []).slice(0, 12).map((job) => (
            <li key={job.id} className="font-mono text-xs">
              {job.status} · {job.requested_at} · {typeof job.detail === "string" ? job.detail : job.detail ? JSON.stringify(job.detail) : "no detail"}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
