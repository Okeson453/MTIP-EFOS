import "server-only";

export type HealthResponse = {
  status: string;
  service: string;
  version: string;
  environment: string;
};

export type ReadyResponse = {
  status: string;
  checks: Record<string, { status: string; detail?: string; required_for_readiness?: boolean }>;
};

export type SystemStatus = {
  service: string;
  version: string;
  environment: string;
  trading_mode: string;
  live_trading_enabled: boolean;
  phase: number;
  checks: ReadyResponse["checks"];
  counts: Record<string, number>;
  agent_handoff: string[];
  notes: string[];
};

export type Subsystem = {
  code: string;
  name: string;
  phase: number;
  status: string;
  description: string;
};

export type ChainRow = {
  id: string;
  slug: string;
  name: string;
  family: string;
  native_symbol: string;
  is_enabled: boolean;
  is_production_priority: boolean;
  adapter_status: string;
  latest_ref?: string | null;
  checked_at?: string | null;
};

export type IntegrityStatus = {
  market_data_reliable: boolean;
  new_trades_eligible: boolean;
  reasons: string[];
  checked_at: string;
  feeds: Record<string, string>;
  heartbeat_ok?: boolean;
};

export type IngestionStatus = {
  phase: number;
  ingestion_enabled: boolean;
  heartbeat_ok: boolean;
  integrity: IntegrityStatus;
  counts: Record<string, number>;
  keyed_providers: Record<string, boolean>;
};

export type TokenRow = {
  id: string;
  chain: string;
  address: string;
  symbol: string | null;
  name: string | null;
  decimals: number | null;
  mint_authority_revoked: boolean | null;
  freeze_authority_revoked: boolean | null;
  price_usd: string | null;
  liquidity_usd: string | null;
  volume_60m_usd: string | null;
  performance_source: string | null;
};

export type PairRow = {
  id: string;
  chain: string;
  pair_address: string;
  venue: string;
  base_symbol: string | null;
  quote_symbol: string | null;
  base_address: string;
  quote_address: string;
};

export type LaunchRow = {
  id: string;
  chain: string;
  launchpad: string;
  token_address: string;
  symbol: string | null;
  name: string | null;
  deployer: string | null;
  launched_at: string | null;
  mint_authority_revoked: boolean | null;
  freeze_authority_revoked: boolean | null;
};

export type AdapterHealthRow = {
  slug: string;
  name: string;
  family: string;
  status: string;
  latest_ref: string | null;
  checked_at: string | null;
  is_production_priority: boolean;
};

export type AuditEventRow = {
  id: string;
  occurred_at: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  event_hash: string;
  prev_hash: string;
};

export { formatUsd, shortAddress, tokenLabel } from "@/lib/format";

function apiBase(): string {
  if (typeof window === "undefined") {
    return process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  }
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

async function getJson<T>(path: string): Promise<T> {
  const { fetchWithRetry } = await import("@/lib/server-fetch");
  const response = await fetchWithRetry(path);
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return (await response.json()) as T;
}

async function getJsonOrNull<T>(path: string): Promise<T | null> {
  const { fetchWithRetry } = await import("@/lib/server-fetch");
  const response = await fetchWithRetry(path);
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return getJson<HealthResponse>("/health");
}

export async function fetchReady(): Promise<ReadyResponse> {
  const response = await fetch(`${apiBase()}/ready`, { cache: "no-store" });
  return (await response.json()) as ReadyResponse;
}

export async function fetchSystemStatus(): Promise<SystemStatus> {
  return getJson<SystemStatus>("/api/v1/system/status");
}

export async function fetchSubsystems(): Promise<{ subsystems: Subsystem[] }> {
  return getJson<{ subsystems: Subsystem[] }>("/api/v1/system/subsystems");
}

export async function fetchChains(): Promise<{ chains: ChainRow[] }> {
  return getJson<{ chains: ChainRow[] }>("/api/v1/chains");
}

export async function fetchAuditEvents(): Promise<{ events: AuditEventRow[] }> {
  return getJson<{ events: AuditEventRow[] }>("/api/v1/audit/events");
}

export type PublicConfig = {
  phase: number;
  trading_mode: string;
  env_trading_mode: string;
  live_trading_enabled: boolean;
  live_activated_at: string | null;
  emergency_policy: string;
  risk: Record<string, string | number | null>;
  screening: Record<string, string | boolean>;
  grok: {
    configured: boolean;
    status: string;
    classifier_model: string;
    reasoning_model: string;
    api_key: null;
  };
  signer_enabled: boolean;
  paper_capital_usd: string | null;
  paper_capital_state: string;
  live_capital_usd: string | null;
  live_capital_state: string;
  mfa_enrolled: boolean;
  vault_records: number;
  treasury: {
    withdrawals_allowed: boolean;
    treasury_signing_allowed: boolean;
    treasury_separation_enforced: boolean;
    agents_can_withdraw: boolean;
    agents_can_read_private_keys: boolean;
  };
  deployment: {
    live_activation_confirmed: boolean;
    supported_chains: string[];
    rpc: {
      failover_configured: boolean;
      chains: Record<string, { endpoints: number; primary_configured: boolean; failover: boolean }>;
      note: string;
    };
    heartbeat_ok: boolean;
  };
  telegram: {
    configured: boolean;
    status: string;
    bot_token: null;
    chat_id: null;
  };
  integrations: Record<
    string,
    {
      configured: boolean;
      status: string;
      secret_present?: boolean;
      value: null;
      ready?: boolean;
      heartbeat_ok?: boolean;
      keys_exposed?: boolean;
    }
  >;
  secrets_masked: boolean;
  note: string;
};

export type DashboardMetric = {
  value: string | null;
  available: boolean;
  state: string;
};

export type DashboardStatus = {
  phase: number;
  trading_mode: string;
  market: {
    reliable: boolean;
    new_trades_eligible: boolean;
    heartbeat_ok: boolean;
    tokens: number;
    pairs: number;
    launches: number;
    feeds: Record<string, string>;
    reasons: string[];
  };
  agents: {
    runtime_status: string;
    heartbeat_ok: boolean;
    grok_configured: boolean;
    decisions: number;
    proposals: number;
  };
  scores: {
    opportunity_scored: number;
    opportunity_blocked: number;
    regime: string;
    profitable_realized_wallets: number;
    wallets: number;
  };
  portfolio: {
    live_value: DashboardMetric;
    live_pnl: DashboardMetric;
    paper_value: DashboardMetric;
    live_positions: number;
    paper_positions: number;
    live_orders: number;
    live_label: string;
    paper_label: string;
  };
  alerts: {
    open: number;
    critical: number;
    unacknowledged: number;
  };
  health: {
    status: string;
    stale_workers: string[];
    portfolio_unmanaged_risk: boolean;
  };
  note: string;
};

export type ChainAnalyticsRow = {
  id: string;
  slug: string;
  name: string;
  family: string;
  native_symbol: string;
  is_enabled: boolean;
  is_production_priority: boolean;
  adapter_status: string;
  latest_ref: string | null;
  checked_at: string | null;
  token_count: number;
  pair_count: number;
  pool_count: number;
  launch_count: number;
  priced_token_count: number;
  volume_60m_usd: string | null;
  volume_state: string;
  liquidity_usd: string | null;
  liquidity_state: string;
  execution_supported: boolean;
  capabilities?: Record<string, boolean>;
  quote_ready: boolean;
  rpc_ok: boolean;
  execution_reason: string | null;
  checkpoint_cursor: string | null;
  checkpoint_heartbeat_at: string | null;
};

export type TokenDetail = {
  id: string;
  chain: string;
  address: string;
  symbol: string | null;
  name: string | null;
  decimals: number | null;
  mint_authority_revoked: boolean | null;
  freeze_authority_revoked: boolean | null;
  price_usd: string | null;
  liquidity_usd: string | null;
  volume_60m_usd: string | null;
  market_cap_usd: string | null;
  price_state: string;
  verdict: string;
  security: {
    verdict: string;
    risk_classification: string;
    assessed_at: string;
    holder_distribution: Record<string, unknown>;
    security_assessment: {
      checks?: Record<string, { status?: string; passed?: boolean | null; reason?: string | null }>;
    };
    screening: { verdict?: string; reasons?: string[]; unverified?: string[]; failed?: string[] };
    discovery: { narratives?: string[]; migration?: { status?: string } };
    opportunity_score: string | null;
    opportunity_status: string | null;
  } | null;
  launch: {
    launchpad: string;
    deployer: string | null;
    launched_at: string | null;
    bundled_launch: boolean | null;
  } | null;
  pairs: {
    id: string;
    pair_address: string;
    venue: string;
    base_address: string;
    quote_address: string;
    base_symbol: string | null;
    quote_symbol: string | null;
  }[];
  note: string;
};

export type PairDetail = {
  id: string;
  chain: string;
  pair_address: string;
  venue: string;
  first_seen_at: string | null;
  base: {
    address: string;
    symbol: string | null;
    name: string | null;
    price_usd: string | null;
    liquidity_usd: string | null;
    volume_60m_usd: string | null;
    verdict: string;
  };
  quote: {
    address: string;
    symbol: string | null;
    name: string | null;
  };
  pool: {
    pool_address: string;
    dex: string;
    lp_locked: boolean | null;
    lp_burned: boolean | null;
  } | null;
  note: string;
};

export type WalletProfile = HtisWallet;

export type WieWalletDetail = {
  address: string;
  chain: string;
  label: string | null;
  classifications: string[];
  reputation_score: string | null;
  clusters: {
    id: string;
    name: string;
    cluster_type: string;
    confidence: string;
    membership_confidence: string;
  }[];
  token_links: {
    mint: string;
    symbol: string | null;
    role: string;
    strength: string;
  }[];
};

export async function fetchPublicConfig(): Promise<PublicConfig> {
  return getJson<PublicConfig>("/api/v1/system/config");
}

export type DeploymentReadiness = {
  phase: number;
  ready: boolean;
  mode: string;
  live_trading_enabled: boolean;
  live_broadcast_allowed: boolean;
  blocked_reasons: string[];
  checks: Record<string, { ok: boolean; detail: string }>;
  live_capital_usd: string | null;
  emergency_policy: string;
  mfa: { enrolled: boolean; pending_confirmation?: boolean };
  keys_exposed: boolean;
  note: string;
};

export type DeploymentStatus = {
  phase: number;
  environment: string;
  production: boolean;
  trading_mode: string;
  paper_default: boolean;
  live_trading_enabled: boolean;
  live_activation_confirmed: boolean;
  restart_policy: string;
  graceful_shutdown: boolean;
  automatic_resumption: boolean;
  heartbeat_ok: boolean;
  live_capital_usd: string | null;
  paper_capital_usd: string | null;
  emergency_policy: string;
  supported_chains: string[];
  last_reconciled_at: string | null;
  last_reconciliation_balanced: boolean | null;
  treasury: {
    withdrawals_allowed: boolean;
    treasury_signing_allowed: boolean;
    treasury_separation_enforced: boolean;
  };
  note: string;
};

export async function fetchDeploymentReadiness(): Promise<DeploymentReadiness> {
  return getJson<DeploymentReadiness>("/api/v1/deployment/readiness");
}

export async function fetchDeploymentStatus(): Promise<DeploymentStatus> {
  return getJson<DeploymentStatus>("/api/v1/deployment/status");
}

export async function fetchDashboardStatus(): Promise<DashboardStatus> {
  return getJson<DashboardStatus>("/api/v1/dashboard/status");
}

export async function fetchChainAnalytics(): Promise<{
  chains: ChainAnalyticsRow[];
  adapters_up: number;
  production_priority: string;
  note: string;
  empty_reason: string | null;
}> {
  return getJson("/api/v1/chains/analytics");
}

export async function fetchTokenDetail(address: string): Promise<TokenDetail | null> {
  return getJsonOrNull<TokenDetail>(`/api/v1/tokens/${encodeURIComponent(address)}`);
}

export async function fetchPairDetail(address: string): Promise<PairDetail | null> {
  return getJsonOrNull<PairDetail>(`/api/v1/pairs/${encodeURIComponent(address)}`);
}

export async function fetchProfitStatus(): Promise<{
  config: {
    partial_fraction: string;
    max_quote_age_seconds: number;
    strategy_max_duration_seconds: number | null;
  };
  positions: {
    position_id: string;
    state: string;
    remaining_quantity: string | null;
    remaining_cost_usd: string | null;
    trail_pct: string | null;
    evidence: Record<string, unknown>;
    observed_at: string;
  }[];
  decisions: {
    position_id: string;
    action: string;
    state: string;
    confidence: string | null;
    observed_at: string;
  }[];
  quotes: {
    token_id: string;
    proceeds_usd: string | null;
    source: string;
    stale: boolean;
    observed_at: string;
  }[];
  releases: {
    position_id: string;
    released_usd: string | null;
    confirmed: boolean;
    partial: boolean;
  }[];
  live_execution: boolean;
  note: string;
}> {
  return getJson("/api/v1/profit/status");
}

export async function fetchMomentumStatus(): Promise<{
  config: {
    max_data_age_seconds: number;
    max_monitor_seconds: number;
    strategy_expiry_seconds: number | null;
    weights_statistically_proven: boolean;
  };
  assessments: {
    token_id: string;
    address: string | null;
    position_id: string | null;
    score: string | null;
    confidence: string | null;
    classification: string;
    action: string;
    direction: string | null;
    regime: string | null;
    evidence: Record<string, unknown>;
    observed_at: string;
  }[];
  decisions: {
    token_id: string;
    position_id: string | null;
    action: string;
    classification: string;
    confidence: string | null;
    observed_at: string;
  }[];
  reviews: {
    token_id: string;
    decision: string;
    evidence: Record<string, unknown>;
    observed_at: string;
  }[];
  market_regime: { regime: string | null; mse_regime: string | null };
  calibration: {
    sample_size: number;
    hit_rate: string | null;
    calibrated: boolean;
    auto_live_parameter_change: boolean;
  };
  live_execution: boolean;
  authorizes_trade: boolean;
  note: string;
}> {
  return getJson("/api/v1/momentum/status");
}

export async function fetchCopyTradeStatus(): Promise<{
  config: {
    enabled: boolean;
    mode: string;
    sizing_mode: string;
    max_signal_age_seconds: number;
    max_entry_deviation: string;
    max_allocation_pct: string;
  };
  wallets: {
    address: string | null;
    maturity: string;
    qualification_status: string;
    reliability_score: string | null;
    confidence: string | null;
  }[];
  signals: { id: string; mode: string; status: string; reasons: string[] }[];
  orders: { id: string; status: string; size_usd: string | null; result_label: string; reasons: string[] }[];
  positions: {
    id: string;
    token_id: string;
    status: string;
    entry_price_usd: string | null;
    hold_reason: string | null;
    result_label: string;
  }[];
  attributions: {
    copy_order_id: string;
    follower_entry_price_usd: string | null;
    follower_net_pnl_usd: string | null;
  }[];
  live_execution: boolean;
  note: string;
}> {
  return getJson("/api/v1/copytrade/status");
}

export async function fetchHtisWallet(address: string): Promise<WalletProfile | null> {
  return getJsonOrNull<WalletProfile>(`/api/v1/htis/wallets/${encodeURIComponent(address)}`);
}

export async function fetchWieWallet(address: string): Promise<WieWalletDetail | null> {
  return getJsonOrNull<WieWalletDetail>(`/api/v1/wie/wallets/${encodeURIComponent(address)}`);
}

export async function fetchMcieSecurityMint(mint: string): Promise<McieReport | null> {
  return getJsonOrNull<McieReport>(`/api/v1/mcie/security/${encodeURIComponent(mint)}`);
}

export function alertSectionHref(category: string): string {
  if (category === "security") {
    return "/market/security";
  }
  if (category === "trading") {
    return "/execution";
  }
  if (category === "agent") {
    return "/agents";
  }
  if (category === "risk") {
    return "/risk";
  }
  if (category === "transaction") {
    return "/execution";
  }
  return "/infrastructure/health";
}

export function formatDashboardMetric(metric: DashboardMetric | null | undefined): string {
  if (!metric || !metric.available || metric.value === null) {
    return metric?.state || "unavailable";
  }
  const numeric = Number(metric.value);
  if (Number.isFinite(numeric)) {
    return numeric.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  return metric.value;
}

export type MleStatus = {
  phase: number;
  heartbeat_ok: boolean;
  mode: string;
  broadcast_allowed: boolean;
  gate_reasons: string[];
  live_trading_enabled: boolean;
  signer_ready: boolean;
  counts: Record<string, number>;
  chains: {
    chain: string;
    family: string;
    rpc_ok: boolean;
    quote_ready: boolean;
    simulation_ready: boolean;
    execution_supported: boolean;
    broadcast_allowed: boolean;
    reason: string | null;
  }[];
  note: string;
};

export type MlePosition = {
  id: string;
  symbol: string | null;
  address: string;
  mode: string;
  status: string;
  quantity: string | null;
  avg_entry_price_usd: string | null;
  result_label: string;
};

export async function fetchMleStatus(): Promise<MleStatus> {
  return getJson("/api/v1/mle/status");
}

export async function fetchMlePositions(): Promise<{
  live: MlePosition[];
  paper: MlePosition[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mle/positions");
}

export async function fetchMleOrders(): Promise<{
  orders: {
    id: string;
    chain: string;
    symbol: string | null;
    side: string;
    status: string;
    mode: string;
    result_label: string;
    tx_hash: string | null;
    venue: string | null;
    failure_reason: string | null;
  }[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mle/orders");
}

export async function fetchMleReceipts(): Promise<{
  receipts: {
    id: string;
    tx_hash: string;
    confirmation_status: string;
    result_label: string;
  }[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mle/receipts");
}

export async function fetchMleQuote(): Promise<{
  available: boolean;
  venue?: string;
  out_amount?: string;
  price_impact_pct?: string;
  reason?: string;
  result_label: string;
  live_fill: boolean;
  note: string;
}> {
  return getJson("/api/v1/mle/quote");
}

export type TaeMetric = {
  value: string | null;
  available: boolean;
  state: string;
  reason: string | null;
};

export type TaeBook = {
  book: string;
  result_label: string;
  live_realized_pnl: boolean;
  capital_state: string;
  total_portfolio_value: TaeMetric;
  available_capital: TaeMetric;
  invested_capital: TaeMetric;
  pnl: {
    realized: TaeMetric;
    unrealized: TaeMetric;
    daily: TaeMetric;
    weekly: TaeMetric;
    monthly: TaeMetric;
    lifetime: TaeMetric;
  };
  performance: {
    closed_trades: number;
    win_rate: TaeMetric;
    profit_factor: TaeMetric;
    max_drawdown: TaeMetric;
    average_trade_duration_seconds: TaeMetric;
    sample_state: string;
  };
  costs: {
    transaction_costs_usd: TaeMetric;
    expected_slippage_bps: TaeMetric;
    realized_slippage_bps: TaeMetric;
  };
  closed_trades: number;
  empty_reason: string | null;
  note: string;
};

export type TaeStatus = {
  phase: number;
  heartbeat_ok: boolean;
  books: {
    live: TaeBook;
    paper: TaeBook;
    shadow: TaeBook;
    simulated: TaeBook;
  };
  live_pnl_available: boolean;
  note: string;
};

export type TaeAttributionRow = {
  book: string;
  key: string;
  family?: string;
  result_label: string;
  live_realized_pnl: boolean;
  realized_pnl?: TaeMetric;
  sample_state: string;
  underperforming?: boolean;
  accuracy?: TaeMetric;
  cost_efficiency_usd_per_token?: TaeMetric;
  grok_executions?: number;
  fallback_executions?: number;
  production_priority?: boolean;
  note: string;
};

export function formatTaeMetric(metric: TaeMetric | null | undefined): string {
  if (!metric || !metric.available || metric.value === null) {
    return metric?.state || "unavailable";
  }
  return metric.value;
}

export async function fetchPortfolio(): Promise<{
  pnl: string | null;
  pnl_available: boolean;
  live_realized_pnl?: boolean;
  empty_reason: string;
  positions: number;
  live_positions?: number;
  live?: TaeBook;
  paper?: TaeBook;
  live_balances?: { asset_symbol: string; balance: string | null; result_label: string }[];
  paper_balances?: { asset_symbol: string; balance: string | null; result_label: string }[];
}> {
  return getJson("/api/v1/portfolio");
}

export async function fetchTaeStatus(): Promise<TaeStatus> {
  return getJson("/api/v1/tae/status");
}

export async function fetchTaePortfolio(book = "live"): Promise<TaeBook> {
  return getJson(`/api/v1/tae/portfolio?book=${encodeURIComponent(book)}`);
}

export async function fetchTaeAttribution(
  dimension: string,
  book?: string,
): Promise<{ dimension: string; rows: TaeAttributionRow[]; count: number; note: string }> {
  const params = new URLSearchParams({ dimension });
  if (book) {
    params.set("book", book);
  }
  return getJson(`/api/v1/tae/attribution?${params.toString()}`);
}

export async function fetchTaeAgents(): Promise<{
  agents: TaeAttributionRow[];
  count: number;
  note: string;
}> {
  return getJson("/api/v1/tae/agents");
}

export type MaeAgent = {
  name: string;
  status: string;
  phase: number;
  permissions: string[];
  last_seen_at: string | null;
  detail: Record<string, unknown>;
};

export type MaeStatus = {
  phase: number;
  runtime_status: string;
  heartbeat_ok: boolean;
  grok_configured: boolean;
  agents: MaeAgent[];
  handoff: string[];
  counts: Record<string, number>;
  costs: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    cost_usd: string | null;
    analyzed_tokens: number;
    trade_proposals: number;
    executed_trades: number;
    cost_per_analyzed_token: string | null;
    cost_per_executed_trade: string | null;
    cost_available: boolean;
  };
  empty_reason: string | null;
  note: string;
};

export type MaeDecision = {
  id: string;
  agent_name: string;
  decision: string;
  score: string | null;
  token_id: string | null;
  symbol: string | null;
  address: string | null;
  used_fallback?: boolean;
  provenance: Record<string, unknown>;
  model_name: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  cost_usd: string | null;
  created_at: string;
  evidence: Record<string, unknown>;
};

export type MaeExecution = {
  id: string;
  agent_name: string;
  status: string;
  token_id: string | null;
  symbol: string | null;
  address: string | null;
  model_name: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  cost_usd: string | null;
  cache_hit: boolean;
  used_fallback: boolean;
  provenance: Record<string, unknown>;
  finished_at: string | null;
};

export type MaeProposal = {
  id: string;
  token_id: string;
  symbol: string | null;
  address: string;
  side: string;
  size_usd: string | null;
  analyst_score: string | null;
  status: string;
  mode: string;
  created_at: string;
};

export async function fetchAgentStatus(): Promise<MaeStatus> {
  return getJson("/api/v1/agents/status");
}

export async function fetchMaeStatus(): Promise<MaeStatus> {
  return getJson("/api/v1/mae/status");
}

export async function fetchMaeDecisions(): Promise<{
  decisions: MaeDecision[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mae/decisions");
}

export async function fetchMaeExecutions(): Promise<{
  executions: MaeExecution[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mae/executions");
}

export async function fetchMaeProposals(): Promise<{
  proposals: MaeProposal[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mae/proposals");
}

export async function fetchMaeCosts(): Promise<MaeStatus["costs"] & { by_agent?: unknown[] }> {
  return getJson("/api/v1/mae/costs");
}

export type RmeStatus = {
  phase: number;
  heartbeat_ok: boolean;
  mode: string;
  previous_mode: string | null;
  live_activated_at: string | null;
  emergency_triggered_at: string | null;
  emergency_policy: string;
  reason: string | null;
  limits: Record<string, string | number | null>;
  exposure: {
    mode: string;
    capital_usd: string | null;
    capital_source: string;
    capital_available: boolean;
    exposure_usd: string | null;
    exposure_available: boolean;
    open_positions: number;
    daily_loss_pct: string | null;
    daily_loss_source: string;
    drawdown_pct: string | null;
    drawdown_source: string;
    chain_exposure_usd: Record<string, string>;
    prices_missing: number;
    pnl_available: boolean;
  };
  counts: Record<string, number>;
  signer: {
    enabled: boolean;
    ready: boolean;
    status: string;
    heartbeat_ok: boolean;
  };
  new_entries_allowed: boolean;
  note: string;
};

export type RmeAssessment = {
  id: string;
  proposal_id: string | null;
  token_id: string | null;
  symbol: string | null;
  address: string | null;
  phase: string;
  decision: string;
  reasons: Record<string, unknown>;
  sized_usd: string | null;
  deterministic: boolean;
  assessed_at: string;
};

export type RmeStopEvent = {
  id: string;
  position_id: string;
  triggered_at: string;
  trigger_price_usd: string | null;
  status: string;
  details: Record<string, unknown>;
};

export type RmeTrailingEvent = {
  id: string;
  position_id: string;
  occurred_at: string;
  event_type: string;
  trail_pct: string | null;
  high_water_mark_usd: string | null;
  details: Record<string, unknown>;
};

export async function fetchRmeStatus(): Promise<RmeStatus> {
  return getJson("/api/v1/rme/status");
}

export async function fetchRmeAssessments(): Promise<{
  assessments: RmeAssessment[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/rme/assessments");
}

export async function fetchRmeStops(): Promise<{
  events: RmeStopEvent[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/rme/stops");
}

export async function fetchRmeTrailing(): Promise<{
  events: RmeTrailingEvent[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/rme/trailing");
}

export async function fetchRmeSigner(): Promise<{
  enabled: boolean;
  heartbeat_ok: boolean;
  ready: boolean;
  status: string;
  keys_exposed: boolean;
  broadcasts_mainnet: boolean;
  note: string;
}> {
  return getJson("/api/v1/rme/signer");
}

export async function fetchIngestionStatus(): Promise<IngestionStatus> {
  return getJson<IngestionStatus>("/api/v1/ingestion/status");
}

export async function fetchIntegrity(): Promise<IntegrityStatus> {
  return getJson<IntegrityStatus>("/api/v1/integrity");
}

export async function fetchTokens(): Promise<{
  tokens: TokenRow[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/tokens");
}

export async function fetchPairs(): Promise<{
  pairs: PairRow[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/pairs");
}

export async function fetchLaunches(): Promise<{
  launches: LaunchRow[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/launches");
}

export async function fetchAdapterHealth(): Promise<{ adapters: AdapterHealthRow[] }> {
  return getJson("/api/v1/adapters/health");
}

export type McieReport = {
  id: string;
  chain: string;
  address: string;
  symbol: string | null;
  name: string | null;
  verdict: string;
  risk_classification: string;
  assessed_at: string;
  market_cap_usd: string | null;
  fdv_usd: string | null;
  liquidity_usd: string | null;
  volume_60m_usd: string | null;
  price_usd: string | null;
  mint_authority_revoked: boolean | null;
  freeze_authority_revoked: boolean | null;
  holder_distribution: Record<string, unknown>;
  wallet_activity?: Record<string, unknown>;
  security_assessment: { checks?: Record<string, { status?: string; passed?: boolean | null; reason?: string | null }> };
  screening: { verdict?: string; reasons?: string[]; unverified?: string[]; failed?: string[] };
  discovery: { narratives?: string[]; migration?: { status?: string } };
  opportunity_score: string | null;
  opportunity_status: string | null;
  opportunity_detail?: { reasons?: string[]; status?: string };
  opportunity_scored_at?: string | null;
};

export type McieLaunch = LaunchRow & {
  verdict: string | null;
  migration: { status?: string } | null;
  volume_60m_usd: string | null;
};

export async function fetchMcieStatus(): Promise<{
  phase: number;
  heartbeat_ok: boolean;
  reports: number;
  signals: number;
  verdicts: Record<string, number>;
  thresholds: Record<string, string | boolean>;
}> {
  return getJson("/api/v1/mcie/status");
}

export async function fetchMcieScanner(): Promise<{
  tokens: McieReport[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mcie/scanner");
}

export async function fetchMcieLaunches(): Promise<{
  launches: McieLaunch[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mcie/launches");
}

export type LaunchHuntCandidate = {
  token_id: string;
  chain: string;
  address: string;
  symbol: string | null;
  name: string | null;
  launchpad: string | null;
  token_age_seconds: number | null;
  liquidity_usd: string | null;
  hunt_rank: number;
  status: string;
  observed_at: string;
};

export async function fetchLaunchHunt(): Promise<{
  candidates: LaunchHuntCandidate[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/launches");
}

export type ConsensusSignal = {
  token_id: string;
  independent_wallet_count: number;
  action: string;
  auto_trade: boolean;
  wallet_addresses: string[];
  observed_at: string;
};

export async function fetchWalletConsensus(): Promise<{
  investigations: ConsensusSignal[];
  signals: ConsensusSignal[];
  auto_trade: boolean;
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/consensus");
}

export type WhaleEventRow = {
  id: string;
  token_id: string;
  wallet_address: string | null;
  event_type: string;
  share_before: string | null;
  share_after: string | null;
  conviction_score: string | null;
  observed_at: string;
};

export async function fetchWhaleEvents(): Promise<{
  events: WhaleEventRow[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/whales");
}

export async function fetchNarratives(): Promise<{
  narratives: {
    narrative: string;
    token_count: number;
    acceleration_ratio: string | null;
    social_acceleration_ratio: string | null;
    saturation_ratio: string | null;
    volume_usd: string | null;
    confidence: string | null;
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/narratives");
}

export async function fetchSpecialists(): Promise<{
  contract_version: string;
  specialists: {
    component: string;
    status: string;
    suspended: boolean;
    latency_ms: number | null;
    error_count: number;
    data_freshness: string;
    last_success_at: string | null;
  }[];
  authorizes_trade: boolean;
  note: string;
}> {
  return getJson("/api/v1/intelligence/specialists");
}

export async function fetchAdversarial(): Promise<{
  assessments: { token_id: string; high_risk: boolean; reasons: string[]; observed_at: string }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/adversarial");
}

export async function fetchCrossChain(): Promise<{
  links: {
    left_token_id: string;
    right_token_id: string;
    link_type: string;
    confidence: string;
    observed_at: string;
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/cross-chain");
}

export async function fetchOpportunityRankings(): Promise<{
  rankings: {
    token_id: string;
    rank: number;
    score: string | null;
    status: string;
    confidence: string | null;
    rejection_reasons: string[];
    observed_at: string;
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/rankings");
}

export async function fetchPredictive(): Promise<{
  forecasts: { token_id: string; direction: string; probability: string | null; validated: boolean; influence_live: boolean }[];
  lifecycles: { token_id: string; stage: string; confidence: string | null }[];
  wallets: { wallet_id: string; score: string | null; deterioration: boolean; regime: string | null }[];
  validation: {
    validated: boolean;
    oos_hit_rate: string | null;
    baseline_hit_rate: string | null;
    sample_size: number;
    influence_live: boolean;
    evidence?: { drift_detected?: boolean | null; calibrated?: boolean };
  } | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/predictive");
}

export async function fetchPredictStatus(): Promise<{
  scores: {
    token_id: string;
    address: string | null;
    score: string | null;
    confidence: string | null;
    direction: string | null;
    model_version: string;
    evidence: Record<string, unknown>;
    observed_at: string;
  }[];
  lifecycles: {
    token_id: string;
    address: string | null;
    stage: string;
    previous_stage: string | null;
    transition_probability: string | null;
    expected_next_stage: string | null;
    time_in_stage_seconds: number | null;
    confidence: string | null;
    evidence: Record<string, unknown>;
    observed_at: string;
  }[];
  signals: {
    token_id: string;
    continuation_probability: string | null;
    exhaustion_probability: string | null;
    reversal_probability: string | null;
    confidence: string | null;
    recommendation: string;
    model_version: string;
    observed_at: string;
  }[];
  alerts: { token_id: string; severity: string; kind: string; observed_at: string }[];
  transitions: {
    token_id: string;
    from_stage: string | null;
    to_stage: string;
    observed_at: string;
  }[];
  performance: {
    sample_size: number;
    hit_rate: string | null;
    false_positives: number;
    false_negatives: number;
    validated: boolean;
    influence_live: boolean;
    model_version: string;
  };
  note: string;
}> {
  return getJson("/api/v1/predict/status");
}

export async function fetchSocialAuthenticity(): Promise<{
  assessments: {
    token_id: string;
    verdict: string;
    confidence: string | null;
    coordinated_promotion: boolean;
    artificial_activity: boolean;
    influencer_reliability: string;
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/intelligence/social");
}

export async function fetchMcieSecurity(): Promise<{
  tokens: McieReport[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mcie/security");
}

export async function fetchScreening(): Promise<{
  profile: string;
  thresholds: Record<string, string | boolean>;
}> {
  return getJson("/api/v1/mcie/screening");
}

export type HtisPerformance = {
  window: string;
  as_of: string;
  win_rate: string | null;
  average_roi: string | null;
  median_roi: string | null;
  realized_pnl_usd: string | null;
  unrealized_pnl_usd: string | null;
  profit_factor: string | null;
  max_drawdown: string | null;
  trade_count: number | null;
  includes_unrealized_only: boolean;
  profitable: boolean;
  data_complete: boolean;
  classifications: string[];
  completeness: { complete?: boolean; reasons?: string[] };
};

export type HtisWallet = {
  id: string;
  chain: string;
  address: string;
  label: string | null;
  source: string;
  tags: string[];
  is_monitored: boolean;
  reconstruction_status: string;
  last_reconstructed_at: string | null;
  data_complete: boolean;
  classifications: string[];
  classification: string | null;
  performance: HtisPerformance | null;
  reputation_score?: string | null;
  fingerprint?: Record<string, unknown>;
  identity_attribution?: boolean;
  rank?: number;
};

export type WieStatus = {
  phase: number;
  heartbeat_ok: boolean;
  clusters: number;
  relationships: number;
  funding_paths: number;
  token_links: number;
  scored_wallets: number;
  strengths: Record<string, number>;
  identity_attribution: boolean;
};

export type WieNode = {
  id: string;
  chain: string;
  address: string;
  label: string | null;
  classifications: string[];
  reputation_score: string | null;
  reputation: Record<string, unknown>;
  fingerprint: Record<string, unknown>;
};

export type WieEdge = {
  id: string;
  source: string;
  target: string;
  relationship_type: string;
  strength: string;
  evidence: Record<string, unknown>;
  identity_attribution: boolean;
};

export type WieGraph = {
  nodes: WieNode[];
  edges: WieEdge[];
  count: number;
  matched?: number;
  truncated?: boolean;
  min_strength: string;
  identity_attribution: boolean;
  empty_reason: string | null;
};

export type WieCluster = {
  id: string;
  chain: string;
  name: string;
  cluster_type: string;
  confidence: string;
  method: string;
  member_count: number;
  evidence: Record<string, unknown>;
  members: { address: string; membership_confidence: string }[];
};

export async function fetchWieStatus(): Promise<WieStatus> {
  return getJson<WieStatus>("/api/v1/wie/status");
}

export async function fetchWieGraph(minStrength = "weak"): Promise<WieGraph> {
  return getJson<WieGraph>(
    `/api/v1/wie/graph?min_strength=${encodeURIComponent(minStrength)}&limit=180`,
  );
}

export async function fetchWieClusters(minStrength = "weak"): Promise<{
  clusters: WieCluster[];
  empty_reason: string | null;
}> {
  return getJson(`/api/v1/wie/clusters?min_strength=${encodeURIComponent(minStrength)}`);
}

export async function fetchHtisStatus(): Promise<{
  phase: number;
  heartbeat_ok: boolean;
  wallets: number;
  reconstructed: number;
  profitable_realized: number;
  history_days: number;
}> {
  return getJson("/api/v1/htis/status");
}

export async function fetchHtisWallets(): Promise<{
  wallets: HtisWallet[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/htis/wallets");
}

export async function fetchHtisSmartMoney(): Promise<{
  wallets: HtisWallet[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/htis/smart-money");
}

export async function fetchHtisRankings(): Promise<{
  rankings: HtisWallet[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/htis/rankings");
}

export type MseStrategy = {
  id: string;
  name: string;
  family: string;
  version: number;
  is_enabled: boolean;
  entry_rules: Record<string, unknown>;
  exit_rules: Record<string, unknown>;
  sizing_rules: Record<string, unknown>;
  risk_params: Record<string, unknown>;
  confidence_score: string | null;
  market_regime: string;
  performance_history: Record<string, unknown>;
  evaluation_state: string;
  comparison_rank: number | null;
  last_evaluated_at: string | null;
  realized_pnl: null;
};

export type MseSignal = {
  id: string;
  emitted_at: string;
  strategy: string;
  family: string;
  address: string | null;
  symbol: string | null;
  direction: string;
  confidence: string | null;
  payload: { reasons?: string[] } & Record<string, unknown>;
};

export type MseOpportunity = {
  token_id: string;
  chain: string;
  address: string;
  symbol: string | null;
  name: string | null;
  verdict: string;
  opportunity_score: string | null;
  opportunity_status: string;
  opportunity_detail: { reasons?: string[] };
  opportunity_scored_at: string | null;
};

export async function fetchMseStatus(): Promise<{
  phase: number;
  enabled: boolean;
  heartbeat_ok: boolean;
  strategies: number;
  signals: number;
  opportunity_scored: number;
  opportunity_blocked: number;
  regime: string;
  regime_observed_at: string | null;
  note: string;
}> {
  return getJson("/api/v1/mse/status");
}

export async function fetchMseStrategies(): Promise<{
  strategies: MseStrategy[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mse/strategies");
}

export async function fetchTournamentStatus(): Promise<{
  registry: {
    strategy_id: string;
    name: string;
    category: string;
    version: number;
    status: string;
  }[];
  leaderboard: {
    strategy_id: string;
    rank: number | null;
    status: string;
    metrics: Record<string, unknown>;
  }[];
  experiments: { strategy_id: string; seed: number; applied: boolean }[];
  allocation: Record<string, unknown> | null;
  note: string;
}> {
  return getJson("/api/v1/tournament/status");
}

export async function fetchMultichainStatus(): Promise<{
  model_version: string;
  phase8_chains: string[];
  primary_execution_network: string;
  live_execution_authorized: boolean;
  authorizes_trade: boolean;
  readiness: {
    chain: string;
    ingestion: string;
    intelligence: string;
    security: string;
    simulation: string;
    execution: string;
    live_execution_authorized: boolean;
    evidence: Record<string, unknown>;
    observed_at: string;
  }[];
  provider_health: {
    chain: string;
    provider: string;
    status: string;
    evidence: Record<string, unknown>;
    observed_at: string;
  }[];
  events: {
    network: string;
    tx_id: string | null;
    block_ref: string | null;
    provider: string;
    confirmation: string;
    chain_specific: Record<string, unknown>;
    observed_at: string;
  }[];
  identities: {
    left_chain: string;
    left_address: string;
    right_chain: string;
    right_address: string;
    relationship: string;
    identity_claimed: boolean;
    confidence: string | null;
    source: string;
  }[];
  wallets: {
    left_chain: string;
    left_address: string;
    right_chain: string;
    right_address: string;
    relationship: string;
    ownership_verified: boolean;
    inferred: boolean;
  }[];
  opportunities: {
    id: string;
    chain: string;
    token: string;
    venue: string | null;
    confidence: string | null;
    realizable_arbitrage: boolean;
    evidence: Record<string, unknown>;
    expires_at: string | null;
    observed_at: string;
  }[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/multichain/status");
}

export async function fetchMseSignals(): Promise<{
  signals: MseSignal[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/mse/signals");
}

export async function fetchMseTournament(): Promise<{
  runs: {
    strategy_id: string;
    strategy: string;
    stage: string;
    paper_eligible: boolean;
    live_authorized: boolean;
    degraded: boolean;
    suspended: boolean;
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/mse/tournament");
}

export async function fetchMaeChallenges(): Promise<{
  challenges: { token_id: string; allow: boolean; reasons: string[]; observed_at: string }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/mae/challenges");
}

export async function fetchMseSelection(): Promise<{
  selections: {
    token_id: string;
    regime: string;
    selected_families: string[];
    short_supported: boolean;
    reasons: string[];
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/mse/selection");
}

export async function fetchMseRegime(): Promise<{
  regime: string;
  confidence: string | null;
  observed_at: string | null;
  detail: Record<string, unknown>;
}> {
  return getJson("/api/v1/mse/regime");
}

export async function fetchMseOpportunities(limit = 50): Promise<{
  opportunities: MseOpportunity[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson(`/api/v1/mse/opportunities?limit=${limit}`);
}

export async function fetchMseOpportunity(tokenId: string): Promise<MseOpportunity | null> {
  return getJsonOrNull(`/api/v1/mse/opportunities/${encodeURIComponent(tokenId)}`);
}

export async function fetchMseComparison(): Promise<{
  strategies: MseStrategy[];
  validated: number;
  insufficient_sample: number;
  note: string;
  guardrail: string;
}> {
  return getJson("/api/v1/mse/comparison");
}

export async function fetchCheckpoints(): Promise<{
  checkpoints: {
    worker_name: string;
    chain_slug: string;
    cursor: string;
    heartbeat_at: string | null;
  }[];
}> {
  return getJson("/api/v1/ingestion/checkpoints");
}

export type HreStatus = {
  phase: number;
  heartbeat_ok: boolean;
  coverage: {
    sufficient: boolean;
    priced_rows: number;
    priced_tokens: number;
    tokens_with_min_bars: number;
    first_observed_at: string | null;
    last_observed_at: string | null;
    reasons: string[];
    note: string;
    synthetic_candles: boolean;
  };
  counts: { backtests: number; paper_trades: number; replays: number };
  paper: {
    result_label: string;
    live_realized_pnl: boolean;
    cash_usd: string | null;
    equity_usd: string | null;
    paper_realized_pnl_usd: string | null;
    capital_source: string;
  };
  shadow: {
    result_label: string;
    live_realized_pnl: boolean;
    status: string;
    qualified_wallets: number;
    simulated_pnl_usd: string | null;
    detail: Record<string, unknown>;
  };
  note: string;
};

export type HreBacktest = {
  id: string;
  kind: string;
  status: string;
  result_label: string;
  live_realized_pnl: boolean;
  look_ahead_guard: boolean;
  includes_fees_and_slippage: boolean;
  params: Record<string, unknown>;
  metrics: Record<string, unknown> | null;
  coverage: Record<string, unknown>;
  finished_at: string | null;
};

export async function fetchHreStatus(): Promise<HreStatus> {
  return getJson("/api/v1/hre/status");
}

export async function fetchHreBacktests(): Promise<{
  backtests: HreBacktest[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/hre/backtests");
}

export async function fetchHreReplays(): Promise<{
  replays: {
    id: string;
    status: string;
    summary: Record<string, unknown>;
    result_label: string;
  }[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/hre/replays");
}

export async function fetchHrePaper(): Promise<{
  result_label: string;
  live_realized_pnl: boolean;
  account: {
    cash_usd: string | null;
    equity_usd: string | null;
    paper_realized_pnl_usd: string | null;
    capital_source: string;
  };
  positions: {
    id: string;
    symbol: string | null;
    address: string | null;
    quantity: string;
    avg_entry_price_usd: string | null;
    result_label: string;
  }[];
  trades: {
    id: string;
    side: string;
    status: string;
    simulated_fill_price_usd: string | null;
    fees_usd: string | null;
    slippage_bps: string | null;
    failure_reason: string | null;
    executed_at: string;
    result_label: string;
  }[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/hre/paper");
}

export type AalAlert = {
  id: string;
  channel: string;
  category: string;
  severity: string;
  title: string;
  body: string;
  status: string;
  source: string;
  result_label: string | null;
  dedupe_key: string | null;
  delivered_at: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  acknowledged_by: string | null;
  created_at: string;
};

export type AalEvent = {
  id: string;
  occurred_at: string;
  category: string;
  severity: string;
  source: string;
  title: string;
  body: string;
  alert_id: string | null;
  result_label: string | null;
};

export type AalReport = {
  id: string;
  kind: string;
  period_start: string;
  period_end: string;
  sample_state: string;
  generated_at: string;
  payload: Record<string, unknown>;
};

export type AalHealth = {
  status: string;
  stale_workers: string[];
  portfolio_unmanaged_risk: boolean;
  workers: { name: string; status: string; required: boolean }[];
  note: string;
  aal_heartbeat_ok?: boolean;
};

export type AalStatus = {
  phase: number;
  heartbeat_ok: boolean;
  counts: {
    total: number;
    open: number;
    critical: number;
    warning: number;
    unacknowledged: number;
  };
  health: AalHealth;
  telegram: {
    configured: boolean;
    status: string;
    sent: boolean;
    reason: string | null;
  };
  alerts: AalAlert[];
  events: AalEvent[];
  reports: AalReport[];
  telegram_attempts: {
    id: string;
    status: string;
    sent: boolean;
    error: string | null;
    provider_message_id: string | null;
    attempted_at: string;
  }[];
  note: string;
  empty_reason: string | null;
};

export async function fetchAalStatus(): Promise<AalStatus> {
  return getJson<AalStatus>("/api/v1/aal/status");
}

export async function fetchAalHealth(): Promise<AalHealth> {
  return getJson<AalHealth>("/api/v1/aal/health");
}

export async function fetchAalReports(): Promise<{
  reports: AalReport[];
  empty_reason: string | null;
  note: string;
}> {
  return getJson("/api/v1/aal/reports");
}

export async function fetchHreShadow(): Promise<{
  result_label: string;
  live_realized_pnl: boolean;
  status: string;
  qualified_wallets: number;
  simulated_pnl_usd: string | null;
  empty_reason: string | null;
  trades: {
    id: string;
    side: string;
    status: string;
    simulated_fill_price_usd: string | null;
    reason: string | null;
    result_label: string;
  }[];
  note: string;
}> {
  return getJson("/api/v1/hre/shadow");
}

export type PumpfunStatus = {
  heartbeat_ok: boolean;
  provider_status: string;
  tokens: number;
  trades: number;
  failed_events: number;
  empty_reason: string | null;
};

export type PumpfunLaunch = {
  mint: string;
  creator_wallet: string | null;
  name: string | null;
  symbol: string | null;
  bonding_curve: string | null;
  complete: boolean | null;
  lifecycle: string;
  pumpswap_pool: string | null;
  last_observed_at: string | null;
};

export async function fetchPumpfunStatus(): Promise<PumpfunStatus> {
  return getJson("/api/v1/pumpfun/status");
}

export async function fetchPumpfunLaunches(): Promise<{
  launches: PumpfunLaunch[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/pumpfun/launches");
}

export async function fetchPumpfunToken(mint: string): Promise<{
  token: PumpfunLaunch & { metadata_uri: string | null; create_signature: string | null };
  curve: {
    progress: string | null;
    price_sol: string | null;
    complete: boolean | null;
    stale: boolean;
    virtual_sol_reserves: string | null;
    virtual_token_reserves: string | null;
    real_sol_reserves: string | null;
    real_token_reserves: string | null;
    observed_at: string;
  } | null;
  trades: {
    signature: string;
    wallet: string | null;
    side: string;
    token_amount: string | null;
    sol_amount_lamports: string | null;
    status: string;
  }[];
  creator: {
    wallet: string;
    launch_count: number;
    graduated_count: number;
    related_wallet_count: number;
    assessment: string;
    evidence: { note?: string };
  } | null;
  graduation: {
    status: string;
    destination_pool: string | null;
    pumpswap_available: boolean | null;
  } | null;
  pool: { pool_address: string; verified: boolean; quote_mint: string | null } | null;
}> {
  return getJson(`/api/v1/pumpfun/tokens/${encodeURIComponent(mint)}`);
}

export async function fetchCapitalStatus(): Promise<{
  model_version: string;
  authorizes_trade: boolean;
  live_trading_enabled: boolean;
  config: {
    enabled: boolean;
    reinvestment_fraction: string;
    daily_objective_pct: string;
    protected_reserve_usd: string;
    objective_is_aspiration: boolean;
  };
  accounting: Record<string, unknown>;
  daily: Record<string, unknown>;
  compounding_events: {
    realized_net_pnl_usd: string | null;
    reinvested_usd: string | null;
    compounded_capital_usd: string | null;
    used_unrealized: boolean;
    observed_at: string;
  }[];
  cashflows: {
    kind: string;
    amount_usd: string;
    trading_profit: boolean;
    book: string;
    chain: string | null;
    observed_at: string;
  }[];
  reservations: {
    idempotency_key: string;
    amount_usd: string;
    status: string;
    strategy_id: string | null;
    token: string | null;
  }[];
  deviations: {
    limit: string;
    observed: string;
    configured: string;
    observed_at: string;
  }[];
  empty_reason: string | null;
}> {
  return getJson("/api/v1/capital/status");
}
