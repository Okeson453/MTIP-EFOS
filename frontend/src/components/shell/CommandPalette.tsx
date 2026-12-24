"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { NAV_ITEMS } from "@/lib/nav";
import { useSession } from "@/lib/session";
import { searchHits } from "@/lib/ui-logic";

type Hit = { id: string; label: string; href?: string; action?: () => void };

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const { session } = useSession();
  const [query, setQuery] = useState("");
  const [remote, setRemote] = useState<Hit[]>([]);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) {
      return;
    }
    setQuery("");
    setMessage(null);
    void Promise.all([
      clientJson<{ tokens: { address: string; chain: string; symbol: string | null }[] }>("/api/v1/mcie/scanner"),
      clientJson<{ rankings: { address: string; chain: string; label: string | null }[] }>("/api/v1/htis/rankings"),
      clientJson<{ agents: { name: string }[] }>("/api/v1/mae/status"),
      clientJson<{ clusters: { id: string; name: string }[] }>("/api/v1/wie/clusters"),
      clientJson<{ opportunities: { token_id: string; symbol: string | null; address: string }[] }>("/api/v1/mse/opportunities"),
      clientJson<{ strategies: { id: string; name: string }[] }>("/api/v1/mse/strategies"),
      clientJson<{ live: { id: string; symbol: string | null }[]; paper: { id: string; symbol: string | null }[] }>("/api/v1/positions"),
    ])
      .then(([scanner, rankings, agents, clusters, opportunities, strategies, positions]) => {
        setRemote([
          ...scanner.tokens.slice(0, 20).map((token) => ({
            id: `token-${token.address}`,
            label: `Token ${token.symbol || token.address}`,
            href: `/market/tokens/${token.chain}/${token.address}`,
          })),
          ...rankings.rankings.slice(0, 12).map((wallet) => ({
            id: `wallet-${wallet.address}`,
            label: `Wallet ${wallet.label || wallet.address}`,
            href: `/wallets/${wallet.chain}/${wallet.address}`,
          })),
          ...agents.agents.map((agent) => ({
            id: `agent-${agent.name}`,
            label: `Agent ${agent.name}`,
            href: `/agents/${agent.name}`,
          })),
          ...clusters.clusters.slice(0, 12).map((cluster) => ({
            id: `cluster-${cluster.id}`,
            label: `Cluster ${cluster.name}`,
            href: `/wallets/clusters/${cluster.id}`,
          })),
          ...opportunities.opportunities.slice(0, 12).map((row) => ({
            id: `opportunity-${row.token_id}`,
            label: `Opportunity ${row.symbol || row.address}`,
            href: `/opportunities/${row.token_id}`,
          })),
          ...strategies.strategies.map((strategy) => ({
            id: `strategy-${strategy.id}`,
            label: `Strategy ${strategy.name}`,
            href: `/strategies/${strategy.id}`,
          })),
          ...[...positions.live, ...positions.paper].slice(0, 12).map((position) => ({
            id: `position-${position.id}`,
            label: `Position ${position.symbol || position.id}`,
            href: "/portfolio",
          })),
        ]);
      })
      .catch(() => setRemote([]));
  }, [open]);

  const hits = useMemo(() => {
    const routes: Hit[] = NAV_ITEMS.map((item) => ({ id: item.href, label: item.label, href: item.href }));
    const actions: Hit[] = [
      {
        id: "mcie",
        label: "Open MCIE security — scans run in the MCIE worker",
        href: "/market/security",
      },
      {
        id: "paper",
        label: "Jump to Paper Book",
        href: "/paper-trading",
      },
      {
        id: "verify",
        label: "Verify SHA-256 Chain",
        action: () => {
          if (!session) {
            setMessage("Sign in before verifying the audit chain.");
            return;
          }
          void clientJson<{ ok: boolean }>("/api/v1/aal/audit/verify", { token: session.token })
            .then((payload) => setMessage(payload.ok ? "Audit chain intact." : "Audit chain verification failed."))
            .catch((error: Error) => setMessage(error.message));
        },
      },
    ];
    return searchHits([...actions, ...routes, ...remote], query);
  }, [query, remote, session]);

  if (!open) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 px-3 pt-24">
      <div role="dialog" aria-modal="true" aria-label="Command palette" className="w-full max-w-xl rounded border border-border bg-popover p-3 shadow-xl">
        <input
          autoFocus
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search routes, tokens, wallets, agents, clusters, opportunities, strategies, positions"
          className="w-full rounded border border-input bg-background px-3 py-2 text-sm"
        />
        <ul className="mt-2 max-h-80 overflow-y-auto">
          {hits.slice(0, 20).map((hit) => (
            <li key={hit.id}>
              <button
                type="button"
                className="w-full rounded px-3 py-2 text-left text-sm hover:bg-accent"
                onClick={() => {
                  if (hit.action) {
                    hit.action();
                    return;
                  }
                  if (hit.href) {
                    router.push(hit.href);
                    onClose();
                  }
                }}
              >
                {hit.label}
              </button>
            </li>
          ))}
        </ul>
        {message ? <p className="mt-2 text-sm text-muted-foreground">{message}</p> : null}
        <button type="button" className="mt-2 text-xs text-muted-foreground" onClick={onClose}>
          Close
        </button>
      </div>
    </div>
  );
}
