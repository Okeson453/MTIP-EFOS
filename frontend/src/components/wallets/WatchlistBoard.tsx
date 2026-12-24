"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { useToast } from "@/components/ui/Toast";
import { ForbiddenState } from "@/components/ui/states";

export function WatchlistBoard({
  watchlists,
}: {
  watchlists: { id: string; name: string; description: string | null; wallets: string[] }[];
}) {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [rows, setRows] = useState(watchlists);
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [selected, setSelected] = useState(watchlists[0]?.id ?? "");
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  async function token() {
    return session ?? (await signIn(email, password));
  }

  async function createList(event: FormEvent) {
    event.preventDefault();
    try {
      const active = await token();
      const created = await clientJson<{ id: string; name: string; description: string | null }>("/api/v1/htis/watchlists", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ name, description: "Created from the watchlists view" }),
      });
      setRows((current) => [...current, { ...created, wallets: [] }]);
      setSelected(created.id);
      push(`Created watchlist ${created.name}.`);
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "Watchlist create failed");
    }
  }

  async function addMember(event: FormEvent) {
    event.preventDefault();
    try {
      const active = await token();
      await clientJson(`/api/v1/htis/watchlists/${selected}/members`, {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ address }),
      });
      setRows((current) => current.map((row) => (row.id === selected ? { ...row, wallets: [...row.wallets, address] } : row)));
      push("Watchlist member added.");
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "Watchlist member failed");
    }
  }

  return (
    <div className="space-y-4">
      {!session ? (
        <div className="grid gap-2 sm:grid-cols-2">
          <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Operator email" />
          <input type="password" className="rounded border border-input bg-background px-3 py-2 text-sm" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
        </div>
      ) : null}
      <form onSubmit={createList} className="flex flex-wrap gap-2">
        <input className="rounded border border-input bg-background px-3 py-2 text-sm" value={name} onChange={(event) => setName(event.target.value)} placeholder="New watchlist name" aria-label="Watchlist name" />
        <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground">
          Create watchlist
        </button>
      </form>
      <form onSubmit={addMember} className="flex flex-wrap gap-2">
        <select className="rounded border border-border bg-card px-2 py-2 text-sm" value={selected} onChange={(event) => setSelected(event.target.value)} aria-label="Watchlist">
          {rows.map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}
            </option>
          ))}
        </select>
        <input className="min-w-64 flex-1 rounded border border-input bg-background px-3 py-2 font-mono text-xs" value={address} onChange={(event) => setAddress(event.target.value)} placeholder="Solana address" aria-label="Watchlist member address" />
        <button type="submit" className="rounded border border-border px-3 py-2 text-sm">
          Add member
        </button>
      </form>
      {rows.map((row) => (
        <section key={row.id} className="rounded border border-border bg-card p-4">
          <h2 className="text-sm font-medium">{row.name}</h2>
          <p className="text-xs text-muted-foreground">{row.description || "No description"}</p>
          <ul className="mt-2 space-y-1 font-mono text-xs">
            {row.wallets.map((wallet) => (
              <li key={wallet}>
                <Link href={`/wallets/solana/${wallet}`} className="text-primary">
                  {wallet}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {forbidden ? <ForbiddenState detail="The current role cannot create watchlists or add members." /> : null}
      {message ? <p className="text-sm text-destructive">{message}</p> : null}
    </div>
  );
}
