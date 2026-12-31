export function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function sessionToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = sessionStorage.getItem("mtip.session");
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as { token?: string };
    return parsed.token || null;
  } catch {
    return null;
  }
}

export function wsUrl(path: string): string {
  const base = apiBase();
  if (base.startsWith("https://")) {
    return `${base.replace("https://", "wss://")}${path}`;
  }
  return `${base.replace("http://", "ws://")}${path}`;
}

export function wsProtocols(token?: string | null): string[] | undefined {
  const resolved = token === undefined ? sessionToken() : token;
  return resolved ? ["mtip-bearer", resolved] : undefined;
}

export async function clientJson<T>(
  path: string,
  init: RequestInit & { token?: string | null } = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = init.token === undefined ? sessionToken() : init.token;
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(`${apiBase()}${path}`, {
    ...init,
    headers,
    credentials: "include",
    cache: "no-store",
  });
  const payload = (await response.json().catch(() => ({}))) as T & {
    detail?: string | { message?: string; blocked_reasons?: string[] };
  };
  if (!response.ok) {
    const detail = payload.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.blocked_reasons?.join(", ") || detail?.message || `${path} failed with ${response.status}`;
    const error = new Error(message) as Error & { status: number };
    error.status = response.status;
    throw error;
  }
  return payload;
}
