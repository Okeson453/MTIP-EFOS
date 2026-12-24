"use client";

import { FormEvent, useEffect, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { OperatorAuth } from "@/components/ui/OperatorAuth";
import { EmergencyModal } from "@/components/shell/EmergencyModal";
import { ForbiddenState } from "@/components/ui/states";
import { useToast } from "@/components/ui/Toast";

export function RiskConsole({ mode, limits }: { mode: string; limits: Record<string, string | number | null> }) {
  const { session, signIn } = useSession();
  const { push } = useToast();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("operator risk console action");
  const [mfa, setMfa] = useState("");
  const [draft, setDraft] = useState(limits);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [emergencyOpen, setEmergencyOpen] = useState(false);
  const [authorizations, setAuthorizations] = useState<{ id: string; status: string; proposal_id: string }[]>([]);

  useEffect(() => {
    if (!session) {
      return;
    }
    void clientJson<{ authorizations: { id: string; status: string; proposal_id: string }[] }>("/api/v1/rme/authorizations", {
      token: session.token,
    })
      .then((payload) => setAuthorizations(payload.authorizations))
      .catch((caught: Error & { status?: number }) => {
        if (caught.status === 403) {
          setForbidden(true);
        }
        setError(caught.message);
      });
  }, [session]);

  async function token() {
    return session ?? (await signIn(email, password));
  }

  async function postMode(path: string) {
    setError(null);
    setForbidden(false);
    try {
      const active = await token();
      const payload = await clientJson<{ mode: string }>(path, {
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
      setError(caught instanceof Error ? caught.message : "Mode change failed");
    }
  }

  async function saveLimits(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setForbidden(false);
    try {
      const active = await token();
      const body: Record<string, unknown> = { mfa_code: mfa || undefined };
      for (const [key, value] of Object.entries(draft)) {
        if (value !== null && value !== "") {
          body[key] = key === "max_slippage_bps" || key === "max_concurrent_positions" || key === "order_failure_timeout_seconds" ? Number(value) : String(value);
        }
      }
      await clientJson("/api/v1/rme/config", {
        method: "PUT",
        token: active.token,
        body: JSON.stringify(body),
      });
      setMessage("Hard risk limits updated.");
      push("Hard risk limits updated.");
    } catch (caught) {
      const status = (caught as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setError(caught instanceof Error ? caught.message : "Risk config update failed");
    }
  }

  return (
    <div className="space-y-4">
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Operational mode</h2>
        <p className="mt-1 text-sm text-muted-foreground">Current mode {mode}. Live activation uses the owner ceremony and stays fail-closed while readiness is false.</p>
        <div className="mt-3">
          <OperatorAuth email={email} password={password} mfa={mfa} onEmail={setEmail} onPassword={setPassword} onMfa={setMfa} />
        </div>
        <label className="mt-3 block text-sm">
          Reason
          <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="rounded bg-destructive px-3 py-2 text-sm text-white" onClick={() => setEmergencyOpen(true)}>
            Trigger emergency suspension
          </button>
          <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void postMode("/api/v1/rme/emergency/reset")}>
            Reset emergency suspension
          </button>
          <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => void postMode("/api/v1/rme/mode/paper")}>
            Return to paper mode
          </button>
        </div>
      </section>
      <form onSubmit={saveLimits} className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Hard risk limits</h2>
        <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(draft).map(([key, value]) => (
            <label key={key} className="text-xs">
              {key}
              <input
                className="mt-1 w-full rounded border border-input bg-background px-2 py-1 font-mono"
                value={value ?? ""}
                onChange={(event) => setDraft((current) => ({ ...current, [key]: event.target.value }))}
              />
            </label>
          ))}
        </div>
        <button type="submit" className="mt-3 rounded bg-primary px-3 py-2 text-sm text-primary-foreground">
          Save risk limits
        </button>
      </form>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Recent authorization decisions</h2>
        {!session ? (
          <p className="mt-2 text-sm text-muted-foreground">Sign in to load GET /api/v1/rme/authorizations.</p>
        ) : authorizations.length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">No authorization decisions are recorded.</p>
        ) : (
          <ul className="mt-3 space-y-2 font-mono text-xs">
            {authorizations.map((row) => (
              <li key={row.id}>
                {row.status} · {row.proposal_id}
              </li>
            ))}
          </ul>
        )}
      </section>
      {forbidden ? <ForbiddenState detail="The current role cannot change risk mode, limits, or authorizations." /> : null}
      {message ? <p className="text-sm text-warn">{message}</p> : null}
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      <EmergencyModal open={emergencyOpen} onClose={() => setEmergencyOpen(false)} />
    </div>
  );
}
