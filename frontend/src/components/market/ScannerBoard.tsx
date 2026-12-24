"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ScannerActions } from "@/components/market/ScannerActions";
import { EmptyState, StatusBadge } from "@/components/ui/states";
import { formatUsd, shortAddress, tokenLabel, type McieReport } from "@/lib/api";

export function ScannerBoard({ tokens }: { tokens: McieReport[] }) {
  const [query, setQuery] = useState("");
  const [chain, setChain] = useState("all");
  const [verdict, setVerdict] = useState("all");
  const chains = useMemo(() => Array.from(new Set(tokens.map((token) => token.chain))).sort(), [tokens]);
  const verdicts = useMemo(() => Array.from(new Set(tokens.map((token) => token.verdict))).sort(), [tokens]);
  const rows = tokens.filter((token) => {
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
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Token</th>
                <th>Chain</th>
                <th className="num">Price</th>
                <th className="num">Volume 60m</th>
                <th className="num">Liquidity</th>
                <th>Verdict</th>
                <th>Opportunity</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((token) => (
                <tr key={token.id}>
                  <td>
                    <Link href={`/market/tokens/${token.chain}/${token.address}`} className="text-primary">
                      {tokenLabel(token.symbol, token.name, token.address)}
                    </Link>
                    <p className="font-mono text-xs text-muted-foreground">{shortAddress(token.address)}</p>
                  </td>
                  <td>{token.chain}</td>
                  <td className="num">{formatUsd(token.price_usd)}</td>
                  <td className="num">{formatUsd(token.volume_60m_usd)}</td>
                  <td className="num">{formatUsd(token.liquidity_usd)}</td>
                  <td>
                    <StatusBadge label={token.verdict} />
                  </td>
                  <td className="num">{token.opportunity_status === "scored" ? token.opportunity_score : token.opportunity_status || "unscored"}</td>
                  <td>
                    <ScannerActions address={token.address} chain={token.chain} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
