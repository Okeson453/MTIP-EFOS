"use client";

import { useEffect, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

export function PaperControls({ stops, trailing }: { stops: number; trailing: number }) {
  const { session, signIn } = useSession();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [limits, setLimits] = useState<Record<string, string | number | null> | null>(null);

  useEffect(() => {
    void clientJson<{ limits: Record<string, string | number | null> }>("/api/v1/rme/config")
      .then((payload) => setLimits(payload.limits))
      .catch(() => setLimits(null));
  }, []);

  async function run(path: string) {
    try {
      const active = session ?? (await signIn(email, password));
      const payload = await clientJson<Record<string, unknown>>(path, { method: "POST", token: active.token });
      setMessage(JSON.stringify(payload));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Paper action failed");
    }
  }

  return (
    <section className="rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Paper order entry</h2>
      <p className="mt-2 text-sm text-muted-foreground">
        The paper API runs a cycle and validation. It does not accept a per-token order ticket. Slippage, stop-loss, and trailing-stop come from the persisted RME limits. Latency is not a paper-order field. Stop events {stops}. Trailing events {trailing}.
      </p>
      <dl className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <dt className="font-mono text-xs text-muted-foreground">Max slippage bps</dt>
          <dd className="font-mono text-sm">{limits?.max_slippage_bps ?? "unavailable"}</dd>
        </div>
        <div>
          <dt className="font-mono text-xs text-muted-foreground">Initial stop loss</dt>
          <dd className="font-mono text-sm">{limits?.initial_stop_loss_pct ?? "unavailable"}</dd>
        </div>
        <div>
          <dt className="font-mono text-xs text-muted-foreground">Trailing stop</dt>
          <dd className="font-mono text-sm">{limits?.trailing_stop_pct ?? "unavailable"}</dd>
        </div>
        <div>
          <dt className="font-mono text-xs text-muted-foreground">Order failure timeout</dt>
          <dd className="font-mono text-sm">{limits?.order_failure_timeout_seconds ?? "unavailable"}</dd>
        </div>
      </dl>
      {!session ? (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
          <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        </div>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground" onClick={() => void run("/api/v1/hre/paper/runs")}>
          Run paper cycle
        </button>
        <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void run("/api/v1/hre/paper/validation")}>
          Run paper validation
        </button>
      </div>
      {message ? <pre className="mt-3 overflow-x-auto font-mono text-[11px] text-muted-foreground">{message}</pre> : null}
    </section>
  );
}
