"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ScannerActions } from "@/components/market/ScannerActions";
import { EmptyState, StatusBadge } from "@/components/ui/states";
import { SortableTable } from "@/components/ui/SortableTable";
import type { McieReport } from "@/lib/api";
import { formatUsd, shortAddress, tokenLabel } from "@/lib/format";
import { useChainFilter } from "@/lib/chain-filter";
import { filterByChain } from "@/lib/ui-logic";

export function ScannerBoard({ tokens }: { tokens: McieReport[] }) {
  const { chain: globalChain } = useChainFilter();
  const [query, setQuery] = useState("");
  const [chain, setChain] = useState("all");
  const [verdict, setVerdict] = useState("all");
  const chains = useMemo(() => Array.from(new Set(tokens.map((token) => token.chain))).sort(), [tokens]);
  const verdicts = useMemo(() => Array.from(new Set(tokens.map((token) => token.verdict))).sort(), [tokens]);
  const scoped = filterByChain(tokens, globalChain);
  const rows = scoped.filter((token) => {
    const haystack = `${token.symbol ?? ""} ${token.name ?? ""} ${token.address}`.toLowerCase();
    return (
      (chain === "all" || token.chain === chain) &&
      (verdict === "all" || token.verdict === verdict) &&
      (!query.trim() || haystack.includes(query.trim().toLowerCase()))
    );
  });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <input
          className="min-w-48 flex-1 rounded border border-input bg-card px-3 py-2 text-sm"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Filter symbol, name, or address"
          aria-label="Filter scanner tokens"
        />
        <select className="rounded border border-border bg-card px-2 py-2 text-sm" value={chain} onChange={(event) => setChain(event.target.value)} aria-label="Filter chain">
          <option value="all">All chains</option>
          {chains.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
        <select className="rounded border border-border bg-card px-2 py-2 text-sm" value={verdict} onChange={(event) => setVerdict(event.target.value)} aria-label="Filter verdict">
          <option value="all">All verdicts</option>
          {verdicts.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </div>
      {rows.length === 0 ? (
        <EmptyState title="Live Token Scanner" detail="No scanner rows match the current filters." />
      ) : (
        <div className="rounded border border-border bg-card">
          <SortableTable
            rows={rows}
            rowKey={(token) => token.id}
            columns={[
              {
                key: "token",
                label: "Token",
                value: (token) => token.symbol || token.address,
                render: (token) => (
                  <div>
                    <Link href={`/market/tokens/${token.chain}/${token.address}`} className="text-primary">
                      {tokenLabel(token.symbol, token.name, token.address)}
                    </Link>
                    <p className="font-mono text-xs text-muted-foreground">{shortAddress(token.address)}</p>
                  </div>
                ),
              },
              { key: "chain", label: "Chain", value: (token) => token.chain },
              { key: "price", label: "Price", numeric: true, value: (token) => token.price_usd, render: (token) => formatUsd(token.price_usd) },
              { key: "volume", label: "Volume 60m", numeric: true, value: (token) => token.volume_60m_usd, render: (token) => formatUsd(token.volume_60m_usd) },
              { key: "liquidity", label: "Liquidity", numeric: true, value: (token) => token.liquidity_usd, render: (token) => formatUsd(token.liquidity_usd) },
              { key: "verdict", label: "Verdict", value: (token) => token.verdict, render: (token) => <StatusBadge label={token.verdict} /> },
              {
                key: "opportunity",
                label: "Opportunity",
                numeric: true,
                value: (token) => token.opportunity_score,
                render: (token) => (token.opportunity_status === "scored" ? token.opportunity_score : token.opportunity_status || "unscored"),
              },
              { key: "actions", label: "Actions", value: () => "", render: (token) => <ScannerActions address={token.address} chain={token.chain} /> },
            ]}
          />
        </div>
      )}
    </div>
  );
}
