"use client";

import Link from "next/link";
import { SortableTable } from "@/components/ui/SortableTable";
import type { TokenRow } from "@/lib/api";
import { formatUsd, shortAddress, tokenLabel } from "@/lib/format";
import { useChainFilter } from "@/lib/chain-filter";
import { filterByChain } from "@/lib/ui-logic";

export function DirectoryBoard({ tokens }: { tokens: TokenRow[] }) {
  const { chain } = useChainFilter();
  const rows = filterByChain(tokens, chain);
  return (
    <div className="rounded border border-border bg-card">
      <SortableTable
        rows={rows}
        rowKey={(token) => token.id}
        empty="No tokens match the selected chain."
        columns={[
          {
            key: "token",
            label: "Token",
            value: (token) => token.symbol || token.address,
            render: (token) => (
              <Link href={`/market/tokens/${token.chain}/${token.address}`} className="text-primary">
                {tokenLabel(token.symbol, token.name, token.address)}
              </Link>
            ),
          },
          { key: "chain", label: "Chain", value: (token) => token.chain },
          { key: "address", label: "Address", value: (token) => token.address, render: (token) => <span className="font-mono text-xs">{shortAddress(token.address)}</span> },
          { key: "price", label: "Price", numeric: true, value: (token) => token.price_usd, render: (token) => formatUsd(token.price_usd) },
          { key: "liquidity", label: "Liquidity", numeric: true, value: (token) => token.liquidity_usd, render: (token) => formatUsd(token.liquidity_usd) },
        ]}
      />
    </div>
  );
}
