import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

const RESERVED = new Set(["new", "clusters", "watchlists", "import"]);

export function middleware(request: NextRequest) {
  const path = request.nextUrl.pathname;
  if (path !== "/login" && !request.cookies.get("mtip_session")?.value) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.searchParams.set("next", path);
    return NextResponse.redirect(url);
  }
  const match = path.match(/^\/wallets\/([^/]+)$/);
  if (!match) {
    return NextResponse.next();
  }
  const segment = decodeURIComponent(match[1]);
  if (RESERVED.has(segment)) {
    return NextResponse.next();
  }
  const url = request.nextUrl.clone();
  url.pathname = `/wallets/solana/${segment}`;
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.svg|login|api/session).*)"],
};
