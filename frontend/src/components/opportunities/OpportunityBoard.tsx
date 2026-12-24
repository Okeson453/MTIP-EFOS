"use client";

import Link from "next/link";
import { useState } from "react";
import { EmptyState, StatusBadge } from "@/components/ui/states";
import { tokenLabel } from "@/lib/api";

type OpportunityRow = {
  token_id: string;
  address: string;
  symbol: string | null;
  name: string | null;
  verdict: string;
  opportunity_status: string;
  opportunity_score: string | null;
  opportunity_detail?: { reasons?: string[] };
};

export function OpportunityBoard({ rows }: { rows: OpportunityRow[] }) {
  const [status, setStatus] = useState("all");
  const [verdict, setVerdict] = useState("all");
  const filtered = rows.filter((row) => (status === "all" || row.opportunity_status === status) && (verdict === "all" || row.verdict === verdict));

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
        <div className="overflow-x-auto rounded border border-border bg-card">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Token</th>
                <th>MCIE gate</th>
                <th>Status</th>
                <th>Score</th>
                <th>Reasons</th>
                <th>Paper</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => (
                <tr key={row.token_id}>
                  <td>
                    <Link href={`/opportunities/${row.token_id}`} className="text-primary">
                      {tokenLabel(row.symbol, row.name, row.address)}
                    </Link>
                  </td>
                  <td>
                    <StatusBadge label={row.verdict} />
                  </td>
                  <td>{row.opportunity_status}</td>
                  <td className="num">
                    <div className="h-2 w-24 rounded bg-muted">
                      <div
                        className="h-2 rounded bg-primary"
                        style={{ width: `${Math.max(0, Math.min(100, Number(row.opportunity_score || 0)))}%` }}
                      />
                    </div>
                    <span>{row.opportunity_score ?? "blocked"}</span>
                  </td>
                  <td className="text-xs text-muted-foreground">{(row.opportunity_detail?.reasons ?? []).join(", ") || "—"}</td>
                  <td>
                    <Link href="/paper-trading" className="text-xs text-primary">
                      Route to paper
                    </Link>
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
