"use client";

import Link from "next/link";
import { useState } from "react";
import { EmptyState, StatusBadge } from "@/components/ui/states";
import { formatUsd, shortAddress, type HtisWallet } from "@/lib/api";

export function WalletBoard({ rows }: { rows: HtisWallet[] }) {
  const [query, setQuery] = useState("");
  const [completeness, setCompleteness] = useState("all");
  const filtered = rows.filter((wallet) => {
    const haystack = `${wallet.label ?? ""} ${wallet.address} ${(wallet.classifications || []).join(" ")}`.toLowerCase();
    const complete = wallet.data_complete ? "complete" : "incomplete";
    return (completeness === "all" || complete === completeness) && (!query.trim() || haystack.includes(query.trim().toLowerCase()));
  });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <input
          className="min-w-48 flex-1 rounded border border-input bg-card px-3 py-2 text-sm"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Filter wallet, label, or classification"
          aria-label="Filter wallets"
        />
        <select
          className="rounded border border-border bg-card px-2 py-2 text-sm"
          value={completeness}
          onChange={(event) => setCompleteness(event.target.value)}
          aria-label="Filter completeness"
        >
          <option value="all">All completeness</option>
          <option value="complete">complete</option>
          <option value="incomplete">incomplete</option>
        </select>
      </div>
      {filtered.length === 0 ? (
        <EmptyState title="Trader rankings" detail="No ranked wallets match the current filters." />
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Rank</th>
                <th>Wallet</th>
                <th>Completeness</th>
                <th className="num">Realized PnL</th>
                <th className="num">Win rate</th>
                <th>Classifications</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((wallet) => (
                <tr key={wallet.id}>
                  <td className="num">{wallet.rank ?? "—"}</td>
                  <td>
                    <Link href={`/wallets/${wallet.chain}/${wallet.address}`} className="font-mono text-xs text-primary">
                      {shortAddress(wallet.address)}
                    </Link>
                  </td>
                  <td>
                    <StatusBadge label={wallet.data_complete ? "complete" : "incomplete"} />
                  </td>
                  <td className="num">{formatUsd(wallet.performance?.realized_pnl_usd)}</td>
                  <td className="num">{wallet.performance?.win_rate ?? "unavailable"}</td>
                  <td>{(wallet.classifications || []).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
