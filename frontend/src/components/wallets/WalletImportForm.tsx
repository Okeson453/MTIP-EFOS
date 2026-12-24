"use client";

import { FormEvent, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { useToast } from "@/components/ui/Toast";
import { ForbiddenState } from "@/components/ui/states";

export function WalletImportForm() {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [addresses, setAddresses] = useState("");
  const [tags, setTags] = useState("");
  const [summary, setSummary] = useState<{ imported: { address: string }[]; rejected: { address: string; reason: string }[]; count: number } | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setForbidden(false);
    try {
      const active = session ?? (await signIn(email, password));
      const payload = await clientJson<{ imported: { address: string }[]; rejected: { address: string; reason: string }[]; count: number }>(
        "/api/v1/htis/wallets/import",
        {
          method: "POST",
          token: active.token,
          body: JSON.stringify({
            addresses: addresses
              .split(/[\s,]+/)
              .map((item) => item.trim())
              .filter(Boolean),
            tags: tags
              .split(",")
              .map((tag) => tag.trim())
              .filter(Boolean),
            monitored: true,
          }),
        },
      );
      setSummary(payload);
      push(`Imported ${payload.count} wallets. Rejected ${payload.rejected.length}.`);
    } catch (caught) {
      const status = (caught as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setError(caught instanceof Error ? caught.message : "Wallet import failed");
      push(caught instanceof Error ? caught.message : "Wallet import failed", "danger");
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-3 rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Bulk wallet import</h2>
      <p className="text-sm text-muted-foreground">POST /api/v1/htis/wallets/import accepts Solana addresses only. Invalid rows stay rejected.</p>
      <textarea
        required
        className="min-h-28 w-full rounded border border-input bg-background px-3 py-2 font-mono text-xs"
        value={addresses}
        onChange={(event) => setAddresses(event.target.value)}
        placeholder="One Solana address per line"
        aria-label="Wallet addresses"
      />
      <input className="w-full rounded border border-input bg-background px-3 py-2 text-sm" value={tags} onChange={(event) => setTags(event.target.value)} placeholder="Tags, comma separated" aria-label="Import tags" />
      {!session ? (
        <div className="grid gap-2 sm:grid-cols-2">
          <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
          <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        </div>
      ) : null}
      <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground">
        Import wallets
      </button>
      {forbidden ? <ForbiddenState detail="The current role cannot import wallets." /> : null}
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      {summary ? (
        <div className="text-sm">
          <p>Imported {summary.count}</p>
          <ul className="mt-2 space-y-1 font-mono text-xs">
            {summary.imported.map((row) => (
              <li key={row.address}>{row.address}</li>
            ))}
            {summary.rejected.map((row) => (
              <li key={row.address}>
                rejected {row.address} · {row.reason}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </form>
  );
}
