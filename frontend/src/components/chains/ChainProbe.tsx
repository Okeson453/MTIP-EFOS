"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";

export function ChainProbe({ chains }: { chains: string[] }) {
  const [message, setMessage] = useState<string | null>(null);

  async function probe() {
    try {
      const [analytics, rpc] = await Promise.all([
        clientJson<{ chains: { slug: string; rpc_ok: boolean; adapter_status: string }[] }>("/api/v1/chains/analytics"),
        clientJson<{ chains: Record<string, { endpoints: number; primary_configured: boolean }> }>("/api/v1/deployment/rpc"),
      ]);
      setMessage(
        analytics.chains
          .map((chain) => `${chain.slug}: ${chain.adapter_status}, rpc ${chain.rpc_ok ? "ok" : "down"}, endpoints ${rpc.chains[chain.slug]?.endpoints ?? 0}`)
          .join(" · "),
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Probe failed");
    }
  }

  return (
    <section className="rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Test probe</h2>
      <p className="mt-2 text-sm text-muted-foreground">
        Probe re-reads chain analytics and RPC status for {chains.length} chains. It does not invent a separate probe endpoint.
      </p>
      <button type="button" className="mt-3 rounded border border-border px-3 py-2 text-sm" onClick={() => void probe()}>
        Test probe
      </button>
      {message ? <p className="mt-2 font-mono text-xs text-muted-foreground">{message}</p> : null}
    </section>
  );
}
