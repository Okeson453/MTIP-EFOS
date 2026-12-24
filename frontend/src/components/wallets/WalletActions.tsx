"use client";

import { useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { useToast } from "@/components/ui/Toast";
import { ForbiddenState } from "@/components/ui/states";

export function WalletActions({
  address,
  tags,
  monitored,
}: {
  address: string;
  tags: string[];
  monitored: boolean;
}) {
  const { session } = useSession();
  const { push } = useToast();
  const [tagText, setTagText] = useState(tags.join(", "));
  const [isMonitored, setIsMonitored] = useState(monitored);
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  async function run(path: string, body?: unknown) {
    if (!session) {
      setMessage("Sign in to update this wallet.");
      return;
    }
    setForbidden(false);
    try {
      await clientJson(path, {
        method: "POST",
        token: session.token,
        body: body ? JSON.stringify(body) : undefined,
      });
      setMessage("Wallet update saved.");
      push("Wallet update saved.");
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "Wallet update failed");
      push(error instanceof Error ? error.message : "Wallet update failed", "danger");
    }
  }

  return (
    <div className="space-y-3 rounded border border-border bg-card p-4">
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void run(`/api/v1/htis/wallets/${address}/reconstruct`)}>
          Queue reconstruction
        </button>
        <button
          type="button"
          className="rounded border border-border px-3 py-2 text-sm"
          onClick={() => {
            const next = !isMonitored;
            setIsMonitored(next);
            void run(`/api/v1/htis/wallets/${address}/monitor`, { monitored: next });
          }}
        >
          {isMonitored ? "Stop monitoring" : "Monitor wallet"}
        </button>
      </div>
      <label className="block text-sm">
        Tags
        <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={tagText} onChange={(event) => setTagText(event.target.value)} />
      </label>
      <button
        type="button"
        className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground"
        onClick={() =>
          void run(`/api/v1/htis/wallets/${address}/tags`, {
            tags: tagText
              .split(",")
              .map((tag) => tag.trim())
              .filter(Boolean),
          })
        }
      >
        Save tags
      </button>
      {forbidden ? <ForbiddenState detail="The current role cannot update wallet tags or monitoring." /> : null}
      {message ? <p className="text-sm text-muted-foreground">{message}</p> : null}
    </div>
  );
}
