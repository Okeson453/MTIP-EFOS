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

function apiBase(): string {
  if (typeof window === "undefined") {
    return process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  }
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${apiBase()}${path}`, {
    cache: "no-store",
    headers: { Accept: "application/json" },
  });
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

export async function fetchPublicConfig(): Promise<Record<string, unknown>> {
  return getJson<Record<string, unknown>>("/api/v1/system/config");
}

export async function fetchPortfolio(): Promise<{
  pnl: null;
  pnl_available: boolean;
  empty_reason: string;
  positions: number;
}> {
  return getJson("/api/v1/portfolio");
}

export async function fetchAgentStatus(): Promise<{
  agents: { name: string; status: string; phase: number }[];
  empty_reason: string;
}> {
  return getJson("/api/v1/agents/status");
}
