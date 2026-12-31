export type SortDirection = "asc" | "desc";

export function filterByChain<T extends { chain?: string | null }>(rows: T[], chain: string): T[] {
  if (!chain || chain === "all") {
    return rows;
  }
  return rows.filter((row) => row.chain === chain);
}

export function sortRows<T>(rows: T[], key: keyof T | string, direction: SortDirection): T[] {
  const copy = [...rows];
  copy.sort((left, right) => {
    const a = (left as Record<string, unknown>)[key as string];
    const b = (right as Record<string, unknown>)[key as string];
    const leftNumber = Number(a);
    const rightNumber = Number(b);
    let result = 0;
    if (a == null && b == null) {
      result = 0;
    } else if (a == null) {
      result = 1;
    } else if (b == null) {
      result = -1;
    } else if (Number.isFinite(leftNumber) && Number.isFinite(rightNumber) && String(a).trim() !== "" && String(b).trim() !== "") {
      result = leftNumber - rightNumber;
    } else {
      result = String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
    }
    return direction === "asc" ? result : -result;
  });
  return copy;
}

export function paginate<T>(rows: T[], page: number, pageSize: number): { rows: T[]; page: number; pages: number; total: number } {
  const size = Math.max(1, pageSize);
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const current = Math.min(Math.max(1, page), pages);
  const start = (current - 1) * size;
  return { rows: rows.slice(start, start + size), page: current, pages, total: rows.length };
}

export function searchHits<T extends { label: string }>(hits: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) {
    return hits;
  }
  return hits.filter((hit) => hit.label.toLowerCase().includes(needle));
}

export function emergencyConfirmReady(reason: string): boolean {
  return reason.trim().length >= 3;
}

export function liveActivationReady(input: {
  ready: boolean;
  confirmation: string;
  mfa: string;
}): boolean {
  return input.ready && input.confirmation.trim() === "ACTIVATE LIVE TRADING" && input.mfa.trim().length >= 6;
}

export function liveBroadcastAllowed(ready: boolean, proposalId: string | null | undefined): boolean {
  return ready && Boolean(proposalId);
}

export function apiErrorMessage(status: number, detail: unknown, path: string): string {
  if (typeof detail === "string" && detail) {
    return detail;
  }
  if (detail && typeof detail === "object") {
    const record = detail as { message?: string; blocked_reasons?: string[] };
    if (record.blocked_reasons?.length) {
      return record.blocked_reasons.join(", ");
    }
    if (record.message) {
      return record.message;
    }
  }
  return `${path} failed with ${status}`;
}

export function isForbidden(status: number | undefined): boolean {
  return status === 403;
}

export function holderSharePct(share: string | number | null | undefined): number | null {
  const value = Number(share);
  if (!Number.isFinite(value)) {
    return null;
  }
  return value <= 1 ? value * 100 : value;
}

export function numericChartPoints(
  value: unknown,
  prefix = "",
): { label: string; value: number | null; state?: string }[] {
  if (value == null) {
    return prefix ? [{ label: prefix, value: null, state: "unavailable" }] : [];
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    return [{ label: prefix || "value", value }];
  }
  if (typeof value === "string" && value.trim() !== "" && Number.isFinite(Number(value))) {
    return [{ label: prefix || "value", value: Number(value) }];
  }
  if (Array.isArray(value)) {
    return value.flatMap((item, index) => numericChartPoints(item, prefix ? `${prefix}.${index}` : String(index)));
  }
  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>).flatMap(([key, item]) =>
      numericChartPoints(item, prefix ? `${prefix}.${key}` : key),
    );
  }
  return [];
}

const STATIC_ROUTES = new Set([
  "/",
  "/alerts",
  "/market/scanner",
  "/market/directory",
  "/market/launches",
  "/market/specialists",
  "/market/pumpfun",
  "/market/whales",
  "/market/narratives",
  "/market/predictive",
  "/market/adversarial",
  "/market/security",
  "/market/pairs",
  "/market/multichain",
  "/wallets",
  "/wallets/new",
  "/wallets/import",
  "/wallets/watchlists",
  "/wallets/clusters",
  "/copytrade",
  "/opportunities",
  "/agents",
  "/strategies",
  "/backtesting",
  "/paper-trading",
  "/profit",
  "/momentum",
  "/execution",
  "/portfolio",
  "/risk",
  "/infrastructure/chains",
  "/infrastructure/health",
  "/governance/audit",
  "/settings",
  "/login",
]);

export function isAppRoute(href: string): boolean {
  if (STATIC_ROUTES.has(href)) {
    return true;
  }
  return (
    /^\/market\/tokens\/[^/]+\/[^/]+$/.test(href) ||
    /^\/market\/pairs\/[^/]+$/.test(href) ||
    /^\/wallets\/(?!new$|import$|watchlists$|clusters$)[^/]+\/[^/]+$/.test(href) ||
    /^\/wallets\/clusters\/[^/]+$/.test(href) ||
    /^\/opportunities\/[^/]+$/.test(href) ||
    /^\/agents\/(?!decisions$)[^/]+$/.test(href) ||
    /^\/agents\/decisions\/[^/]+$/.test(href) ||
    /^\/strategies\/[^/]+$/.test(href) ||
    /^\/backtesting\/[^/]+$/.test(href)
  );
}

export function breadcrumbTrail(pathname: string): { href: string; label: string; navigable: boolean }[] {
  const parts = pathname.split("/").filter(Boolean);
  const crumbs = [{ href: "/", label: "Overview", navigable: true }];
  let href = "";
  for (const part of parts) {
    href += `/${part}`;
    crumbs.push({ href, label: decodeURIComponent(part), navigable: isAppRoute(href) });
  }
  return crumbs;
}
