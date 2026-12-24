"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

export function WalletActions({ address }: { address: string }) {
  const { session } = useSession();
  const [message, setMessage] = useState<string | null>(null);

  async function reconstruct() {
    if (!session) {
      setMessage("Sign in to queue reconstruction.");
      return;
    }
    try {
      const payload = await clientJson<{ status?: string }>(`/api/v1/htis/wallets/${address}/reconstruct`, {
        method: "POST",
        token: session.token,
      });
      setMessage(`Reconstruction ${payload.status ?? "queued"}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Reconstruction failed");
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void reconstruct()}>
        Queue reconstruction
      </button>
      {message ? <p className="text-sm text-muted-foreground">{message}</p> : null}
    </div>
  );
}
