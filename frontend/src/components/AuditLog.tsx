"use client";

import { FormEvent, useState } from "react";
import { EmptyState } from "@/components/EmptyState";

type AuditEventRow = {
  id: string;
  occurred_at: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  event_hash: string;
  prev_hash: string;
};

type ChainVerification = {
  ok: boolean;
  checked: number;
  event_count: number;
  head_hash: string;
  break_reason: string | null;
  break_event_id: string | null;
};

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function AuditLog({ emptyReason }: { emptyReason: string }) {
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [events, setEvents] = useState<AuditEventRow[] | null>(null);
  const [verification, setVerification] = useState<ChainVerification | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const login = await fetch(`${apiBase()}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!login.ok) {
        throw new Error("Authentication failed. Audit logs require an authorized session.");
      }
      const token = (await login.json()) as { access_token: string };
      const headers = {
        Accept: "application/json",
        Authorization: `Bearer ${token.access_token}`,
      };
      const response = await fetch(`${apiBase()}/api/v1/audit/events?limit=50`, {
        cache: "no-store",
        headers,
      });
      if (!response.ok) {
        throw new Error(`Audit log request failed with ${response.status}`);
      }
      const payload = (await response.json()) as { events: AuditEventRow[] };
      setEvents(payload.events);
      const verify = await fetch(`${apiBase()}/api/v1/aal/audit/verify`, {
        cache: "no-store",
        headers,
      });
      if (!verify.ok) {
        throw new Error(`Audit chain verification failed with ${verify.status}`);
      }
      setVerification((await verify.json()) as ChainVerification);
    } catch (caught) {
      setEvents(null);
      setVerification(null);
      setError(caught instanceof Error ? caught.message : "Unable to load the audit trail");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <form
        onSubmit={onSubmit}
        className="grid gap-3 rounded border border-terminal-line bg-terminal-panel p-4 md:grid-cols-[1fr_1fr_auto]"
      >
        <label className="text-sm">
          <span className="font-mono text-xs uppercase text-terminal-muted">Email</span>
          <input
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="username"
          />
        </label>
        <label className="text-sm">
          <span className="font-mono text-xs uppercase text-terminal-muted">Password</span>
          <input
            className="mt-1 w-full rounded border border-terminal-line bg-terminal-bg px-3 py-2"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
          />
        </label>
        <button
          type="submit"
          className="self-end rounded bg-terminal-accent px-4 py-2 text-sm font-semibold text-terminal-bg"
          disabled={loading}
        >
          {loading ? "Loading…" : "Unlock audit log"}
        </button>
      </form>
      {error ? <EmptyState title="Audit log locked" detail={error} /> : null}
      {verification ? (
        <section className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs uppercase text-terminal-muted">Tamper-evident chain</p>
          <p className="mt-2 text-lg">{verification.ok ? "intact" : "broken"}</p>
          <p className="mt-1 font-mono text-xs text-terminal-muted">
            checked {verification.checked} / {verification.event_count}
            {verification.break_reason ? ` · ${verification.break_reason}` : ""}
          </p>
          <p className="mt-1 font-mono text-xs text-terminal-muted">
            head {verification.head_hash.slice(0, 16)}
          </p>
        </section>
      ) : null}
      {events && events.length === 0 ? <EmptyState title="Audit log" detail={emptyReason} /> : null}
      {events && events.length > 0 ? (
        <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
          <table className="w-full text-left text-sm">
            <thead className="font-mono text-xs uppercase text-terminal-muted">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Hash</th>
              </tr>
            </thead>
            <tbody>
              {events.map((row) => (
                <tr key={row.id} className="border-t border-terminal-line">
                  <td className="px-4 py-2 font-mono text-xs">{row.occurred_at}</td>
                  <td>{row.actor}</td>
                  <td>{row.action}</td>
                  <td className="font-mono text-xs text-terminal-muted">{row.event_hash.slice(0, 12)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {!events && !error ? (
        <EmptyState
          title="Audit log"
          detail="Sign in with an owner, operator, or viewer account to read the tamper-evident audit trail and verify the SHA-256 chain."
        />
      ) : null}
    </div>
  );
}
