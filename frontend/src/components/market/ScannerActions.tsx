"use client";

import Link from "next/link";
import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

export function ScannerActions({ address, chain }: { address: string; chain: string }) {
  const { session } = useSession();
  const [message, setMessage] = useState<string | null>(null);

  async function addWatchlist() {
    if (!session) {
      setMessage("Sign in to add a watchlist member.");
      return;
    }
    try {
      const lists = await clientJson<{ watchlists: { id: string; name: string }[] }>("/api/v1/htis/watchlists");
      let watchlistId = lists.watchlists[0]?.id;
      if (!watchlistId) {
        const created = await clientJson<{ id: string }>("/api/v1/htis/watchlists", {
          method: "POST",
          token: session.token,
          body: JSON.stringify({ name: "terminal-watchlist", description: "Created from the token scanner" }),
        });
        watchlistId = created.id;
      }
      await clientJson(`/api/v1/htis/watchlists/${watchlistId}/members`, {
        method: "POST",
        token: session.token,
        body: JSON.stringify({ address }),
      });
      setMessage("Added to watchlist.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Watchlist update failed");
    }
  }

  return (
    <div className="flex flex-col gap-1">
      <Link href={`/market/tokens/${chain}/${address}`} className="text-xs text-primary">
        Inspect
      </Link>
      <Link href="/paper-trading" className="text-xs text-primary">
        Paper book
      </Link>
      <button type="button" className="text-left text-xs text-muted-foreground" onClick={() => void addWatchlist()}>
        Watchlist
      </button>
      {message ? <span className="text-[11px] text-muted-foreground">{message}</span> : null}
    </div>
  );
}
