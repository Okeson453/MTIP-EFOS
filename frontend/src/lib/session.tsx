"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";

export type Session = {
  token: string;
  email: string;
  roles: string[];
};

type SessionContextValue = {
  session: Session | null;
  ready: boolean;
  signIn: (email: string, password: string) => Promise<Session>;
  signOut: () => void;
};

const SessionContext = createContext<SessionContextValue | null>(null);
const STORAGE_KEY = "mtip.session";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Session;
        setSession(parsed);
      }
    } catch {
      sessionStorage.removeItem(STORAGE_KEY);
    }
    setReady(true);
  }, []);

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      ready,
      async signIn(email: string, password: string) {
        const response = await fetch(`${apiBase()}/api/v1/auth/login`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ email, password }),
        });
        const payload = (await response.json()) as {
          access_token?: string;
          roles?: string[];
          detail?: string;
          mfa_required?: boolean;
          mfa_token?: string;
        };
        if (payload.mfa_required && payload.mfa_token) {
          const error = new Error("MFA code required") as Error & { mfaToken?: string };
          error.mfaToken = payload.mfa_token;
          throw error;
        }
        if (!response.ok || !payload.access_token) {
          throw new Error(payload.detail || "Authentication failed");
        }
        const next = { token: payload.access_token, email, roles: payload.roles ?? [] };
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        setSession(next);
        return next;
      },
      signOut() {
        const token = session?.token;
        sessionStorage.removeItem(STORAGE_KEY);
        setSession(null);
        if (token) {
          void fetch(`${apiBase()}/api/v1/auth/logout`, {
            method: "POST",
            credentials: "include",
            headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
          });
        }
      },
    }),
    [ready, session],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) {
    throw new Error("SessionProvider is required");
  }
  return value;
}
