"use client";

import Link from "next/link";
import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { useToast } from "@/components/ui/Toast";
import type { MseStrategy } from "@/lib/api";
import { ForbiddenState } from "@/components/ui/states";

export function StrategyBoard({ strategies }: { strategies: MseStrategy[] }) {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [rows, setRows] = useState(strategies);
  const [selected, setSelected] = useState<MseStrategy | null>(strategies[0] ?? null);
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  async function toggle(strategy: MseStrategy) {
    try {
      const active = session ?? (await signIn(email, password));
      const updated = await clientJson<MseStrategy>(`/api/v1/mse/strategies/${strategy.id}`, {
        method: "PATCH",
        token: active.token,
        body: JSON.stringify({ is_enabled: !strategy.is_enabled }),
      });
      setRows((current) => current.map((row) => (row.id === updated.id ? { ...row, is_enabled: updated.is_enabled } : row)));
      setSelected(updated);
      setMessage(`${updated.name} is now ${updated.is_enabled ? "enabled" : "paused"}.`);
      push(`${updated.name} is now ${updated.is_enabled ? "enabled" : "paused"}.`);
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "Strategy update failed");
      push(error instanceof Error ? error.message : "Strategy update failed", "danger");
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="overflow-x-auto rounded border border-border bg-card">
        <table className="terminal-table">
          <thead>
            <tr>
              <th>Strategy</th>
              <th>Family</th>
              <th>State</th>
              <th>Enabled</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <Link href={`/strategies/${row.id}`} className="text-primary">
                    {row.name}
                  </Link>
                </td>
                <td>{row.family}</td>
                <td>{row.evaluation_state}</td>
                <td>{row.is_enabled ? "enabled" : "paused"}</td>
                <td className="space-x-2">
                  <button type="button" className="text-xs text-primary" onClick={() => void toggle(row)}>
                    {row.is_enabled ? "Pause" : "Enable"}
                  </button>
                  <Link href={`/backtesting?strategy=${row.id}`} className="text-xs text-primary">
                    Send to backtest
                  </Link>
                  <Link href={`/paper-trading?strategy=${row.id}`} className="text-xs text-primary">
                    Deploy to paper
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <aside className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Strategy builder</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          Create is unavailable because the backend only patches is_enabled. Rules below are read from the persisted strategy.
        </p>
        {!session ? (
          <div className="mt-3 grid gap-2">
            <input className="rounded border border-input bg-background px-2 py-1 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
            <input type="password" className="rounded border border-input bg-background px-2 py-1 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
          </div>
        ) : null}
        {selected ? (
          <pre className="mt-3 overflow-x-auto font-mono text-[11px] text-muted-foreground">
            {JSON.stringify(
              {
                entry_rules: selected.entry_rules,
                exit_rules: selected.exit_rules,
                sizing_rules: selected.sizing_rules,
                risk_params: selected.risk_params,
              },
              null,
              2,
            )}
          </pre>
        ) : null}
        {forbidden ? <ForbiddenState detail="The current role cannot enable or pause strategies." /> : null}
        {message ? <p className="mt-3 text-sm text-muted-foreground">{message}</p> : null}
      </aside>
    </div>
  );
}
