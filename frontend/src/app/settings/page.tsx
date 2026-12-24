import { Banner, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchDeploymentReadiness, fetchDeploymentStatus, fetchMseStrategies, fetchPublicConfig, fetchScreening } from "@/lib/api";
import { fetchTelegram } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { SettingsAdmin } from "@/components/settings/SettingsAdmin";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const loaded = await loadPage(async () => {
    const [config, deployment, readiness, screening, telegram, strategies] = await Promise.all([
      fetchPublicConfig(),
      fetchDeploymentStatus(),
      fetchDeploymentReadiness(),
      fetchScreening(),
      fetchTelegram(),
      fetchMseStrategies(),
    ]);
    return { config, deployment, readiness, screening, telegram, strategies };
  });
  if (!loaded.data) {
    return <ErrorState title="System Configuration" detail={loaded.error || "Backend unavailable"} retryHref="/settings" />;
  }
  const { config, deployment, readiness, screening, telegram, strategies } = loaded.data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Infrastructure & Governance"
        title="System Configuration"
        detail="Secrets stay masked. Private keys remain in the isolated signer. Grok API key is never returned."
      />
      <Banner tone="warn">
        Trading mode {config.trading_mode} · live enabled {String(config.live_trading_enabled)} · MFA {config.mfa_enrolled ? "enrolled" : "not enrolled"}
      </Banner>
      <section className="grid gap-3 lg:grid-cols-2">
        <article className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Production deployment status</h2>
          <p className="mt-2 text-sm">Environment {deployment.environment}</p>
          <p className="text-sm">Paper default {String(deployment.paper_default)}</p>
          <p className="text-sm">Live activation confirmed {String(deployment.live_activation_confirmed)}</p>
          <p className="text-sm">Readiness {readiness.ready ? "ready" : "blocked"}</p>
        </article>
        <article className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Security, MFA, and treasury</h2>
          <p className="mt-2 text-sm">Withdrawals allowed {String(config.treasury.withdrawals_allowed)}</p>
          <p className="text-sm">Treasury signing {String(config.treasury.treasury_signing_allowed)}</p>
          <p className="text-sm">Agents can withdraw {String(config.treasury.agents_can_withdraw)}</p>
          <p className="text-sm">Grok {config.grok.configured ? "configured" : "unconfigured"} · key masked</p>
          <p className="text-sm">Telegram {telegram.configured ? telegram.status : "unconfigured"}</p>
          <p className="text-sm">Vault records {config.vault_records}</p>
        </article>
      </section>
      <SettingsAdmin
        screening={screening.thresholds}
        deployment={{
          live_capital_usd: deployment.live_capital_usd,
          paper_capital_usd: deployment.paper_capital_usd,
          emergency_policy: deployment.emergency_policy,
          supported_chains: deployment.supported_chains,
        }}
        strategies={strategies.strategies.map((strategy) => ({ id: strategy.id, name: strategy.name, is_enabled: strategy.is_enabled }))}
      />
    </div>
  );
}
