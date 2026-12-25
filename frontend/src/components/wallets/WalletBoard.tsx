"use client";

import Link from "next/link";
import { useState } from "react";
import { EmptyState, StatusBadge } from "@/components/ui/states";
import { SortableTable } from "@/components/ui/SortableTable";
import type { HtisWallet } from "@/lib/api";
import { formatUsd, shortAddress } from "@/lib/format";
import { useChainFilter } from "@/lib/chain-filter";
import { filterByChain } from "@/lib/ui-logic";

export function WalletBoard({ rows }: { rows: HtisWallet[] }) {
  const { chain } = useChainFilter();
  const [query, setQuery] = useState("");
  const [completeness, setCompleteness] = useState("all");
  const filtered = filterByChain(rows, chain).filter((wallet) => {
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
        <div className="rounded border border-border bg-card">
          <SortableTable
            rows={filtered}
            rowKey={(wallet) => wallet.id}
            columns={[
              { key: "rank", label: "Rank", numeric: true, value: (wallet) => wallet.rank ?? null },
              {
                key: "wallet",
                label: "Wallet",
                value: (wallet) => wallet.address,
                render: (wallet) => (
                  <Link href={`/wallets/${wallet.chain}/${wallet.address}`} className="font-mono text-xs text-primary">
                    {shortAddress(wallet.address)}
                  </Link>
                ),
              },
              {
                key: "completeness",
                label: "Completeness",
                value: (wallet) => (wallet.data_complete ? "complete" : "incomplete"),
                render: (wallet) => <StatusBadge label={wallet.data_complete ? "complete" : "incomplete"} />,
              },
              {
                key: "pnl",
                label: "Realized PnL",
                numeric: true,
                value: (wallet) => wallet.performance?.realized_pnl_usd,
                render: (wallet) => formatUsd(wallet.performance?.realized_pnl_usd),
              },
              { key: "win", label: "Win rate", numeric: true, value: (wallet) => wallet.performance?.win_rate },
              { key: "classifications", label: "Classifications", value: (wallet) => (wallet.classifications || []).join(", ") },
            ]}
          />
        </div>
      )}
    </div>
  );
}
