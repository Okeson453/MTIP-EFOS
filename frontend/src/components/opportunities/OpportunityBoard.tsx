"use client";

import Link from "next/link";
import { useState } from "react";
import { EmptyState, StatusBadge } from "@/components/ui/states";
import { SortableTable } from "@/components/ui/SortableTable";
import { tokenLabel } from "@/lib/format";
import { useChainFilter } from "@/lib/chain-filter";
import { filterByChain } from "@/lib/ui-logic";

type OpportunityRow = {
  token_id: string;
  chain: string;
  address: string;
  symbol: string | null;
  name: string | null;
  verdict: string;
  opportunity_status: string;
  opportunity_score: string | null;
  opportunity_detail?: { reasons?: string[] };
};

export function OpportunityBoard({ rows }: { rows: OpportunityRow[] }) {
  const { chain } = useChainFilter();
  const [status, setStatus] = useState("all");
  const [verdict, setVerdict] = useState("all");
  const filtered = filterByChain(rows, chain).filter(
    (row) => (status === "all" || row.opportunity_status === status) && (verdict === "all" || row.verdict === verdict),
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <select className="rounded border border-border bg-card px-2 py-2 text-sm" value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Filter opportunity status">
          <option value="all">All statuses</option>
          <option value="scored">scored</option>
          <option value="blocked">blocked</option>
        </select>
        <select className="rounded border border-border bg-card px-2 py-2 text-sm" value={verdict} onChange={(event) => setVerdict(event.target.value)} aria-label="Filter MCIE gate">
          <option value="all">All MCIE gates</option>
          <option value="pass">pass</option>
          <option value="quarantine">quarantine</option>
          <option value="reject">reject</option>
        </select>
      </div>
      {filtered.length === 0 ? (
        <EmptyState title="Opportunities" detail="No opportunity rows match the current filters." />
      ) : (
        <div className="rounded border border-border bg-card">
          <SortableTable
            rows={filtered}
            rowKey={(row) => row.token_id}
            columns={[
              {
                key: "token",
                label: "Token",
                value: (row) => row.symbol || row.address,
                render: (row) => (
                  <Link href={`/opportunities/${row.token_id}`} className="text-primary">
                    {tokenLabel(row.symbol, row.name, row.address)}
                  </Link>
                ),
              },
              { key: "gate", label: "MCIE gate", value: (row) => row.verdict, render: (row) => <StatusBadge label={row.verdict} /> },
              { key: "status", label: "Status", value: (row) => row.opportunity_status },
              {
                key: "score",
                label: "Score",
                numeric: true,
                value: (row) => row.opportunity_score,
                render: (row) => (
                  <div>
                    <div className="h-2 w-24 rounded bg-muted">
                      <div className="h-2 rounded bg-primary" style={{ width: `${Math.max(0, Math.min(100, Number(row.opportunity_score || 0)))}%` }} />
                    </div>
                    <span>{row.opportunity_score ?? "blocked"}</span>
                  </div>
                ),
              },
              { key: "reasons", label: "Reasons", value: (row) => (row.opportunity_detail?.reasons ?? []).join(", ") },
              {
                key: "paper",
                label: "Paper",
                value: () => "paper",
                render: () => (
                  <Link href="/paper-trading" className="text-xs text-primary">
                    Route to paper
                  </Link>
                ),
              },
            ]}
          />
        </div>
      )}
    </div>
  );
}
