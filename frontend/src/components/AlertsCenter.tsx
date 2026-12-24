"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/EmptyState";
import { alertSectionHref, type AalAlert, type AalReport, type AalStatus } from "@/lib/api";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

function wsUrl(): string {
  const base = apiBase();
  if (base.startsWith("https://")) {
    return `${base.replace("https://", "wss://")}/api/v1/aal/ws`;
  }
  return `${base.replace("http://", "ws://")}/api/v1/aal/ws`;
}

function severityClass(severity: string): string {
  if (severity === "critical") {
    return "text-red-400";
  }
  if (severity === "warning") {
    return "text-amber-300";
  }
  return "text-terminal-muted";
}

export function AlertsCenter({ initial }: { initial: AalStatus | null }) {
  const [status, setStatus] = useState<AalStatus | null>(initial);
  const [socketState, setSocketState] = useState("connecting");
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;
    let retry = 1000;
    let timer: number | undefined;

    const connect = () => {
      if (closed) {
        return;
      }
      setSocketState("connecting");
      socket = new WebSocket(wsUrl());
      socket.onopen = () => {
        retry = 1000;
        setSocketState("live");
      };
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as { type: string; data?: AalStatus };
          if (payload.type === "aal.snapshot" && payload.data) {
            setStatus(payload.data);
          }
        } catch {
          setSocketState("error");
        }
      };
      socket.onclose = () => {
        if (closed) {
          return;
        }
        setSocketState("reconnecting");
        timer = window.setTimeout(connect, retry);
        retry = Math.min(retry * 2, 15000);
      };
      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();
    return () => {
      closed = true;
      if (timer) {
        window.clearTimeout(timer);
      }
      socket?.close();
    };
  }, []);

  const openAlerts = useMemo(
    () => (status?.alerts ?? []).filter((alert) => alert.status !== "resolved"),
    [status],
  );

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const response = await fetch(`${apiBase()}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!response.ok) {
      setError("Authentication failed. Acknowledgement requires an authorized session.");
      return;
    }
    const payload = (await response.json()) as { access_token: string };
    setToken(payload.access_token);
  }

  async function mutate(alert: AalAlert, action: "ack" | "resolve") {
    if (!token) {
      setError("Sign in before acknowledging or resolving alerts.");
      return;
    }
    const response = await fetch(`${apiBase()}/api/v1/aal/alerts/${alert.id}/${action}`, {
      method: "POST",
      headers: { Accept: "application/json", Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      setError(`Alert ${action} failed with ${response.status}`);
    }
  }

  if (!status) {
    return <EmptyState title="Alerts Center" detail="Unable to load live AAL status." />;
  }

  return (
    <div className="space-y-4">
      <section className="grid gap-3 md:grid-cols-4">
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Open alerts</p>
          <p className="mt-2 text-lg">{status.counts.open}</p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Critical</p>
          <p className="mt-2 text-lg">{status.counts.critical}</p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">Telegram</p>
          <p className="mt-2 text-lg">{status.telegram.status}</p>
        </div>
        <div className="rounded border border-terminal-line bg-terminal-panel p-4">
          <p className="font-mono text-xs text-terminal-muted">WebSocket</p>
          <p className="mt-2 text-lg">{socketState}</p>
        </div>
      </section>

      <p className="text-sm text-terminal-muted">{status.note}</p>
      {status.telegram.status === "unconfigured" ? (
        <EmptyState
          title="Telegram unconfigured"
          detail={
            status.telegram.reason ||
            "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required. Sent receipts are never fabricated."
          }
        />
      ) : null}

      <form
        onSubmit={login}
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
        >
          {token ? "Session ready" : "Unlock actions"}
        </button>
      </form>
      {error ? <EmptyState title="Alert action blocked" detail={error} /> : null}

      <p className="font-mono text-xs text-terminal-muted">
        Showing {openAlerts.length} of {status.counts.open} open alerts
      </p>
      {openAlerts.length === 0 ? (
        <EmptyState
          title="Alerts Center"
          detail={status.empty_reason || "No open alerts. Resolved history stays in the event log."}
        />
      ) : (
        <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
          <table className="w-full text-left text-sm">
            <thead className="font-mono text-xs uppercase text-terminal-muted">
              <tr>
                <th className="px-4 py-3">Severity</th>
                <th>Category</th>
                <th>Title</th>
                <th>Status</th>
                <th>Book</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {openAlerts.map((alert) => (
                <tr key={alert.id} className="border-t border-terminal-line">
                  <td className={`px-4 py-2 font-mono uppercase ${severityClass(alert.severity)}`}>
                    {alert.severity}
                  </td>
                  <td>
                    <Link href={alertSectionHref(alert.category)} className="text-terminal-accent">
                      {alert.category}
                    </Link>
                  </td>
                  <td>
                    <p>{alert.title}</p>
                    <p className="text-xs text-terminal-muted">{alert.body}</p>
                  </td>
                  <td className="font-mono text-xs">dashboard · {alert.status}</td>
                  <td className="font-mono text-xs">{alert.result_label ?? "—"}</td>
                  <td className="space-x-2 py-2">
                    <button
                      type="button"
                      className="rounded border border-terminal-line px-2 py-1 text-xs disabled:opacity-40"
                      onClick={() => mutate(alert, "ack")}
                      disabled={alert.status === "acknowledged"}
                    >
                      Ack
                    </button>
                    <button
                      type="button"
                      className="rounded border border-terminal-line px-2 py-1 text-xs"
                      onClick={() => mutate(alert, "resolve")}
                    >
                      Resolve
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <section className="rounded border border-terminal-line bg-terminal-panel p-4">
        <h3 className="text-sm font-semibold">Scheduled reports</h3>
        <ReportList reports={status.reports} />
      </section>

      <section className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
        <h3 className="px-4 pt-4 text-sm font-semibold">Centralised event history</h3>
        {status.events.length === 0 ? (
          <p className="px-4 py-3 text-sm text-terminal-muted">No AAL events recorded yet.</p>
        ) : (
          <table className="mt-2 w-full text-left text-sm">
            <thead className="font-mono text-xs uppercase text-terminal-muted">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th>Category</th>
                <th>Title</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {status.events.map((event) => (
                <tr key={`${event.id}-${event.occurred_at}`} className="border-t border-terminal-line">
                  <td className="px-4 py-2 font-mono text-xs">{event.occurred_at}</td>
                  <td>{event.category}</td>
                  <td>{event.title}</td>
                  <td className="text-terminal-muted">{event.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

function ReportList({ reports }: { reports: AalReport[] }) {
  if (reports.length === 0) {
    return (
      <p className="mt-2 text-sm text-terminal-muted">
        Daily and weekly reports appear after the AAL worker persists TAE books. Missing PnL stays
        unconfigured or insufficient_sample.
      </p>
    );
  }
  return (
    <ul className="mt-3 space-y-2 text-sm">
      {reports.map((report) => (
        <li key={report.id} className="rounded border border-terminal-line px-3 py-2">
          <p className="font-mono text-xs uppercase text-terminal-muted">{report.kind}</p>
          <p>
            {report.sample_state} · {report.period_start} → {report.period_end}
          </p>
        </li>
      ))}
    </ul>
  );
}
