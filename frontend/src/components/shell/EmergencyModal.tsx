"use client";

import { FormEvent, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { emergencyConfirmReady } from "@/lib/ui-logic";
import { useToast } from "@/components/ui/Toast";
import { ForbiddenState } from "@/components/ui/states";

export function EmergencyModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("");
  const [mfa, setMfa] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  if (!open) {
    return null;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setForbidden(false);
    if (!emergencyConfirmReady(reason)) {
      setError("Reason must be at least 3 characters.");
      return;
    }
    try {
      const active = session ?? (await signIn(email, password));
      const payload = await clientJson<{ mode: string }>("/api/v1/rme/emergency", {
        method: "POST",
        token: active.token,
        body: JSON.stringify({ reason, mfa_code: mfa || undefined }),
      });
      setMessage(`Operational mode is now ${payload.mode}.`);
      push(`Operational mode is now ${payload.mode}.`);
    } catch (caught) {
      const status = (caught as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setError(caught instanceof Error ? caught.message : "Emergency suspension failed");
      push(caught instanceof Error ? caught.message : "Emergency suspension failed", "danger");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 px-3">
      <form
        role="dialog"
        aria-modal="true"
        aria-label="Emergency suspension confirmation"
        onSubmit={onSubmit}
        className="w-full max-w-lg rounded border border-destructive/40 bg-popover p-4"
      >
        <h2 className="text-lg font-semibold">Confirm emergency suspension</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          This halts new entries through POST /api/v1/rme/emergency. Open positions follow the configured emergency policy. Paper remains the safe default after reset.
        </p>
        {!session ? (
          <div className="mt-3 grid gap-2">
            <label className="text-sm">
              Owner email
              <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={email} onChange={(event) => setEmail(event.target.value)} />
            </label>
            <label className="text-sm">
              Owner password
              <input type="password" className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} />
            </label>
          </div>
        ) : null}
        <label className="mt-3 block text-sm">
          Reason
          <input required minLength={3} className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>
        <label className="mt-3 block text-sm">
          MFA code
          <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={mfa} onChange={(event) => setMfa(event.target.value)} />
        </label>
        <div className="mt-4 flex gap-2">
          <button type="submit" className="rounded bg-destructive px-3 py-2 text-sm text-white">
            Confirm halt
          </button>
          <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={onClose}>
            Cancel
          </button>
        </div>
        {forbidden ? <ForbiddenState detail="The current role cannot trigger emergency suspension." /> : null}
        {message ? <p className="mt-3 text-sm text-warn">{message}</p> : null}
        {error ? <p className="mt-3 text-sm text-destructive">{error}</p> : null}
      </form>
    </div>
  );
}
