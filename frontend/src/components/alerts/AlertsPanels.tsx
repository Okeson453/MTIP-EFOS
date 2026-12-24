"use client";

import { useState } from "react";

type NotificationRow = { id: string; title: string; severity: string; status: string };
type EventRow = { id: string; occurred_at: string; category: string; severity: string; title: string; source: string };
type ReportRow = { id: string; kind: string; sample_state: string; generated_at: string; period_start: string; period_end: string };

const TABS = ["alerts", "notifications", "events", "reports"] as const;

export function AlertsPanels({
  notifications,
  events,
  reports,
  children,
}: {
  notifications: { notifications: NotificationRow[]; empty_reason: string | null };
  events: { events: EventRow[]; empty_reason: string | null };
  reports: { reports: ReportRow[]; empty_reason: string | null };
  children: React.ReactNode;
}) {
  const [tab, setTab] = useState<(typeof TABS)[number]>("alerts");
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {TABS.map((item) => (
          <button key={item} type="button" className={`rounded border px-2 py-1 font-mono text-xs uppercase ${tab === item ? "border-primary text-primary" : "border-border"}`} onClick={() => setTab(item)}>
            {item}
          </button>
        ))}
      </div>
      {tab === "alerts" ? children : null}
      {tab === "notifications" ? (
        <section className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Notifications</h2>
          {notifications.notifications.length === 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">{notifications.empty_reason || "No notifications have been recorded yet."}</p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {notifications.notifications.map((row) => (
                <li key={row.id}>
                  {row.severity} · {row.title} · {row.status}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
      {tab === "events" ? (
        <section className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">AAL events</h2>
          {events.events.length === 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">{events.empty_reason || "No AAL events have been recorded yet."}</p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {events.events.map((row) => (
                <li key={row.id}>
                  {row.occurred_at} · {row.category} · {row.title} · {row.source}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
      {tab === "reports" ? (
        <section className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Scheduled reports</h2>
          {reports.reports.length === 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">{reports.empty_reason || "No scheduled reports have been generated yet."}</p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {reports.reports.map((row) => (
                <li key={row.id}>
                  {row.kind} · {row.sample_state} · {row.generated_at}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
    </div>
  );
}
