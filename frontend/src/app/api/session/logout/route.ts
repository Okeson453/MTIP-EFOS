import { cookies } from "next/headers";
import { NextResponse } from "next/server";

function apiBase(): string {
  return process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export async function POST() {
  const token = (await cookies()).get("mtip_session")?.value;
  if (token) {
    await fetch(`${apiBase()}/api/v1/auth/logout`, {
      method: "POST",
      headers: { Accept: "application/json", Authorization: `Bearer ${token}` },
      cache: "no-store",
    }).catch(() => undefined);
  }
  const response = NextResponse.json({ revoked: true });
  response.cookies.set("mtip_session", "", { httpOnly: true, path: "/", maxAge: 0 });
  return response;
}
