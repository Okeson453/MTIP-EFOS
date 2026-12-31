import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchNarratives, fetchSocialAuthenticity } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function NarrativesPage() {
  const loaded = await loadPage(async () => {
    const [narratives, social] = await Promise.all([fetchNarratives(), fetchSocialAuthenticity()]);
    return { narratives, social };
  });
  if (!loaded.data) {
    return <ErrorState title="Narrative Hunter" detail={loaded.error || "Backend unavailable"} retryHref="/market/narratives" />;
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Narrative Hunter"
        detail="Narrative acceleration and saturation from persisted token names, launches, and volume. Social acceleration uses first-seen attributable listings. Missing social engagement stays unavailable."
      />
      {loaded.data.narratives.narratives.length === 0 ? (
        <EmptyState title="Narratives" detail={loaded.data.narratives.empty_reason || "No narrative assessments are persisted yet."} />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Narrative</th>
                <th>Tokens</th>
                <th>Acceleration</th>
                <th>Social acceleration</th>
                <th>Saturation</th>
                <th>Volume</th>
              </tr>
            </thead>
            <tbody>
              {loaded.data.narratives.narratives.map((row) => (
                <tr key={row.narrative}>
                  <td>{row.narrative}</td>
                  <td>{row.token_count}</td>
                  <td>{row.acceleration_ratio ?? "unavailable"}</td>
                  <td>{row.social_acceleration_ratio ?? "unavailable"}</td>
                  <td>{row.saturation_ratio ?? "unavailable"}</td>
                  <td>{row.volume_usd ?? "unavailable"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Social authenticity</h2>
        <p className="mt-1 text-xs text-muted-foreground">{loaded.data.social.note}</p>
        {loaded.data.social.assessments.length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">{loaded.data.social.empty_reason}</p>
        ) : (
          <ul className="mt-3 space-y-1 text-sm">
            {loaded.data.social.assessments.slice(0, 20).map((row) => (
              <li key={row.token_id}>
                {row.token_id}: {row.verdict} · influencer {row.influencer_reliability}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
