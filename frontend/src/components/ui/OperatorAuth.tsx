"use client";

import { useSession } from "@/lib/session";

export function OperatorAuth({
  email,
  password,
  mfa,
  onEmail,
  onPassword,
  onMfa,
}: {
  email: string;
  password: string;
  mfa?: string;
  onEmail: (value: string) => void;
  onPassword: (value: string) => void;
  onMfa?: (value: string) => void;
}) {
  const { session } = useSession();
  if (session) {
    return onMfa ? (
      <label className="block text-sm">
        MFA code
        <input
          className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono"
          value={mfa ?? ""}
          onChange={(event) => onMfa(event.target.value)}
        />
      </label>
    ) : (
      <p className="text-xs text-muted-foreground">Signed in as {session.email}</p>
    );
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <label className="text-sm">
        Operator email
        <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={email} onChange={(event) => onEmail(event.target.value)} />
      </label>
      <label className="text-sm">
        Owner password
        <input type="password" className="mt-1 w-full rounded border border-input bg-background px-3 py-2" value={password} onChange={(event) => onPassword(event.target.value)} />
      </label>
      {onMfa ? (
        <label className="text-sm sm:col-span-2">
          MFA code
          <input className="mt-1 w-full rounded border border-input bg-background px-3 py-2 font-mono" value={mfa ?? ""} onChange={(event) => onMfa(event.target.value)} />
        </label>
      ) : null}
    </div>
  );
}
