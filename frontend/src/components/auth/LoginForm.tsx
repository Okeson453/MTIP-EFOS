"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

export function LoginForm({ mfaEnrolled }: { mfaEnrolled: boolean }) {
  const { session, signIn, signOut } = useSession();
  const router = useRouter();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [identity, setIdentity] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const next = await signIn(email, password);
      const me = await clientJson<{ email: string; roles: string[] }>("/api/v1/auth/me", { token: next.token });
      setIdentity(`${me.email} · ${me.roles.join(", ")}`);
      router.refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign-in failed");
    }
  }

  async function confirmMfa(event: FormEvent) {
    event.preventDefault();
    if (!session) {
      setError("Sign in before confirming TOTP.");
      return;
    }
    try {
      await clientJson("/api/v1/security/mfa/confirm", {
        method: "POST",
        token: session.token,
        body: JSON.stringify({ code }),
      });
      setMessage("TOTP MFA confirmed.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "MFA confirmation failed");
    }
  }

  return (
    <div className="space-y-4 rounded border border-border bg-card p-4">
      <form onSubmit={onSubmit} className="space-y-3">
        <label className="block text-sm">
          Email
          <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={email} onChange={(event) => setEmail(event.target.value)} />
        </label>
        <label className="block text-sm">
          Password
          <input type="password" className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} />
        </label>
        <button type="submit" className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground">
          Sign in
        </button>
      </form>
      {session ? (
        <div className="space-y-3">
          <p className="text-sm">{identity || session.email}</p>
          <button type="button" className="text-sm text-muted-foreground" onClick={signOut}>
            Sign out
          </button>
          <form onSubmit={confirmMfa} className="space-y-2">
            <p className="text-sm text-muted-foreground">
              TOTP MFA verification {mfaEnrolled ? "is enrolled" : "is not enrolled yet"}. Confirmation uses POST /api/v1/security/mfa/confirm.
            </p>
            <label className="block text-sm">
              TOTP code
              <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={code} onChange={(event) => setCode(event.target.value)} />
            </label>
            <button type="submit" className="rounded border border-border px-3 py-2 text-sm">
              Verify TOTP
            </button>
          </form>
        </div>
      ) : null}
      {message ? <p className="text-sm text-up">{message}</p> : null}
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
    </div>
  );
}
