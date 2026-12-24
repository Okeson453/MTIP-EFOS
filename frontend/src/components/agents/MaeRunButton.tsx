"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { useToast } from "@/components/ui/Toast";
import { ForbiddenState } from "@/components/ui/states";

export function MaeRunButton() {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  async function run() {
    setForbidden(false);
    try {
      const active = session ?? (await signIn(email, password));
      const payload = await clientJson<Record<string, unknown>>("/api/v1/mae/runs", {
        method: "POST",
        token: active.token,
      });
      setMessage(`MAE cycle ${String(payload.correlation_id ?? "completed")}.`);
      push("MAE cycle triggered.");
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "MAE run failed");
      push(error instanceof Error ? error.message : "MAE run failed", "danger");
    }
  }

  return (
    <section className="rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Trigger six-agent cycle</h2>
      <p className="mt-2 text-sm text-muted-foreground">POST /api/v1/mae/runs. Agents cannot sign or broadcast.</p>
      {!session ? (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
          <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        </div>
      ) : null}
      <button type="button" className="mt-3 rounded bg-primary px-3 py-2 text-sm text-primary-foreground" onClick={() => void run()}>
        Run MAE cycle
      </button>
      {forbidden ? <ForbiddenState detail="The current role cannot trigger an MAE cycle." /> : null}
      {message ? <p className="mt-2 text-sm text-muted-foreground">{message}</p> : null}
    </section>
  );
}
