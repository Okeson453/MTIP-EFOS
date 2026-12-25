import { cookies } from "next/headers";

function apiBase(): string {
  return process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

async function authHeaders(accept: string): Promise<HeadersInit> {
  const headers: Record<string, string> = { Accept: accept };
  try {
    const token = (await cookies()).get("mtip_session")?.value;
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  } catch {
    // cookies() is unavailable outside a request context.
  }
  return headers;
}

export async function fetchWithRetry(path: string, accept = "application/json"): Promise<Response> {
  let last: Response | null = null;
  const headers = await authHeaders(accept);
  for (let attempt = 0; attempt < 5; attempt += 1) {
    const response = await fetch(`${apiBase()}${path}`, {
      cache: "no-store",
      headers,
    });
    if (response.status !== 429) {
      return response;
    }
    last = response;
    await new Promise((resolve) => setTimeout(resolve, 500 * 2 ** attempt));
  }
  return last as Response;
}

export async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetchWithRetry(path, "application/json");
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function fetchText(path: string): Promise<string> {
  const response = await fetchWithRetry(path, "text/plain");
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return response.text();
}

export async function fetchJsonOrNull<T>(path: string): Promise<T | null> {
  const response = await fetchWithRetry(path, "application/json");
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return (await response.json()) as T;
}
