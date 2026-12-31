import { NextResponse } from "next/server";

function apiBase(): string {
  return process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export async function POST(request: Request) {
  const body = await request.text();
  const upstream = await fetch(`${apiBase()}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body,
    cache: "no-store",
  });
  const payload = (await upstream.json()) as {
    access_token?: string;
    mfa_required?: boolean;
    detail?: string;
  };
  const response = NextResponse.json(payload, { status: upstream.status });
  if (upstream.ok && payload.access_token) {
    response.cookies.set("mtip_session", payload.access_token, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: 3600,
    });
  }
  return response;
}
