import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

const RESERVED = new Set(["new", "clusters", "watchlists", "import"]);

export function middleware(request: NextRequest) {
  const match = request.nextUrl.pathname.match(/^\/wallets\/([^/]+)$/);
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
  matcher: ["/wallets/:address"],
};
