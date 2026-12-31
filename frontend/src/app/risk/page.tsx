import nextDynamic from "next/dynamic";
import { Banner, ErrorState, Kpi, PageHeader } from "@/components/ui/states";
import { fetchDeploymentReadiness, fetchRmeAssessments, fetchRmeSigner, fetchRmeStatus, fetchRmeStops, fetchRmeTrailing } from "@/lib/api";
import { fetchRmeConfig, fetchRmeExposure } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { RiskConsole } from "@/components/risk/RiskConsole";

const SignalChart = nextDynamic(() =>
  import("@/components/ui/SignalChart").then((mod) => mod.SignalChart),
);

export const dynamic = "force-dynamic";

export default async function RiskPage() {
  const loaded = await loadPage(async () => {
    const [status, signer, assessments, stops, trailing, config, readiness, exposure] = await Promise.all([
      fetchRmeStatus(),
      fetchRmeSigner(),
      fetchRmeAssessments(),
      fetchRmeStops(),
      fetchRmeTrailing(),
      fetchRmeConfig(),
      fetchDeploymentReadiness(),
      fetchRmeExposure(),
    ]);
    return { status, signer, assessments, stops, trailing, config, readiness, exposure };
  });
  if (!loaded.data) {
    return <ErrorState title="Risk Console RME" detail={loaded.error || "Backend unavailable"} retryHref="/risk" />;
  }
  const { status, signer, assessments, stops, trailing, config, readiness, exposure } = loaded.data;
  const chainExposure = (exposure.chain_exposure_usd ?? {}) as Record<string, string>;
  const exposurePoints = [
    { label: "capital", value: exposure.capital_available ? Number(exposure.capital_usd) : null, state: String(exposure.capital_source ?? "unavailable") },
    { label: "exposure", value: exposure.exposure_available ? Number(exposure.exposure_usd) : null, state: "unavailable" },
    ...Object.entries(chainExposure).map(([label, value]) => ({ label, value: Number(value) })),
  ];
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Infrastructure & Governance"
        title="Risk Console RME"
        detail="Operational modes are paper, live, and emergency suspension. Shadow is an accounting book, not a trading mode. Exposure is never fabricated."
      />
      <Banner tone={status.mode === "emergency_suspension" ? "danger" : status.mode === "live" ? "up" : "warn"}>
        Mode {status.mode} · new entries {status.new_entries_allowed ? "allowed" : "blocked"} · live readiness {readiness.ready ? "ready" : "blocked"}
      </Banner>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Exposure" value={status.exposure.exposure_available ? status.exposure.exposure_usd || "unavailable" : "unavailable"} />
        <Kpi label="Capital" value={status.exposure.capital_available ? status.exposure.capital_usd || "unavailable" : "unavailable"} />
        <Kpi label="Signer" value={signer.ready ? "ready" : signer.status} hint={signer.keys_exposed ? "keys exposed" : "keys isolated"} />
        <Kpi label="Open positions" value={String(status.exposure.open_positions)} />
      </section>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Daily loss" value={exposure.daily_loss_pct ? String(exposure.daily_loss_pct) : "unavailable"} hint={String(exposure.daily_loss_source ?? "")} />
        <Kpi
          label="Drawdown"
          value={
            exposure.drawdown_pct == null || exposure.drawdown_pct === ""
              ? "unavailable"
              : Number(exposure.drawdown_pct).toFixed(4)
          }
          hint={String(exposure.drawdown_source ?? "")}
        />
        <Kpi label="Prices missing" value={String(exposure.prices_missing ?? "unavailable")} />
        <Kpi label="Chain books" value={String(Object.keys(chainExposure).length)} hint="empty chain map stays empty" />
      </section>
      <SignalChart title="RME exposure allocation" points={exposurePoints} color="var(--chart-5)" />
      <RiskConsole mode={status.mode} limits={config.limits} />
      <section className="overflow-x-auto rounded border border-border bg-card">
        <h2 className="px-4 pt-4 text-sm font-medium">Recent risk assessments</h2>
        <table className="terminal-table">
          <thead>
            <tr>
              <th>Symbol</th>
              <th>Decision</th>
              <th>Phase</th>
              <th>Sized USD</th>
            </tr>
          </thead>
          <tbody>
            {assessments.assessments.slice(0, 20).map((row) => (
              <tr key={row.id}>
                <td>{row.symbol || row.address || "—"}</td>
                <td>{row.decision}</td>
                <td>{row.phase}</td>
                <td className="num">{row.sized_usd ?? "unavailable"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <p className="text-sm text-muted-foreground">
        Stop events {stops.events.length} · trailing events {trailing.events.length}. Close-position is not a separate API; exits follow RME stop and trailing management.
      </p>
    </div>
  );
}
