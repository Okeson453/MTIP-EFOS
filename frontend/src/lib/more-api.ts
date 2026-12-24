import { fetchJson } from "@/lib/server-fetch";

export async function fetchJsonPublic<T>(path: string): Promise<T> {
  return fetchJson<T>(path);
}

export type PoolRow = {
  id: string;
  chain: string;
  pool_address: string;
  dex: string;
  pool_type: string | null;
  token_a: string | null;
  token_b: string | null;
  lp_locked: boolean | null;
  lp_burned: boolean | null;
};

export type OpportunityHistoryRow = {
  scored_at: string;
  score: string | null;
  status: string;
  detail: Record<string, unknown>;
};

export type RpcStatus = {
  failover_configured: boolean;
  chains: Record<string, { endpoints: number; primary_configured: boolean; failover: boolean }>;
  note: string;
};

export async function fetchPools(): Promise<{ pools: PoolRow[]; empty_reason: string | null }> {
  return fetchJson("/api/v1/pools");
}

export async function fetchOpportunityHistory(
  tokenId: string,
): Promise<{ history: OpportunityHistoryRow[] }> {
  return fetchJson(`/api/v1/mse/opportunities/${encodeURIComponent(tokenId)}/history`);
}

export async function fetchMaeDecision(id: string): Promise<Record<string, unknown> | null> {
  const { fetchJsonOrNull } = await import("@/lib/server-fetch");
  return fetchJsonOrNull(`/api/v1/mae/decisions/${encodeURIComponent(id)}`);
}

export async function fetchStrategy(id: string): Promise<Record<string, unknown> | null> {
  const { fetchJsonOrNull } = await import("@/lib/server-fetch");
  return fetchJsonOrNull(`/api/v1/mse/strategies/${encodeURIComponent(id)}`);
}

export async function fetchCluster(id: string): Promise<Record<string, unknown> | null> {
  const { fetchJsonOrNull } = await import("@/lib/server-fetch");
  return fetchJsonOrNull(`/api/v1/wie/clusters/${encodeURIComponent(id)}`);
}

export async function fetchBacktest(id: string): Promise<Record<string, unknown> | null> {
  const { fetchJsonOrNull } = await import("@/lib/server-fetch");
  return fetchJsonOrNull(`/api/v1/hre/backtests/${encodeURIComponent(id)}`);
}

export async function fetchRpcStatus(): Promise<RpcStatus> {
  return fetchJson("/api/v1/deployment/rpc");
}

export async function fetchRmeConfig(): Promise<{ profile: string; limits: Record<string, string | number | null> }> {
  return fetchJson("/api/v1/rme/config");
}

export async function fetchHtisJobs(): Promise<{
  jobs: {
    id: string;
    wallet_id: string;
    status: string;
    requested_at: string;
    started_at: string | null;
    finished_at: string | null;
    detail: string | Record<string, unknown> | null;
  }[];
}> {
  return fetchJson("/api/v1/htis/jobs");
}

export async function fetchWatchlists(): Promise<{
  watchlists: { id: string; name: string; description: string | null; wallets: string[] }[];
  count: number;
}> {
  return fetchJson("/api/v1/htis/watchlists");
}

export async function fetchTelegram(): Promise<{
  configured: boolean;
  status: string;
  sent: boolean;
  reason: string | null;
  attempts: {
    id: string;
    status: string;
    sent: boolean;
    error: string | null;
    provider_message_id: string | null;
    attempted_at: string;
  }[];
}> {
  return fetchJson("/api/v1/aal/telegram");
}

export async function fetchReconciliation(): Promise<Record<string, unknown>> {
  return fetchJson("/api/v1/deployment/reconciliation");
}

export async function fetchMleAttempts(): Promise<Record<string, unknown>> {
  return fetchJson("/api/v1/mle/attempts");
}

export async function fetchMleVenues(): Promise<{ venues: unknown[]; empty_reason: string | null }> {
  return fetchJson("/api/v1/mle/venues");
}

export async function fetchMaeHeartbeats(): Promise<{
  heartbeats: { agent_name: string; status: string; last_seen_at: string; detail: unknown }[];
  empty_reason: string | null;
}> {
  return fetchJson("/api/v1/mae/heartbeats");
}

export async function fetchWalletFunding(address: string): Promise<{
  inbound: { source: string; relationship_type: string; strength: string }[];
  outbound: { target: string; relationship_type: string; strength: string }[];
  empty_reason: string | null;
} | null> {
  const { fetchJsonOrNull } = await import("@/lib/server-fetch");
  return fetchJsonOrNull(`/api/v1/wie/wallets/${encodeURIComponent(address)}/funding`);
}

export async function fetchWalletReputation(address: string): Promise<{
  reputation_score: string | null;
  empty_reason: string | null;
} | null> {
  const { fetchJsonOrNull } = await import("@/lib/server-fetch");
  return fetchJsonOrNull(`/api/v1/wie/wallets/${encodeURIComponent(address)}/reputation`);
}

export async function fetchTransactions(): Promise<{
  transactions: {
    id: string;
    chain: string;
    tx_hash: string;
    block_number: number | null;
    block_time: string;
    status: string;
    fee_native: string | null;
  }[];
  count: number;
  empty_reason: string | null;
}> {
  return fetchJson("/api/v1/transactions");
}

export async function fetchTaePerformance(book: string): Promise<{
  book: string;
  result_label: string;
  live_realized_pnl: boolean;
  performance: Record<string, unknown>;
  pnl: Record<string, { value: string | null; available: boolean; state: string }>;
  note: string;
}> {
  return fetchJson(`/api/v1/tae/performance?book=${encodeURIComponent(book)}`);
}

export async function fetchHreCoverage(): Promise<Record<string, unknown>> {
  return fetchJson("/api/v1/hre/coverage");
}

export async function fetchRmeExposure(): Promise<Record<string, unknown>> {
  return fetchJson("/api/v1/rme/exposure");
}

export async function fetchMleReadiness(): Promise<Record<string, unknown>> {
  return fetchJson("/api/v1/mle/readiness");
}

export async function fetchMleReconciliation(): Promise<Record<string, unknown>> {
  return fetchJson("/api/v1/mle/reconciliation");
}

export async function fetchTaeCosts(book: string): Promise<Record<string, unknown>> {
  return fetchJson(`/api/v1/tae/costs?book=${encodeURIComponent(book)}`);
}

export async function fetchNotifications(): Promise<{
  notifications: { id: string; title: string; severity: string; status: string }[];
  count: number;
  empty_reason: string | null;
}> {
  return fetchJson("/api/v1/notifications");
}

export async function fetchAalEvents(): Promise<{
  events: {
    id: string;
    occurred_at: string;
    category: string;
    severity: string;
    source: string;
    title: string;
    body: string;
    alert_id: string | null;
    result_label: string | null;
  }[];
  empty_reason: string | null;
}> {
  return fetchJson("/api/v1/aal/events");
}

export async function fetchAalReports(): Promise<{
  reports: {
    id: string;
    kind: string;
    period_start: string;
    period_end: string;
    sample_state: string;
    generated_at: string;
    payload: Record<string, unknown>;
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return fetchJson("/api/v1/aal/reports");
}

export async function fetchTokenLinks(query = ""): Promise<{
  links: { wallet: string; mint: string; symbol: string | null; role: string; strength: string }[];
  count: number;
  empty_reason: string | null;
}> {
  return fetchJson(`/api/v1/wie/token-links${query}`);
}

export async function fetchLedgerPositions(): Promise<{
  live: { id: string; symbol: string | null; quantity: string | null; result_label: string }[];
  paper: { id: string; symbol: string | null; quantity: string | null; result_label: string }[];
  empty_reason: string | null;
}> {
  return fetchJson("/api/v1/positions");
}

export async function fetchLedgerOrders(): Promise<{
  orders: { id: string; symbol: string | null; side: string; status: string; mode: string; result_label: string }[];
  empty_reason: string | null;
}> {
  return fetchJson("/api/v1/orders");
}

export async function fetchMetricsText(): Promise<string> {
  const { fetchText } = await import("@/lib/server-fetch");
  return fetchText("/metrics");
}

export async function fetchLedgerWallets(): Promise<{
  wallets: { address: string; chain?: string; label?: string | null }[];
  count?: number;
  empty_reason?: string | null;
}> {
  return fetchJson("/api/v1/wallets?limit=50");
}
