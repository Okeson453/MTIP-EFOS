"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

export function HealthOps() {
  const { session, signIn } = useSession();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [mfa, setMfa] = useState("");
  const [recordId, setRecordId] = useState("");
  const [dlq, setDlq] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function token() {
    return session ?? (await signIn(email, password));
  }

  async function inspect() {
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/deployment/dlq", { token: active.token });
      setDlq(JSON.stringify(payload, null, 2));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "DLQ inspect failed");
    }
  }

  async function replay() {
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/deployment/dlq/replay", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ record_id: recordId, mfa_code: mfa || undefined }),
      });
      setMessage(JSON.stringify(payload));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "DLQ replay failed");
    }
  }

  async function reconcile() {
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/deployment/reconcile", {
        method: "POST",
        token: active.token,
      });
      setMessage(JSON.stringify(payload));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Reconcile failed");
    }
  }

  async function runAal() {
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/aal/runs", { method: "POST", token: active.token });
      setMessage(JSON.stringify(payload));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "AAL cycle failed");
    }
  }

  return (
    <section className="space-y-3 rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Dead-letter queue and reconciliation</h2>
      <div className="grid gap-2 sm:grid-cols-2">
        <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
        <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        <input className="rounded border border-input bg-background px-3 py-2 font-mono text-sm" value={mfa} onChange={(event) => setMfa(event.target.value)} aria-label="MFA code" placeholder="MFA code" />
        <input className="rounded border border-input bg-background px-3 py-2 font-mono text-sm" value={recordId} onChange={(event) => setRecordId(event.target.value)} aria-label="DLQ record id" placeholder="DLQ record id" />
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void inspect()}>
          Inspect DLQ
        </button>
        <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void replay()}>
          Replay DLQ record
        </button>
        <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void reconcile()}>
          Run reconciliation
        </button>
        <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void runAal()}>
          Run AAL cycle
        </button>
      </div>
      {dlq ? <pre className="overflow-x-auto font-mono text-[11px] text-muted-foreground">{dlq}</pre> : null}
      {message ? <p className="text-sm text-muted-foreground">{message}</p> : null}
    </section>
  );
}
