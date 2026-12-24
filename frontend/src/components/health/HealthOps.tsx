"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { ForbiddenState } from "@/components/ui/states";
import { useToast } from "@/components/ui/Toast";

export function HealthOps() {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [mfa, setMfa] = useState("");
  const [recordId, setRecordId] = useState("");
  const [dlq, setDlq] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  async function token() {
    return session ?? (await signIn(email, password));
  }

  function fail(error: unknown, fallback: string) {
    const status = (error as Error & { status?: number }).status;
    if (status === 403) {
      setForbidden(true);
    }
    setMessage(error instanceof Error ? error.message : fallback);
    push(error instanceof Error ? error.message : fallback, "danger");
  }

  async function inspect() {
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/deployment/dlq", { token: active.token });
      setDlq(JSON.stringify(payload, null, 2));
    } catch (error) {
      fail(error, "DLQ inspect failed");
    }
  }

  async function replay() {
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/deployment/dlq/replay", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ record_id: recordId, mfa_code: mfa || undefined }),
      });
      setMessage(JSON.stringify(payload));
      push("DLQ replay submitted.");
    } catch (error) {
      fail(error, "DLQ replay failed");
    }
  }

  async function reconcile() {
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/deployment/reconcile", {
        method: "POST",
        token: active.token,
      });
      setMessage(JSON.stringify(payload));
      push("Reconciliation submitted.");
    } catch (error) {
      fail(error, "Reconcile failed");
    }
  }

  async function runAal() {
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<Record<string, unknown>>("/api/v1/aal/runs", { method: "POST", token: active.token });
      setMessage(JSON.stringify(payload));
      push("AAL cycle submitted.");
    } catch (error) {
      fail(error, "AAL cycle failed");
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
      {forbidden ? <ForbiddenState detail="The current role cannot inspect or replay the dead-letter queue." /> : null}
      {dlq ? <pre className="overflow-x-auto font-mono text-[11px] text-muted-foreground">{dlq}</pre> : null}
      {message ? <p className="text-sm text-muted-foreground">{message}</p> : null}
    </section>
  );
}
