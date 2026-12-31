import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchAdversarial } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function AdversarialPage() {
  const loaded = await loadPage(() => fetchAdversarial());
  if (!loaded.data) {
    return (
      <ErrorState
        title="Adversarial Detection"
        detail={loaded.error || "Backend unavailable"}
        retryHref="/market/adversarial"
      />
    );
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Adversarial Detection"
        detail="Wash trading, artificial volume, sybil clusters, and liquidity manipulation from persisted evidence."
      />
      <p className="text-xs text-muted-foreground">{loaded.data.note}</p>
      {loaded.data.assessments.length === 0 ? (
        <EmptyState
          title="Adversarial Detection"
          detail={loaded.data.empty_reason || "No adversarial assessments are persisted yet."}
        />
      ) : (
        <ul className="space-y-1 text-sm">
          {loaded.data.assessments.slice(0, 40).map((row) => (
            <li key={row.token_id}>
              {row.token_id}: {row.high_risk ? "high risk" : "no high-risk flag"} ·{" "}
              {row.reasons.join(", ") || "none"}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
