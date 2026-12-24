"use client";

import { FormEvent, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { ForbiddenState } from "@/components/ui/states";
import { useToast } from "@/components/ui/Toast";

const TABS = ["mfa", "vault", "treasury", "rbac", "screening", "controls"] as const;

export function SettingsAdmin({
  screening,
  deployment,
  strategies,
}: {
  screening: Record<string, string | boolean>;
  deployment: {
    live_capital_usd: string | null;
    paper_capital_usd: string | null;
    emergency_policy: string;
    supported_chains: string[];
  };
  strategies: { id: string; name: string; is_enabled: boolean }[];
}) {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [tab, setTab] = useState<(typeof TABS)[number]>("mfa");
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [mfa, setMfa] = useState("");
  const [secretName, setSecretName] = useState("");
  const [secretValue, setSecretValue] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [thresholds, setThresholds] = useState(screening);
  const [liveCapital, setLiveCapital] = useState(deployment.live_capital_usd ?? "");
  const [paperCapital, setPaperCapital] = useState(deployment.paper_capital_usd ?? "");
  const [policy, setPolicy] = useState(deployment.emergency_policy);
  const [chains, setChains] = useState(deployment.supported_chains.join(", "));
  const [enablement, setEnablement] = useState<Record<string, boolean>>(
    Object.fromEntries(strategies.map((strategy) => [strategy.id, strategy.is_enabled])),
  );

  async function token() {
    return session ?? (await signIn(email, password));
  }

  function fail(error: unknown, fallback: string) {
    const code = (error as Error & { status?: number }).status;
    if (code === 403) {
      setForbidden(true);
    }
    setMessage(error instanceof Error ? error.message : fallback);
    push(error instanceof Error ? error.message : fallback, "danger");
  }

  async function loadSecurity() {
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/security/status", { token: active.token });
      setStatus(JSON.stringify(payload, null, 2));
    } catch (error) {
      fail(error, "Security status failed");
    }
  }

  async function enroll() {
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/security/mfa/enroll", { method: "POST", token: active.token });
      setStatus(JSON.stringify(payload, null, 2));
    } catch (error) {
      fail(error, "MFA enroll failed");
    }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault();
    setForbidden(false);
    try {
      const active = await token();
      await clientJson("/api/v1/security/mfa/confirm", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ code: mfa }),
      });
      setMessage("MFA confirmed.");
      push("MFA confirmed.");
    } catch (error) {
      fail(error, "MFA confirm failed");
    }
  }

  async function writeVault(event: FormEvent) {
    event.preventDefault();
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<{ name: string; stored: boolean; value: null }>("/api/v1/security/vault", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ name: secretName, value: secretValue, mfa_code: mfa }),
      });
      setSecretValue("");
      setMessage(`Stored ${payload.name}. Returned value is ${String(payload.value)}.`);
      push(`Stored ${payload.name}.`);
    } catch (error) {
      fail(error, "Vault write failed");
    }
  }

  async function rotate() {
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/security/secrets/rotate", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ mfa_code: mfa }),
      });
      setStatus(JSON.stringify(payload, null, 2));
      push("Secret rotation submitted.");
    } catch (error) {
      fail(error, "Rotation failed");
    }
  }

  async function saveScreening(event: FormEvent) {
    event.preventDefault();
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<{ thresholds: Record<string, string | boolean> }>("/api/v1/mcie/screening", {
        method: "PUT",
        token: active.token,
        body: JSON.stringify({
          top10_holder_max_pct: String(thresholds.top10_holder_max_pct),
          min_volume_60m_usd: String(thresholds.min_volume_60m_usd),
          require_mint_revoked: Boolean(thresholds.require_mint_revoked),
          require_freeze_revoked: Boolean(thresholds.require_freeze_revoked),
          require_lp_lock_or_burn: Boolean(thresholds.require_lp_lock_or_burn),
          require_developer_check: Boolean(thresholds.require_developer_check),
          require_bundled_evaluation: Boolean(thresholds.require_bundled_evaluation),
        }),
      });
      setThresholds(payload.thresholds);
      setMessage("Screening thresholds updated.");
      push("Screening thresholds updated.");
    } catch (error) {
      fail(error, "Screening update failed");
    }
  }

  async function saveControls(event: FormEvent) {
    event.preventDefault();
    setForbidden(false);
    try {
      const active = await token();
      await clientJson("/api/v1/deployment/controls", {
        method: "PUT",
        token: active.token,
        body: JSON.stringify({
          live_capital_usd: liveCapital,
          paper_capital_usd: paperCapital,
          emergency_policy: policy,
          supported_chains: chains
            .split(",")
            .map((item) => item.trim())
            .filter(Boolean),
          strategy_enablement: enablement,
          mfa_code: mfa || undefined,
        }),
      });
      setMessage("Deployment controls updated.");
      push("Deployment controls updated.");
    } catch (error) {
      fail(error, "Deployment controls update failed");
    }
  }

  return (
    <section className="rounded border border-border bg-card p-4">
      <div className="flex flex-wrap gap-2">
        {TABS.map((item) => (
          <button key={item} type="button" className={`rounded border px-2 py-1 text-xs uppercase ${tab === item ? "border-primary text-primary" : "border-border"}`} onClick={() => setTab(item)}>
            {item}
          </button>
        ))}
      </div>
      <div className="mt-3 grid gap-2 sm:grid-cols-3">
        <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
        <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        <input className="rounded border border-input bg-background px-3 py-2 font-mono text-sm" value={mfa} onChange={(event) => setMfa(event.target.value)} aria-label="MFA code" placeholder="TOTP" />
      </div>
      {tab === "mfa" ? (
        <div className="mt-4 space-y-2">
          <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void loadSecurity()}>
            Load security status
          </button>
          <button type="button" className="ml-2 rounded border border-border px-3 py-2 text-sm" onClick={() => void enroll()}>
            Enroll TOTP
          </button>
          <form onSubmit={confirm}>
            <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground">
              Confirm TOTP
            </button>
          </form>
        </div>
      ) : null}
      {tab === "vault" ? (
        <form onSubmit={writeVault} className="mt-4 space-y-2">
          <input className="w-full rounded border border-input bg-background px-3 py-2 text-sm" value={secretName} onChange={(event) => setSecretName(event.target.value)} placeholder="Secret name" />
          <input type="password" className="w-full rounded border border-input bg-background px-3 py-2 text-sm" value={secretValue} onChange={(event) => setSecretValue(event.target.value)} placeholder="Secret value" />
          <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground">
            Store masked secret
          </button>
          <button type="button" className="ml-2 rounded border border-border px-3 py-2 text-sm" onClick={() => void rotate()}>
            Rotate secrets
          </button>
        </form>
      ) : null}
      {tab === "treasury" ? (
        <p className="mt-4 text-sm text-muted-foreground">
          Withdrawals and treasury signing stay blocked. Agents cannot withdraw or read private keys. This policy is enforced by the backend and is not editable from the browser.
        </p>
      ) : null}
      {tab === "rbac" ? (
        <table className="terminal-table mt-4">
          <thead>
            <tr>
              <th>Role</th>
              <th>Scope</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>owner</td>
              <td>risk override, live activation, vault, DLQ replay</td>
            </tr>
            <tr>
              <td>operator</td>
              <td>trading read and configured writes allowed by RBAC</td>
            </tr>
            <tr>
              <td>viewer</td>
              <td>read-only surfaces</td>
            </tr>
            <tr>
              <td>agent</td>
              <td>cannot sign or broadcast</td>
            </tr>
            <tr>
              <td>signer</td>
              <td>isolated signing only</td>
            </tr>
          </tbody>
        </table>
      ) : null}
      {tab === "screening" ? (
        <form onSubmit={saveScreening} className="mt-4 grid gap-2 sm:grid-cols-2">
          {(["top10_holder_max_pct", "min_volume_60m_usd"] as const).map((key) => (
            <label key={key} className="text-sm">
              {key}
              <input
                className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono"
                value={String(thresholds[key] ?? "")}
                onChange={(event) => setThresholds((current) => ({ ...current, [key]: event.target.value }))}
              />
            </label>
          ))}
          {(
            [
              "require_mint_revoked",
              "require_freeze_revoked",
              "require_lp_lock_or_burn",
              "require_developer_check",
              "require_bundled_evaluation",
            ] as const
          ).map((key) => (
            <label key={key} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={Boolean(thresholds[key])}
                onChange={(event) => setThresholds((current) => ({ ...current, [key]: event.target.checked }))}
              />
              {key}
            </label>
          ))}
          <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground sm:col-span-2">
            Save screening thresholds
          </button>
        </form>
      ) : null}
      {tab === "controls" ? (
        <form onSubmit={saveControls} className="mt-4 grid gap-2 sm:grid-cols-2">
          <label className="text-sm">
            Live capital USD
            <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={liveCapital} onChange={(event) => setLiveCapital(event.target.value)} />
          </label>
          <label className="text-sm">
            Paper capital USD
            <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={paperCapital} onChange={(event) => setPaperCapital(event.target.value)} />
          </label>
          <label className="text-sm">
            Emergency policy
            <select className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={policy} onChange={(event) => setPolicy(event.target.value)}>
              <option value="hold">hold</option>
              <option value="flatten">flatten</option>
            </select>
          </label>
          <label className="text-sm">
            Supported chains
            <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={chains} onChange={(event) => setChains(event.target.value)} />
          </label>
          <div className="sm:col-span-2">
            <p className="text-sm">Strategy enablement</p>
            <ul className="mt-2 space-y-1 text-sm">
              {strategies.map((strategy) => (
                <li key={strategy.id}>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={Boolean(enablement[strategy.id])}
                      onChange={(event) => setEnablement((current) => ({ ...current, [strategy.id]: event.target.checked }))}
                    />
                    {strategy.name}
                  </label>
                </li>
              ))}
            </ul>
          </div>
          <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground sm:col-span-2">
            Save deployment controls
          </button>
        </form>
      ) : null}
      {forbidden ? <ForbiddenState detail="The current role cannot change vault, screening, or deployment controls." /> : null}
      {status ? <pre className="mt-3 overflow-x-auto font-mono text-[11px] text-muted-foreground">{status}</pre> : null}
      {message ? <p className="mt-3 text-sm text-muted-foreground">{message}</p> : null}
    </section>
  );
}
