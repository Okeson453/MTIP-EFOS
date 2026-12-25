"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { EmptyState, StatusBadge } from "@/components/ui/states";
import { SortableTable } from "@/components/ui/SortableTable";
import type { McieLaunch } from "@/lib/api";
import { shortAddress, tokenLabel } from "@/lib/format";
import { useChainFilter } from "@/lib/chain-filter";
import { filterByChain } from "@/lib/ui-logic";

export function LaunchesBoard({ launches }: { launches: McieLaunch[] }) {
  const { chain } = useChainFilter();
  const [source, setSource] = useState("all");
  const [verdict, setVerdict] = useState("all");
  const sources = useMemo(() => Array.from(new Set(launches.map((launch) => launch.launchpad))).sort(), [launches]);
  const rows = filterByChain(launches, chain).filter(
    (launch) => (source === "all" || launch.launchpad === source) && (verdict === "all" || (launch.verdict ?? "pending") === verdict),
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <button type="button" className={`rounded border px-2 py-1 text-xs ${source === "all" ? "border-primary text-primary" : "border-border"}`} onClick={() => setSource("all")}>
          All sources
        </button>
        {sources.map((item) => (
          <button
            key={item}
            type="button"
            className={`rounded border px-2 py-1 text-xs ${source === item ? "border-primary text-primary" : "border-border"}`}
            onClick={() => setSource(item)}
          >
            {item}
          </button>
        ))}
        <select className="rounded border border-border bg-card px-2 py-1 text-xs" value={verdict} onChange={(event) => setVerdict(event.target.value)} aria-label="Filter MCIE verdict">
          <option value="all">All MCIE verdicts</option>
          <option value="pass">pass</option>
          <option value="quarantine">quarantine</option>
          <option value="reject">reject</option>
          <option value="pending">pending</option>
        </select>
      </div>
      {rows.length === 0 ? (
        <EmptyState title="New Token Launches" detail="No launch rows match the current filters." />
      ) : (
        <div className="rounded border border-border bg-card">
          <SortableTable
            rows={rows}
            rowKey={(launch) => launch.id}
            columns={[
              {
                key: "token",
                label: "Token",
                value: (launch) => launch.symbol || launch.token_address,
                render: (launch) => (
                  <Link href={`/market/tokens/${launch.chain}/${launch.token_address}`} className="text-primary">
                    {tokenLabel(launch.symbol, launch.name, launch.token_address)}
                  </Link>
                ),
              },
              { key: "source", label: "Source", value: (launch) => launch.launchpad, render: (launch) => <StatusBadge label={launch.launchpad} /> },
              {
                key: "deployer",
                label: "Deployer",
                value: (launch) => launch.deployer,
                render: (launch) =>
                  launch.deployer ? (
                    <Link href={`/wallets/${launch.chain}/${launch.deployer}`} className="font-mono text-xs">
                      {shortAddress(launch.deployer)}
                    </Link>
                  ) : (
                    "unavailable"
                  ),
              },
              { key: "migration", label: "Migration", value: (launch) => launch.migration?.status ?? "unverified" },
              { key: "mcie", label: "MCIE", value: (launch) => launch.verdict ?? "pending", render: (launch) => <StatusBadge label={launch.verdict ?? "pending"} /> },
              { key: "launched", label: "Launched", numeric: true, value: (launch) => launch.launched_at },
            ]}
          />
        </div>
      )}
    </div>
  );
}
