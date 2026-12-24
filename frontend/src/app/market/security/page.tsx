import Link from "next/link";
import { Banner, EmptyState, ErrorState, PageHeader, StatusBadge } from "@/components/ui/states";
import { fetchMcieSecurity, fetchMcieStatus, fetchScreening, tokenLabel } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

const CHECKS = ["mint_authority", "freeze_authority", "holder_concentration", "lp_lock_or_burn", "sellability"];

export default async function SecurityPage() {
  const loaded = await loadPage(async () => {
    const [security, status, screening] = await Promise.all([fetchMcieSecurity(), fetchMcieStatus(), fetchScreening()]);
    return { security, status, screening };
  });
  if (!loaded.data) {
    return <ErrorState title="Token Security Intelligence" detail={loaded.error || "Backend unavailable"} retryHref="/market/security" />;
  }
  const { security, status, screening } = loaded.data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Token Security Intelligence"
        detail="Fail-closed MCIE verdicts. A required failed check rejects. Any unverified required check quarantines. PASS is never inferred."
      />
      <Banner tone="info">
        MCIE heartbeat {status.heartbeat_ok ? "fresh" : "stale"} · reports {status.reports}. Re-scan is performed by the MCIE worker; this screen does not invent a scan endpoint.
      </Banner>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Screening thresholds</h2>
        <dl className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(screening.thresholds).map(([key, value]) => (
            <div key={key}>
              <dt className="font-mono text-xs text-muted-foreground">{key}</dt>
              <dd className="font-mono text-sm">{String(value)}</dd>
            </div>
          ))}
        </dl>
      </section>
      {security.tokens.length === 0 ? (
        <EmptyState title="Token Security Intelligence" detail={security.empty_reason || "No security assessments yet."} />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Token</th>
                <th>Verdict</th>
                {CHECKS.map((check) => (
                  <th key={check}>{check}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {security.tokens.map((token) => (
                <tr key={token.id}>
                  <td>
                    <Link href={`/market/tokens/${token.chain}/${token.address}`} className="text-primary">
                      {tokenLabel(token.symbol, token.name, token.address)}
                    </Link>
                  </td>
                  <td>
                    <StatusBadge label={token.verdict} />
                  </td>
                  {CHECKS.map((check) => (
                    <td key={check}>{token.security_assessment?.checks?.[check]?.status ?? "unverified"}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
