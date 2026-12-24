"use client";

import { useMemo, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import type { AalAlert } from "@/lib/api";
import { SortableTable } from "@/components/ui/SortableTable";
import { useToast } from "@/components/ui/Toast";
import { ForbiddenState } from "@/components/ui/states";

const SEVERITIES = ["all", "critical", "warning", "info"];

export function AlertsBoard({ alerts }: { alerts: AalAlert[] }) {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [severity, setSeverity] = useState("all");
  const [rows, setRows] = useState(alerts);
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const visible = useMemo(() => rows.filter((row) => severity === "all" || row.severity === severity), [rows, severity]);

  async function act(id: string, action: "ack" | "resolve") {
    try {
      const active = session ?? (await signIn(email, password));
      const updated = await clientJson<AalAlert>(`/api/v1/aal/alerts/${id}/${action}`, {
        method: "POST",
        token: active.token,
      });
      setRows((current) => current.map((row) => (row.id === updated.id ? updated : row)));
      push(`Alert ${action} saved.`);
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "Alert update failed");
      push(error instanceof Error ? error.message : "Alert update failed", "danger");
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {SEVERITIES.map((item) => (
          <button key={item} type="button" className={`rounded border px-2 py-1 font-mono text-xs ${severity === item ? "border-primary text-primary" : "border-border"}`} onClick={() => setSeverity(item)}>
            {item}
          </button>
        ))}
      </div>
      {!session ? (
        <div className="grid gap-2 sm:grid-cols-2">
          <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
          <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        </div>
      ) : null}
      <div className="rounded border border-border bg-card">
        <SortableTable
          rows={visible}
          rowKey={(row) => row.id}
          empty="No alerts match the current severity filter."
          columns={[
            { key: "severity", label: "Severity", value: (row) => row.severity },
            { key: "title", label: "Title", value: (row) => row.title },
            { key: "status", label: "Status", value: (row) => row.status },
            {
              key: "actions",
              label: "Actions",
              value: () => "",
              render: (row) => (
                <span className="space-x-2">
                  <button type="button" className="text-xs text-primary" onClick={() => void act(row.id, "ack")}>
                    Acknowledge
                  </button>
                  <button type="button" className="text-xs text-primary" onClick={() => void act(row.id, "resolve")}>
                    Resolve
                  </button>
                </span>
              ),
            },
          ]}
        />
      </div>
      <p className="text-sm text-muted-foreground">Mute is not a backend action. Acknowledge and resolve are the supported controls. Alert rule thresholds are not exposed as a dedicated AAL write API.</p>
      {forbidden ? <ForbiddenState detail="The current role cannot acknowledge or resolve alerts." /> : null}
      {message ? <p className="text-sm text-destructive">{message}</p> : null}
    </div>
  );
}
