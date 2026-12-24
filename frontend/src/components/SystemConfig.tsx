"use client";

import { FormEvent, useState } from "react";
import { RiskControls } from "@/components/RiskControls";
import { SecurityPanel } from "@/components/SecurityPanel";
import type { PublicConfig } from "@/lib/api";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

function flag(value: boolean | null | undefined): string {
  if (value === null || value === undefined) {
    return "unverified";
  }
  return value ? "yes" : "no";
}

export function SystemConfig({ config }: { config: PublicConfig }) {
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [top10, setTop10] = useState(String(config.screening.top10_holder_max_pct ?? ""));
  const [minVolume, setMinVolume] = useState(String(config.screening.min_volume_60m_usd ?? ""));
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function saveScreening(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const login = await fetch(`${apiBase()}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!login.ok) {
      setError("Authentication failed. Screening updates require CONFIG_WRITE.");
      return;
    }
    const token = (await login.json()) as { access_token: string };
    const response = await fetch(`${apiBase()}/api/v1/mcie/screening`, {
      method: "PUT",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        Authorization: `Bearer ${token.access_token}`,
      },
      body: JSON.stringify({
        top10_holder_max_pct: top10,
        min_volume_60m_usd: minVolume,
        require_mint_revoked: config.screening.require_mint_revoked !== false,
        require_freeze_revoked: config.screening.require_freeze_revoked !== false,
        require_lp_lock_or_burn: config.screening.require_lp_lock_or_burn !== false,
        require_developer_check: config.screening.require_developer_check !== false,
        require_bundled_evaluation: config.screening.require_bundled_evaluation !== false,
      }),
    });
    const payload = (await response.json()) as { detail?: string };
    if (!response.ok) {
      setError(payload.detail || `Screening update failed with ${response.status}`);
      return;
    }
    setMessage("Screening thresholds updated from the live MCIE profile.");
  }

  return (
    <div className="space-y-4">
      <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Operational mode</p>
          <p className="mt-2 text-lg">{config.trading_mode}</p>
          <p className="mt-1 font-mono text-xs text-terminal-muted">
            env {config.env_trading_mode} · live enabled {flag(config.live_trading_enabled)}
          </p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Paper capital</p>
          <p className="mt-2 text-lg">{config.paper_capital_usd ?? config.paper_capital_state}</p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Live capital</p>
          <p className="mt-2 text-lg">{config.live_capital_usd ?? config.live_capital_state}</p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Production deployment</p>
          <p className="mt-2 text-lg">
            {config.deployment.live_activation_confirmed ? "live confirmed" : "paper default"}
          </p>
          <p className="mt-1 font-mono text-xs text-terminal-muted">
            heartbeat {config.deployment.heartbeat_ok ? "fresh" : "stale"}
          </p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Grok</p>
          <p className="mt-2 text-lg">{config.grok.status}</p>
          <p className="mt-1 font-mono text-xs text-terminal-muted">
            {config.grok.classifier_model} · {config.grok.reasoning_model}
          </p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Telegram</p>
          <p className="mt-2 text-lg">{config.telegram.status}</p>
          <p className="mt-1 font-mono text-xs text-terminal-muted">secrets masked</p>
        </div>
      </section>
      <p className="text-sm text-terminal-muted">{config.note}</p>
      <SecurityPanel config={config} />
      <RiskControls mode={config.trading_mode} />
      <section className="rounded border border-terminal-line bg-terminal-panel p-4">
        <h3 className="text-sm font-semibold">Live risk defaults</h3>
        <dl className="mt-3 grid gap-2 md:grid-cols-3">
          {Object.entries(config.risk).map(([key, value]) => (
            <div key={key}>
              <dt className="font-mono text-xs text-terminal-muted">{key}</dt>
              <dd className="text-sm">{value === null || value === undefined ? "unconfigured" : String(value)}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="rounded border border-terminal-line bg-terminal-panel p-4">
        <h3 className="text-sm font-semibold">Screening thresholds</h3>
        <dl className="mt-3 grid gap-2 md:grid-cols-3">
          {Object.entries(config.screening).map(([key, value]) => (
            <div key={key}>
              <dt className="font-mono text-xs text-terminal-muted">{key}</dt>
              <dd className="text-sm">{String(value)}</dd>
            </div>
          ))}
        </dl>
        <form className="mt-4 grid gap-3 md:grid-cols-2" onSubmit={saveScreening}>
          <label className="text-sm">
            Owner email
            <input
              className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="text-sm">
            Owner password
            <input
              className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          <label className="text-sm">
            Top-10 holder max pct
            <input
              className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
              value={top10}
              onChange={(event) => setTop10(event.target.value)}
            />
          </label>
          <label className="text-sm">
            Min 60m volume USD
            <input
              className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
              value={minVolume}
              onChange={(event) => setMinVolume(event.target.value)}
            />
          </label>
          <button
            className="rounded border border-terminal-line px-3 py-2 text-sm md:col-span-2"
            type="submit"
          >
            Update screening thresholds
          </button>
        </form>
        {message ? <p className="mt-2 text-sm text-terminal-accent">{message}</p> : null}
        {error ? <p className="mt-2 text-sm text-terminal-muted">{error}</p> : null}
      </section>
      <section className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
        <h3 className="px-4 pt-4 text-sm font-semibold">Integration status</h3>
        <table className="mt-2 w-full text-left text-sm">
          <thead className="font-mono text-xs uppercase text-terminal-muted">
            <tr>
              <th className="px-4 py-3">Integration</th>
              <th>Status</th>
              <th>Secret</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(config.integrations).map(([name, row]) => (
              <tr key={name} className="border-t border-terminal-line">
                <td className="px-4 py-2">{name}</td>
                <td className="font-mono">{row.status}</td>
                <td className="font-mono text-xs">masked</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
