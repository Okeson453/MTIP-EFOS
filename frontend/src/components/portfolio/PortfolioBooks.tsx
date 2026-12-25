"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import type { TaeBook } from "@/lib/api";
import { SortableTable } from "@/components/ui/SortableTable";

const SignalChart = dynamic(() =>
  import("@/components/ui/SignalChart").then((mod) => mod.SignalChart),
);

const BOOKS = ["live", "paper", "shadow", "simulated"] as const;

type Perf = {
  book: string;
  result_label: string;
  live_realized_pnl: boolean;
  pnl: Record<string, { value: string | null; available: boolean; state: string }>;
};

type CostMetric = { value: string | null; available: boolean; state: string };

export function PortfolioBooks({
  books,
  performance,
  transactions,
  costs,
  wallets,
  positions,
  orders,
}: {
  books: { live: TaeBook; paper: TaeBook; shadow: TaeBook; simulated: TaeBook };
  performance: Record<(typeof BOOKS)[number], Perf>;
  transactions: { id: string; chain: string; tx_hash: string; block_time: string; status: string; fee_native: string | null }[];
  costs: Record<(typeof BOOKS)[number], { costs: Record<string, CostMetric>; result_label: string }>;
  wallets: { address: string; chain?: string; label?: string | null }[];
  positions: { live: { id: string; symbol: string | null; quantity: string | null; result_label: string }[]; paper: { id: string; symbol: string | null; quantity: string | null; result_label: string }[] };
  orders: { id: string; symbol: string | null; side: string; status: string; mode: string; result_label: string }[];
}) {
  const [book, setBook] = useState<(typeof BOOKS)[number]>("live");
  const current = books[book];
  const perf = performance[book];
  const bookCosts = costs[book];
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

  const pnlPoints = (["realized", "unrealized", "daily", "weekly", "monthly", "lifetime"] as const).map((window) => {
    const point = perf.pnl[window] ?? current.pnl[window];
    return {
      label: window,
      value: point?.available && point.value !== null ? Number(point.value) : null,
      state: point?.state || "unavailable",
    };
  });
  const comparisonPoints = BOOKS.map((name) => {
    const point = performance[name].pnl.lifetime ?? books[name].pnl.lifetime;
    return {
      label: name,
      value: point?.available && point.value !== null ? Number(point.value) : null,
      state: point?.state || "unavailable",
    };
  });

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
      <div className="grid gap-3 lg:grid-cols-2">
        <SignalChart title={`${book} PnL windows`} points={pnlPoints} />
        <SignalChart title="Book lifetime comparison" points={comparisonPoints} color="var(--chart-2)" />
      </div>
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
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Book costs</h2>
        <p className="mt-1 text-xs text-muted-foreground">GET /api/v1/tae/costs · {bookCosts.result_label}</p>
        <dl className="mt-3 grid gap-2 sm:grid-cols-3">
          {Object.entries(bookCosts.costs).map(([key, metric]) => (
            <div key={key}>
              <dt className="font-mono text-xs uppercase text-muted-foreground">{key}</dt>
              <dd className="font-mono text-sm">{metric.available ? metric.value : metric.state}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="rounded border border-border bg-card">
        <h2 className="px-4 pt-4 text-sm font-medium">Ledger wallets</h2>
        <SortableTable
          rows={wallets}
          rowKey={(row) => `${row.chain ?? "unknown"}-${row.address}`}
          empty="No ledger wallets are recorded."
          columns={[
            { key: "chain", label: "Chain", value: (row) => row.chain ?? "unavailable" },
            { key: "address", label: "Address", value: (row) => row.address },
            { key: "label", label: "Label", value: (row) => row.label ?? "unlabelled" },
          ]}
        />
      </section>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Ledger positions</h2>
        <p className="mt-2 text-sm text-muted-foreground">Live {positions.live.length} · paper {positions.paper.length}. Paper positions stay labelled paper.</p>
        <ul className="mt-2 space-y-1 font-mono text-xs">
          {[...positions.live, ...positions.paper].map((row) => (
            <li key={row.id}>
              {row.symbol || "unlabelled"} · {row.quantity ?? "unavailable"} · {row.result_label}
            </li>
          ))}
        </ul>
      </section>
      <section className="rounded border border-border bg-card">
        <h2 className="px-4 pt-4 text-sm font-medium">Ledger orders</h2>
        <SortableTable
          rows={orders}
          rowKey={(row) => row.id}
          empty="No ledger orders are recorded."
          columns={[
            { key: "symbol", label: "Symbol", value: (row) => row.symbol },
            { key: "side", label: "Side", value: (row) => row.side },
            { key: "status", label: "Status", value: (row) => row.status },
            { key: "mode", label: "Mode", value: (row) => row.mode },
            { key: "label", label: "Label", value: (row) => row.result_label },
          ]}
        />
      </section>
      <section className="rounded border border-border bg-card">
        <div className="flex items-center justify-between px-4 pt-4">
          <h2 className="text-sm font-medium">Transaction ledger</h2>
          <button type="button" className="rounded border border-border px-2 py-1 text-xs" onClick={exportCsv}>
            Export CSV
          </button>
        </div>
        <SortableTable
          rows={transactions}
          rowKey={(row) => row.id}
          empty="No transactions are recorded."
          columns={[
            { key: "chain", label: "Chain", value: (row) => row.chain },
            { key: "hash", label: "Hash", value: (row) => row.tx_hash },
            { key: "status", label: "Status", value: (row) => row.status },
            { key: "fee", label: "Fee", numeric: true, value: (row) => row.fee_native },
            { key: "time", label: "Time", numeric: true, value: (row) => row.block_time },
          ]}
        />
      </section>
    </div>
  );
}
