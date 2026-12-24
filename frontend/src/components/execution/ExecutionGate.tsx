"use client";

import { useState } from "react";
import { LiveActivationModal } from "@/components/shell/LiveActivationModal";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { liveBroadcastAllowed } from "@/lib/ui-logic";
import { useToast } from "@/components/ui/Toast";
import { ForbiddenState } from "@/components/ui/states";

export function ExecutionGate({ ready, proposalId }: { ready: boolean; proposalId: string | null }) {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const allowed = liveBroadcastAllowed(ready, proposalId);

  async function broadcast() {
    if (!allowed || !proposalId) {
      setMessage("Broadcast stays disabled while readiness is false.");
      return;
    }
    setForbidden(false);
    try {
      const active = session ?? (await signIn(email, password));
      const payload = await clientJson<Record<string, unknown>>("/api/v1/mle/execute", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ proposal_id: proposalId }),
      });
      setMessage(JSON.stringify(payload));
      push("Live execute request completed.");
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "Broadcast blocked");
      push(error instanceof Error ? error.message : "Broadcast blocked", "danger");
    }
  }

  return (
    <div className="space-y-3">
      {!session ? (
        <div className="grid gap-2 sm:grid-cols-2">
          <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
          <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        </div>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={!allowed}
          className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground disabled:opacity-40"
          onClick={() => void broadcast()}
        >
          Broadcast live order
        </button>
        <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => setOpen(true)}>
          Owner live activation ceremony
        </button>
        <LiveActivationModal open={open} onClose={() => setOpen(false)} />
      </div>
      {!allowed ? <p className="text-sm text-warn">Broadcast stays disabled and fail-closed while ready is false.</p> : null}
      {forbidden ? <ForbiddenState detail="The current role cannot broadcast a live order." /> : null}
      {message ? <p className="text-sm text-muted-foreground">{message}</p> : null}
    </div>
  );
}
