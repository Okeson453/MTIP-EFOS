"use client";

import { FormEvent, useState } from "react";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";
import { ForbiddenState } from "@/components/ui/states";

const MODES = ["direct", "intelligent", "consensus"] as const;

export function CopyConfigForm({
  mode,
  enabled,
}: {
  mode: string;
  enabled: boolean;
}) {
  const { session } = useSession();
  const [nextMode, setNextMode] = useState(mode || "intelligent");
  const [nextEnabled, setNextEnabled] = useState(enabled);
  const [message, setMessage] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setForbidden(false);
    if (!session) {
      setMessage("Sign in before changing copy-trading configuration.");
      return;
    }
    try {
      const payload = await clientJson<{ config: { mode: string; enabled: boolean } }>("/api/v1/copytrade/config", {
        method: "POST",
        token: session.token,
        body: JSON.stringify({ mode: nextMode, enabled: nextEnabled }),
      });
      setMessage(`Saved mode ${payload.config.mode}. Live copy execution stays blocked.`);
    } catch (error) {
      const status = (error as Error & { status?: number }).status;
      if (status === 403) {
        setForbidden(true);
      }
      setMessage(error instanceof Error ? error.message : "Configuration update failed");
    }
  }

  return (
    <section className="rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">Copy mode</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Intelligent Copy is the default. The backend validates and authorizes every change. Live copy execution remains blocked.
      </p>
      {forbidden ? <ForbiddenState detail="This role cannot change copy-trading configuration." /> : null}
      <form className="mt-3 flex flex-wrap items-end gap-3" onSubmit={onSubmit}>
        <label className="text-sm">
          Mode
          <select
            className="mt-1 block rounded border border-border bg-background px-2 py-1"
            value={nextMode}
            onChange={(event) => setNextMode(event.target.value)}
          >
            {MODES.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={nextEnabled} onChange={(event) => setNextEnabled(event.target.checked)} />
          Enabled
        </label>
        <button type="submit" className="rounded border border-border px-3 py-1.5 text-sm">
          Save configuration
        </button>
      </form>
      {message ? <p className="mt-2 text-sm text-muted-foreground">{message}</p> : null}
    </section>
  );
}
