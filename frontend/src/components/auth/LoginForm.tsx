"use client";

import { FormEvent, useState } from "react";
import { useSearchParams } from "next/navigation";
import { clientJson } from "@/lib/client-api";
import { useSession } from "@/lib/session";

export function LoginForm({ mfaEnrolled }: { mfaEnrolled: boolean }) {
  const { session, signIn, signOut } = useSession();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("owner@localhost");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [identity, setIdentity] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function finishLogin(token: string) {
    const me = await clientJson<{ email: string; roles: string[] }>("/api/v1/auth/me", { token });
    setIdentity(`${me.email} · ${me.roles.join(", ")}`);
    const next = searchParams.get("next") || "/";
    window.location.assign(next.startsWith("/") ? next : "/");
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const next = await signIn(email, password);
      await finishLogin(next.token);
    } catch (caught) {
      const mfa = caught as Error & { mfaToken?: string };
      if (mfa.mfaToken) {
        setMfaToken(mfa.mfaToken);
        setError(null);
        setMessage("Enter the TOTP code to finish signing in.");
        return;
      }
      setError(caught instanceof Error ? caught.message : "Sign-in failed");
    }
  }

  async function onMfaLogin(event: FormEvent) {
    event.preventDefault();
    if (!mfaToken) {
      return;
    }
    setError(null);
    try {
      const response = await fetch("/api/session/mfa", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        credentials: "include",
        body: JSON.stringify({ mfa_token: mfaToken, code }),
      });
      const payload = (await response.json()) as {
        access_token?: string;
        roles?: string[];
        detail?: string;
      };
      if (!response.ok || !payload.access_token) {
        throw new Error(payload.detail || "MFA verification failed");
      }
      sessionStorage.setItem(
        "mtip.session",
        JSON.stringify({ token: payload.access_token, email, roles: payload.roles ?? [] }),
      );
      const next = searchParams.get("next") || "/";
      window.location.assign(next.startsWith("/") ? next : "/");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "MFA verification failed");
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
      {mfaToken ? (
        <form onSubmit={onMfaLogin} className="space-y-2">
          <label className="block text-sm">
            Login TOTP code
            <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={code} onChange={(event) => setCode(event.target.value)} />
          </label>
          <button type="submit" className="rounded border border-border px-3 py-2 text-sm">
            Verify login MFA
          </button>
        </form>
      ) : null}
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
