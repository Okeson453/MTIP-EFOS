"use client";

import { FormEvent, useState } from "react";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function RiskControls({ mode }: { mode: string }) {
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("owner operational control");
  const [mfaCode, setMfaCode] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function authorizedPost(path: string, extra: Record<string, string> = {}) {
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const login = await fetch(`${apiBase()}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!login.ok) {
        throw new Error("Authentication failed. Mode and emergency controls require the owner.");
      }
      const token = (await login.json()) as { access_token: string };
      const response = await fetch(`${apiBase()}${path}`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          Authorization: `Bearer ${token.access_token}`,
        },
        body: JSON.stringify({ reason, mfa_code: mfaCode || undefined, ...extra }),
      });
      const payload = (await response.json()) as {
        detail?: string | { message?: string; blocked_reasons?: string[] };
        mode?: string;
      };
      if (!response.ok) {
        const detail =
          typeof payload.detail === "string"
            ? payload.detail
            : payload.detail?.blocked_reasons?.join(", ") ||
              payload.detail?.message ||
              `Request failed with ${response.status}`;
        throw new Error(detail);
      }
      setMessage(`Operational mode is now ${payload.mode ?? "updated"}.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update operational mode");
    } finally {
      setLoading(false);
    }
  }

  async function onEmergency(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await authorizedPost("/api/v1/rme/emergency");
  }

  return (
    <section className="rounded border border-terminal-line bg-terminal-panel p-4">
      <h3 className="text-sm font-semibold">Operational mode controls</h3>
      <p className="mt-2 text-sm text-terminal-muted">
        Paper trading is the default safe mode. Live mode stays blocked until the owner completes
        the readiness gate, MFA, confirmation phrase, and wallet authorization. Emergency suspension
        halts new entries immediately.
      </p>
      <form className="mt-4 grid gap-3 md:grid-cols-2" onSubmit={onEmergency}>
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
        <label className="text-sm md:col-span-2">
          Reason
          <input
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>
        <label className="text-sm">
          MFA code
          <input
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={mfaCode}
            onChange={(event) => setMfaCode(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Live confirmation phrase
          <input
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
            placeholder="ACTIVATE LIVE TRADING"
          />
        </label>
        <div className="flex flex-wrap gap-2 md:col-span-2">
          <button
            className="rounded border border-terminal-line px-3 py-2 text-sm"
            type="submit"
            disabled={loading}
          >
            Trigger emergency suspension
          </button>
          <button
            className="rounded border border-terminal-line px-3 py-2 text-sm"
            type="button"
            disabled={loading}
            onClick={() => authorizedPost("/api/v1/rme/emergency/reset")}
          >
            Reset emergency suspension
          </button>
          <button
            className="rounded border border-terminal-line px-3 py-2 text-sm"
            type="button"
            disabled={loading}
            onClick={() =>
              authorizedPost("/api/v1/deployment/activate-live", { confirmation })
            }
          >
            Request live activation
          </button>
          <button
            className="rounded border border-terminal-line px-3 py-2 text-sm"
            type="button"
            disabled={loading}
            onClick={() => authorizedPost("/api/v1/rme/mode/paper")}
          >
            Return to paper mode
          </button>
        </div>
      </form>
      <p className="mt-3 font-mono text-xs text-terminal-muted">Current mode: {mode}</p>
      {message ? <p className="mt-2 text-sm text-terminal-accent">{message}</p> : null}
      {error ? <p className="mt-2 text-sm text-terminal-muted">{error}</p> : null}
    </section>
  );
}
