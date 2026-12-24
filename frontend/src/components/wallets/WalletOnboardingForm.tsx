"use client";

import { FormEvent, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

export function WalletOnboardingForm() {
  const { session, signIn } = useSession();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [address, setAddress] = useState("");
  const [label, setLabel] = useState("");
  const [tags, setTags] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const active = session ?? (await signIn(email, password));
      const payload = await clientJson<{ address: string; reconstruction_status?: string }>("/api/v1/htis/wallets", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({
          address,
          label: label || null,
          tags: tags
            .split(",")
            .map((tag) => tag.trim())
            .filter(Boolean),
          monitored: true,
        }),
      });
      setMessage(`Queued ${payload.address}. Reconstruction status ${payload.reconstruction_status ?? "queued"}.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Wallet onboarding failed");
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-3 rounded border border-border bg-card p-4 md:grid-cols-2">
      <label className="text-sm">
        Chain
        <select className="mt-1 w-full rounded border border-input bg-background px-3 py-2" defaultValue="solana">
          <option value="solana">Solana — HTIS onboarding accepts Solana addresses</option>
        </select>
      </label>
      <label className="text-sm">
        Address
        <input required minLength={32} maxLength={44} className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={address} onChange={(event) => setAddress(event.target.value)} />
      </label>
      <label className="text-sm">
        Label
        <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={label} onChange={(event) => setLabel(event.target.value)} />
      </label>
      <label className="text-sm">
        Tags
        <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={tags} onChange={(event) => setTags(event.target.value)} placeholder="comma separated" />
      </label>
      {!session ? (
        <>
          <label className="text-sm">
            Operator email
            <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={email} onChange={(event) => setEmail(event.target.value)} />
          </label>
          <label className="text-sm">
            Password
            <input type="password" className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} />
          </label>
        </>
      ) : null}
      <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground md:col-span-2">
        Register wallet
      </button>
      {message ? <p className="text-sm text-up md:col-span-2">{message}</p> : null}
      {error ? <p className="text-sm text-destructive md:col-span-2">{error}</p> : null}
    </form>
  );
}
