"use client";

import { useMemo, useState } from "react";
import type { TaeBook } from "@/lib/api";

const BOOKS = ["live", "paper", "shadow", "simulated"] as const;

type Perf = {
  book: string;
  result_label: string;
  live_realized_pnl: boolean;
  pnl: Record<string, { value: string | null; available: boolean; state: string }>;
};

export function PortfolioBooks({
  books,
  performance,
  transactions,
}: {
  books: { live: TaeBook; paper: TaeBook; shadow: TaeBook; simulated: TaeBook };
  performance: Record<(typeof BOOKS)[number], Perf>;
  transactions: { id: string; chain: string; tx_hash: string; block_time: string; status: string; fee_native: string | null }[];
}) {
  const [book, setBook] = useState<(typeof BOOKS)[number]>("live");
  const current = books[book];
  const perf = performance[book];
  const csv = useMemo(() => {
    const header = "id,chain,tx_hash,block_time,status,fee_native";
    const rows = transactions.map((row) => [row.id, row.chain, row.tx_hash, row.block_time, row.status, row.fee_native ?? ""].join(","));
    return [header, ...rows].join("\n");
  }, [transactions]);

  function exportCsv() {
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `mtip-${book}-ledger.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {BOOKS.map((name) => (
          <button
            key={name}
            type="button"
            className={`rounded border px-3 py-1 font-mono text-xs uppercase ${book === name ? "border-primary text-primary" : "border-border"}`}
            onClick={() => setBook(name)}
          >
            {name}
          </button>
        ))}
      </div>
      <section className="grid gap-3 lg:grid-cols-4">
        {BOOKS.map((name) => (
          <article key={name} className="rounded border border-border bg-card p-4">
            <h2 className="text-sm font-medium capitalize">{name} book</h2>
            <p className="mt-2 font-mono text-xs">{books[name].result_label}</p>
            <p className="mt-1 font-mono text-sm tabular-nums">
              {books[name].pnl.lifetime.available ? books[name].pnl.lifetime.value : books[name].pnl.lifetime.state}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">live realized {String(books[name].live_realized_pnl)}</p>
          </article>
        ))}
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Reconciliation</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          Selected book {current.book} · label {current.result_label} · capital {current.capital_state}. Cross-book leakage is rejected: live realized PnL flag is {String(current.live_realized_pnl)}.
        </p>
        <p className="mt-2 font-mono text-sm">
          Lifetime PnL {perf.pnl.lifetime?.available ? perf.pnl.lifetime.value : perf.pnl.lifetime?.state || "unavailable"} · sample{" "}
          {current.performance.sample_state}
        </p>
        <p className="mt-3 text-sm text-muted-foreground">
          No stored equity or drawdown series is exposed for this book. The figures below are the persisted PnL windows only.
        </p>
        <dl className="mt-3 grid gap-2 sm:grid-cols-3">
          {(["realized", "unrealized", "daily", "weekly", "monthly", "lifetime"] as const).map((window) => {
            const point = perf.pnl[window] ?? current.pnl[window];
            return (
              <div key={window}>
                <dt className="font-mono text-xs uppercase text-muted-foreground">{window}</dt>
                <dd className="font-mono text-sm tabular-nums">{point?.available ? point.value : point?.state || "unavailable"}</dd>
              </div>
            );
          })}
        </dl>
      </section>
      <section className="overflow-x-auto rounded border border-border bg-card">
        <div className="flex items-center justify-between px-4 pt-4">
          <h2 className="text-sm font-medium">Transaction ledger</h2>
          <button type="button" className="rounded border border-border px-2 py-1 text-xs" onClick={exportCsv}>
            Export CSV
          </button>
        </div>
        <table className="terminal-table">
          <thead>
            <tr>
              <th>Chain</th>
              <th>Hash</th>
              <th>Status</th>
              <th>Fee</th>
              <th>Time</th>
            </tr>
          </thead>
          <tbody>
            {transactions.map((row) => (
              <tr key={row.id}>
                <td>{row.chain}</td>
                <td className="font-mono text-xs">{row.tx_hash}</td>
                <td>{row.status}</td>
                <td className="num">{row.fee_native ?? "unavailable"}</td>
                <td className="num">{row.block_time}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
