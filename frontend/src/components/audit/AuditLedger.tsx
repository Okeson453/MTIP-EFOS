"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { ForbiddenState } from "@/components/ui/states";
import { SortableTable } from "@/components/ui/SortableTable";

type EventRow = {
  id: string;
  occurred_at: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  event_hash: string;
  prev_hash: string;
};

export function AuditLedger() {
  const { session, signIn } = useSession();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [events, setEvents] = useState<EventRow[]>([]);
  const [verify, setVerify] = useState<{ ok: boolean; checked?: number; event_count?: number; head_hash?: string } | null>(null);
  const [selected, setSelected] = useState<EventRow | null>(null);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  async function unlock() {
    setError(null);
    setForbidden(false);
    try {
      const active = session ?? (await signIn(email, password));
      const [ledger, chain] = await Promise.all([
        clientJson<{ events: EventRow[] }>("/api/v1/audit/events", { token: active.token }),
        clientJson<{ ok: boolean; checked?: number; event_count?: number; head_hash?: string }>("/api/v1/aal/audit/verify", {
          token: active.token,
        }),
      ]);
      setEvents(ledger.events);
      setVerify(chain);
    } catch (caught) {
      const status = (caught as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setError(caught instanceof Error ? caught.message : "Audit unlock failed");
    }
  }

  function exportBundle() {
    const blob = new Blob([JSON.stringify({ verify, events }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "mtip-audit-bundle.json";
    link.click();
    URL.revokeObjectURL(url);
  }

  const visible = events.filter((row) => !filter || `${row.action} ${row.actor} ${row.event_hash}`.toLowerCase().includes(filter.toLowerCase()));

  return (
    <div className="space-y-4">
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Tamper-evident chain</h2>
        <p className="mt-2 text-sm">
          {verify ? (verify.ok ? "intact" : "broken") : "locked"} · checked {verify?.checked ?? "—"} · events {verify?.event_count ?? "—"}
        </p>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <label className="text-sm">
            Email
            <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={email} onChange={(event) => setEmail(event.target.value)} />
          </label>
          <label className="text-sm">
            Password
            <input type="password" className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} />
          </label>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground" onClick={() => void unlock()}>
            Unlock audit log
          </button>
          <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void unlock()}>
            Re-verify full chain
          </button>
          <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={exportBundle} disabled={!verify}>
            Export audit bundle
          </button>
        </div>
      </section>
      {forbidden ? <ForbiddenState detail="The current role cannot read the audit ledger." /> : null}
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      <input className="w-full rounded border border-input bg-background px-3 py-2 text-sm" placeholder="Filter action, actor, or hash" value={filter} onChange={(event) => setFilter(event.target.value)} />
      <div className="rounded border border-border bg-card">
        <SortableTable
          rows={visible}
          rowKey={(row) => row.id}
          empty="Unlock the audit log to load events."
          columns={[
            { key: "when", label: "When", numeric: true, value: (row) => row.occurred_at },
            { key: "actor", label: "Actor", value: (row) => row.actor },
            {
              key: "action",
              label: "Action",
              value: (row) => row.action,
              render: (row) => (
                <button type="button" className="text-primary" onClick={() => setSelected(row)}>
                  {row.action}
                </button>
              ),
            },
            { key: "hash", label: "Hash", value: (row) => row.event_hash, render: (row) => <span className="font-mono text-xs">{row.event_hash}</span> },
            { key: "prev", label: "Prev hash", value: (row) => row.prev_hash, render: (row) => <span className="font-mono text-xs">{row.prev_hash}</span> },
          ]}
        />
      </div>
      {selected ? (
        <aside className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">Verification drawer</h2>
          <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-muted-foreground">{JSON.stringify(selected, null, 2)}</pre>
        </aside>
      ) : null}
    </div>
  );
}
