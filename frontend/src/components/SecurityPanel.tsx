"use client";

import { FormEvent, useState } from "react";
import type { PublicConfig } from "@/lib/api";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function SecurityPanel({ config }: { config: PublicConfig }) {
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [secret, setSecret] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function ownerToken(): Promise<string> {
    const login = await fetch(`${apiBase()}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!login.ok) {
      throw new Error("Authentication failed. Security controls require the owner.");
    }
    const payload = (await login.json()) as { access_token: string };
    return payload.access_token;
  }

  async function enroll(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const token = await ownerToken();
      const response = await fetch(`${apiBase()}/api/v1/security/mfa/enroll`, {
        method: "POST",
        headers: { Accept: "application/json", Authorization: `Bearer ${token}` },
      });
      const payload = (await response.json()) as { detail?: string; secret?: string };
      if (!response.ok) {
        throw new Error(payload.detail || `MFA enrollment failed with ${response.status}`);
      }
      setSecret(payload.secret ?? null);
      setMessage("MFA enrollment started. Confirm the authenticator code to enable it.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to enroll MFA");
    }
  }

  async function confirm() {
    setError(null);
    setMessage(null);
    try {
      const token = await ownerToken();
      const response = await fetch(`${apiBase()}/api/v1/security/mfa/confirm`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ code }),
      });
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail || `MFA confirmation failed with ${response.status}`);
      }
      setSecret(null);
      setMessage("MFA is enrolled. Privileged owner actions now require a TOTP code.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to confirm MFA");
    }
  }

  async function rotate() {
    setError(null);
    setMessage(null);
    try {
      const token = await ownerToken();
      const response = await fetch(`${apiBase()}/api/v1/security/secrets/rotate`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ mfa_code: code }),
      });
      const payload = (await response.json()) as { detail?: string; values_exposed?: boolean };
      if (!response.ok) {
        throw new Error(
          typeof payload.detail === "string"
            ? payload.detail
            : `Secrets rotation failed with ${response.status}`,
        );
      }
      setMessage("Secrets rotation recorded. Vault values were not returned.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to rotate secrets");
    }
  }

  return (
    <section className="rounded border border-terminal-line bg-terminal-panel p-4">
      <h3 className="text-sm font-semibold">Security, MFA, and treasury</h3>
      <div className="mt-3 grid gap-3 md:grid-cols-4">
        <div>
          <p className="font-mono text-xs text-terminal-muted">MFA</p>
          <p className="mt-1 text-lg">{config.mfa_enrolled ? "enrolled" : "not enrolled"}</p>
        </div>
        <div>
          <p className="font-mono text-xs text-terminal-muted">Vault records</p>
          <p className="mt-1 text-lg">{config.vault_records}</p>
        </div>
        <div>
          <p className="font-mono text-xs text-terminal-muted">Withdrawals</p>
          <p className="mt-1 text-lg">
            {config.treasury.withdrawals_allowed ? "allowed" : "restricted"}
          </p>
        </div>
        <div>
          <p className="font-mono text-xs text-terminal-muted">Treasury signing</p>
          <p className="mt-1 text-lg">
            {config.treasury.treasury_signing_allowed ? "allowed" : "blocked"}
          </p>
        </div>
      </div>
      <p className="mt-3 text-sm text-terminal-muted">
        Agents cannot read private keys or withdraw treasury funds. Secrets stay encrypted and
        masked. Live capital {config.live_capital_usd ?? config.live_capital_state}. Deployment
        heartbeat {config.deployment.heartbeat_ok ? "fresh" : "stale"}.
      </p>
      <form className="mt-4 grid gap-3 md:grid-cols-2" onSubmit={enroll}>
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
          MFA code
          <input
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={code}
            onChange={(event) => setCode(event.target.value)}
          />
        </label>
        <div className="flex flex-wrap items-end gap-2">
          <button className="rounded border border-terminal-line px-3 py-2 text-sm" type="submit">
            Start MFA enrollment
          </button>
          <button
            className="rounded border border-terminal-line px-3 py-2 text-sm"
            type="button"
            onClick={() => void confirm()}
          >
            Confirm MFA
          </button>
          <button
            className="rounded border border-terminal-line px-3 py-2 text-sm"
            type="button"
            onClick={() => void rotate()}
          >
            Rotate vault secrets
          </button>
        </div>
      </form>
      {secret ? (
        <p className="mt-3 font-mono text-xs text-terminal-muted">
          Enrollment secret shown once: {secret}
        </p>
      ) : null}
      {message ? <p className="mt-2 text-sm text-terminal-accent">{message}</p> : null}
      {error ? <p className="mt-2 text-sm text-terminal-muted">{error}</p> : null}
    </section>
  );
}
