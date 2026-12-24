"use client";

import { FormEvent, useEffect, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { liveActivationReady } from "@/lib/ui-logic";

type Readiness = {
  ready: boolean;
  blocked_reasons: string[];
  checks: Record<string, { ok: boolean; detail: string }>;
};

export function LiveActivationModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { session, signIn } = useSession();
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("owner live activation ceremony");
  const [confirmation, setConfirmation] = useState("");
  const [mfa, setMfa] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    void clientJson<Readiness>("/api/v1/deployment/readiness")
      .then(setReadiness)
      .catch((caught: Error) => setError(caught.message));
  }, [open]);

  if (!open) {
    return null;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const active = session ?? (await signIn(email, password));
      await clientJson("/api/v1/deployment/activate-live", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ reason, confirmation, mfa_code: mfa }),
      });
      setMessage("Live activation request completed.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Live activation blocked");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 px-3">
      <form
        role="dialog"
        aria-modal="true"
        aria-label="Owner live activation ceremony"
        onSubmit={onSubmit}
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded border border-border bg-popover p-4"
      >
        <h2 className="text-lg font-semibold">Owner live activation ceremony</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          Live mode stays blocked until every readiness gate passes. Confirmation phrase must be ACTIVATE LIVE TRADING.
        </p>
        <ol className="mt-3 space-y-1 text-sm">
          {readiness
            ? Object.entries(readiness.checks).map(([name, check]) => (
                <li key={name} className="font-mono text-xs">
                  {check.ok ? "ok" : "blocked"} · {name} · {check.detail}
                </li>
              ))
            : <li>Loading readiness gate…</li>}
        </ol>
        {!session ? (
          <div className="mt-3 grid gap-2">
            <input className="rounded border border-input bg-background px-3 py-2" value={email} onChange={(event) => setEmail(event.target.value)} aria-label="Owner email" />
            <input type="password" className="rounded border border-input bg-background px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} aria-label="Owner password" />
          </div>
        ) : null}
        <input className="mt-3 w-full rounded border border-input bg-background px-3 py-2" value={reason} onChange={(event) => setReason(event.target.value)} aria-label="Reason" />
        <input className="mt-2 w-full rounded border border-input bg-background px-3 py-2" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} placeholder="ACTIVATE LIVE TRADING" aria-label="Live confirmation phrase" />
        <input className="mt-2 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={mfa} onChange={(event) => setMfa(event.target.value)} placeholder="TOTP code" aria-label="TOTP code" />
        <div className="mt-4 flex gap-2">
          <button
            type="submit"
            disabled={!liveActivationReady({ ready: Boolean(readiness?.ready), confirmation, mfa })}
            className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground disabled:opacity-40"
          >
            Request live activation
          </button>
          <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={onClose}>
            Cancel
          </button>
        </div>
        {readiness && !readiness.ready ? (
          <p className="mt-3 text-sm text-warn">LIVE EXECUTION BLOCKED — ready: false</p>
        ) : null}
        {message ? <p className="mt-3 text-sm text-up">{message}</p> : null}
        {error ? <p className="mt-3 text-sm text-destructive">{error}</p> : null}
      </form>
    </div>
  );
}
