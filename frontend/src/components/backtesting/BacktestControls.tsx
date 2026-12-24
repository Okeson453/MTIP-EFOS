"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

const KINDS = ["strategy", "wallet_follow", "walk_forward", "monte_carlo", "regime", "replay"];

export function BacktestControls({ strategyId }: { strategyId?: string }) {
  const { session, signIn } = useSession();
  const [kind, setKind] = useState("strategy");
  const [family, setFamily] = useState("independent");
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  async function launch() {
    try {
      const active = session ?? (await signIn(email, password));
      const payload = await clientJson<{ id: string; status: string; result_label: string }>("/api/v1/hre/runs", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ kind, family }),
      });
      setMessage(`Launched ${payload.id} · ${payload.status} · ${payload.result_label}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Backtest launch failed");
    }
  }

  return (
    <section className="rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Launch simulated run</h2>
      {strategyId ? <p className="mt-2 text-sm text-muted-foreground">Strategy context {strategyId}</p> : null}
      <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm">
          Kind
          <select className="mt-1 w-full rounded border border-input bg-background px-2 py-2" value={kind} onChange={(event) => setKind(event.target.value)}>
            {KINDS.map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          Family
          <input className="mt-1 w-full rounded border border-input bg-background px-2 py-2" value={family} onChange={(event) => setFamily(event.target.value)} />
        </label>
        {!session ? (
          <>
            <input className="rounded border border-input bg-background px-2 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
            <input type="password" className="rounded border border-input bg-background px-2 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
          </>
        ) : null}
      </div>
      <button type="button" className="mt-3 rounded bg-primary px-3 py-2 text-sm text-primary-foreground" onClick={() => void launch()}>
        Run backtest
      </button>
      {message ? <p className="mt-2 text-sm text-muted-foreground">{message}</p> : null}
    </section>
  );
}
