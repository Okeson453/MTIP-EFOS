"use client";

import { useState } from "react";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function HreControls() {
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [kind, setKind] = useState("strategy");
  const [family, setFamily] = useState("independent");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function launch() {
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
        throw new Error("Authentication failed. Launching a backtest requires an operator.");
      }
      const token = (await login.json()) as { access_token: string };
      const response = await fetch(`${apiBase()}/api/v1/hre/runs`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          Authorization: `Bearer ${token.access_token}`,
        },
        body: JSON.stringify({ kind, family }),
      });
      const payload = (await response.json()) as { detail?: string; status?: string; kind?: string };
      if (!response.ok) {
        throw new Error(payload.detail || "HRE launch failed");
      }
      setMessage(
        `Launched ${payload.kind ?? kind} with status ${payload.status ?? "unknown"}. Results are simulated.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to launch HRE run");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="rounded border border-terminal-line bg-terminal-panel p-4">
      <h3 className="text-sm font-semibold">Launch historical research</h3>
      <p className="mt-2 text-sm text-terminal-muted">
        Backtests use persisted observations only. Simulated PnL is never live realized profit.
      </p>
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <label className="text-sm">
          Owner email
          <input
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Password
          <input
            type="password"
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Kind
          <select
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={kind}
            onChange={(event) => setKind(event.target.value)}
          >
            <option value="strategy">strategy</option>
            <option value="wallet_follow">wallet_follow</option>
            <option value="walk_forward">walk_forward</option>
            <option value="monte_carlo">monte_carlo</option>
            <option value="regime">regime</option>
            <option value="replay">replay</option>
          </select>
        </label>
        <label className="text-sm">
          Family
          <select
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={family}
            onChange={(event) => setFamily(event.target.value)}
          >
            <option value="independent">independent</option>
            <option value="smart_money">smart_money</option>
            <option value="hybrid">hybrid</option>
          </select>
        </label>
      </div>
      <button
        type="button"
        className="mt-3 rounded bg-terminal-accent px-3 py-2 text-sm text-terminal-bg"
        onClick={() => void launch()}
        disabled={loading}
      >
        {loading ? "Launching…" : "Launch simulated run"}
      </button>
      {message ? <p className="mt-2 text-sm text-terminal-accent">{message}</p> : null}
      {error ? <p className="mt-2 text-sm text-red-400">{error}</p> : null}
    </section>
  );
}
