"use client";

import { FormEvent, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

const TABS = ["mfa", "vault", "treasury", "rbac", "screening"] as const;

export function SettingsAdmin({ screening }: { screening: Record<string, string | boolean> }) {
  const { session, signIn } = useSession();
  const [tab, setTab] = useState<(typeof TABS)[number]>("mfa");
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [mfa, setMfa] = useState("");
  const [secretName, setSecretName] = useState("");
  const [secretValue, setSecretValue] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function token() {
    return session ?? (await signIn(email, password));
  }

  async function loadSecurity() {
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/security/status", { token: active.token });
      setStatus(JSON.stringify(payload, null, 2));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Security status failed");
    }
  }

  async function enroll() {
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/security/mfa/enroll", { method: "POST", token: active.token });
      setStatus(JSON.stringify(payload, null, 2));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "MFA enroll failed");
    }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault();
    try {
      const active = await token();
      await clientJson("/api/v1/security/mfa/confirm", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ code: mfa }),
      });
      setMessage("MFA confirmed.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "MFA confirm failed");
    }
  }

  async function writeVault(event: FormEvent) {
    event.preventDefault();
    try {
      const active = await token();
      const payload = await clientJson<{ name: string; stored: boolean; value: null }>("/api/v1/security/vault", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ name: secretName, value: secretValue, mfa_code: mfa }),
      });
      setSecretValue("");
      setMessage(`Stored ${payload.name}. Returned value is ${String(payload.value)}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Vault write failed");
    }
  }

  async function rotate() {
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/security/secrets/rotate", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ mfa_code: mfa }),
      });
      setStatus(JSON.stringify(payload, null, 2));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Rotation failed");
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
        <dl className="mt-4 grid gap-2 sm:grid-cols-2">
          {Object.entries(screening).map(([key, value]) => (
            <div key={key}>
              <dt className="font-mono text-xs text-muted-foreground">{key}</dt>
              <dd className="font-mono text-sm">{String(value)}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {status ? <pre className="mt-3 overflow-x-auto font-mono text-[11px] text-muted-foreground">{status}</pre> : null}
      {message ? <p className="mt-3 text-sm text-muted-foreground">{message}</p> : null}
    </section>
  );
}
