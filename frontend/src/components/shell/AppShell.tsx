"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { CommandPalette } from "@/components/shell/CommandPalette";
import { EmergencyModal } from "@/components/shell/EmergencyModal";
import { LiveActivationModal } from "@/components/shell/LiveActivationModal";
import { clientJson, wsProtocols, wsUrl } from "@/lib/client-api";
import { NAV_GROUPS } from "@/lib/nav";
import { useSession } from "@/lib/session";
import { useChainFilter } from "@/lib/chain-filter";
import { breadcrumbTrail } from "@/lib/ui-logic";

type DashboardStatus = {
  trading_mode?: string;
  alerts?: { unacknowledged?: number };
  health?: { status?: string; stale_workers?: string[] };
  market?: { heartbeat_ok?: boolean; reliable?: boolean };
};

type ChainOption = {
  slug: string;
  name: string;
  execution_supported: boolean;
};

type Props = {
  children: React.ReactNode;
  initialMode: string;
  initialAlerts: number;
  chains: ChainOption[];
  mfaEnrolled: boolean;
};

export function AppShell({ children, initialMode, initialAlerts, chains, mfaEnrolled }: Props) {
  const pathname = usePathname();
  const { session, signOut } = useSession();
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const [emergency, setEmergency] = useState(false);
  const [activation, setActivation] = useState(false);
  const [mode, setMode] = useState(initialMode);
  const [alerts, setAlerts] = useState(initialAlerts);
  const [socket, setSocket] = useState<"CONNECTED" | "DEGRADED" | "DISCONNECTED">("DISCONNECTED");
  const [health, setHealth] = useState("unknown");
  const [lastUpdate, setLastUpdate] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const { chain, setChain } = useChainFilter();
  const crumbs = breadcrumbTrail(pathname);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    let closed = false;
    let dashboard: WebSocket | null = null;
    let alertsSocket: WebSocket | null = null;
    const sockets = { dashboard: false, alerts: false };
    let retry: number | null = null;
    const connect = () => {
      if (!session?.token) {
        setSocket("DISCONNECTED");
        return;
      }
      dashboard = new WebSocket(wsUrl("/api/v1/dashboard/ws"), wsProtocols(session.token));
      alertsSocket = new WebSocket(wsUrl("/api/v1/aal/ws"), wsProtocols(session.token));
      const publish = () => {
        if (closed) {
          return;
        }
        if (sockets.dashboard && sockets.alerts) {
          setSocket("CONNECTED");
        } else if (sockets.dashboard || sockets.alerts) {
          setSocket("DEGRADED");
        } else {
          setSocket("DISCONNECTED");
        }
      };
      dashboard.onopen = () => {
        sockets.dashboard = true;
        publish();
      };
      alertsSocket.onopen = () => {
        sockets.alerts = true;
        publish();
      };
      dashboard.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as { type: string; data?: DashboardStatus };
          if (payload.type === "dashboard.snapshot" && payload.data) {
            if (payload.data.trading_mode) {
              setMode(payload.data.trading_mode);
            }
            if (typeof payload.data.alerts?.unacknowledged === "number") {
              setAlerts(payload.data.alerts.unacknowledged);
            }
            if (payload.data.health?.status) {
              setHealth(payload.data.health.status);
            }
            setLastUpdate(Date.now());
            publish();
          }
          if (payload.type === "dashboard.error") {
            setSocket("DEGRADED");
          }
        } catch {
          setSocket("DEGRADED");
        }
      };
      dashboard.onclose = () => {
        sockets.dashboard = false;
        publish();
        if (!closed && retry === null) {
          retry = window.setTimeout(() => {
            retry = null;
            connect();
          }, 4000);
        }
      };
      alertsSocket.onclose = () => {
        sockets.alerts = false;
        publish();
      };
      dashboard.onerror = () => setSocket("DEGRADED");
      alertsSocket.onerror = () => setSocket("DEGRADED");
    };
    connect();
    const timer = window.setInterval(() => {
      if (sockets.dashboard) {
        return;
      }
      void clientJson<DashboardStatus>("/api/v1/dashboard/status")
        .then((payload) => {
          if (payload.trading_mode) {
            setMode(payload.trading_mode);
          }
          if (payload.health?.status) {
            setHealth(payload.health.status);
          }
          setLastUpdate(Date.now());
        })
        .catch(() => setSocket((current) => (current === "CONNECTED" ? "DEGRADED" : current)));
    }, 15000);
    const staleTimer = window.setInterval(() => setNow(Date.now()), 5000);
    return () => {
      closed = true;
      window.clearInterval(timer);
      window.clearInterval(staleTimer);
      if (retry !== null) {
        window.clearTimeout(retry);
      }
      dashboard?.close();
      alertsSocket?.close();
    };
  }, [session?.token]);

  const stale = lastUpdate !== null && now - lastUpdate > 30000;
  const modeLabel = useMemo(() => {
    if (mode === "live") {
      return "LIVE";
    }
    if (mode === "emergency_suspension") {
      return "EMERGENCY STOP";
    }
    if (mode === "shadow") {
      return "SHADOW";
    }
    return "PAPER";
  }, [mode]);

  const modeClass =
    mode === "live"
      ? "bg-up text-black border-up"
      : mode === "emergency_suspension"
        ? "bg-destructive text-white border-destructive"
        : mode === "shadow"
          ? "text-primary border-primary/50"
          : "text-warn border-warn/40";

  const chainHref = (href: string) => {
    const filtered = new Set(["/", "/market/scanner", "/market/launches", "/market/directory", "/wallets", "/opportunities", "/infrastructure/chains"]);
    if (chain === "all" || !filtered.has(href)) {
      return href;
    }
    return `${href}?chain=${encodeURIComponent(chain)}`;
  };

  const nav = (
    <nav className="flex-1 overflow-y-auto px-2 py-3">
      {NAV_GROUPS.map((group) => (
        <div key={group.id} className="mb-4">
          {!collapsed ? (
            <p className="px-2 pb-1 font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground">{group.label}</p>
          ) : null}
          {group.items.map((item) => {
            const active = pathname === item.href || (item.href !== "/" && pathname.startsWith(`${item.href}/`));
            return (
              <Link
                key={item.href}
                href={chainHref(item.href)}
                onClick={() => setDrawer(false)}
                className={`mb-0.5 block rounded px-2 py-2 text-sm ${active ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-secondary hover:text-foreground"}`}
                title={item.label}
              >
                {collapsed ? item.label.slice(0, 1) : item.label}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside
        className={`hidden shrink-0 border-r border-border bg-sidebar lg:flex lg:flex-col ${collapsed ? "w-16" : "w-60"}`}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-3">
          {!collapsed ? (
            <div>
              <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-primary">MTIP</p>
              <p className="text-sm font-medium">Obsidian Signal</p>
            </div>
          ) : (
            <span className="font-mono text-xs text-primary">M</span>
          )}
          <button type="button" className="rounded border border-border px-2 py-1 text-xs" onClick={() => setCollapsed((value) => !value)}>
            {collapsed ? ">" : "<"}
          </button>
        </div>
        {nav}
      </aside>

      {drawer ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button type="button" className="absolute inset-0 bg-black/70" aria-label="Close navigation" onClick={() => setDrawer(false)} />
          <aside
            className="relative z-10 flex h-full w-72 max-w-[85vw] flex-col border-r border-border bg-sidebar"
            style={{ background: "var(--sidebar)" }}
          >
            <div className="flex h-14 items-center justify-between border-b border-border px-3">
              <p className="text-sm font-medium">MTIP</p>
              <button type="button" className="rounded border border-border px-2 py-1 text-xs" onClick={() => setDrawer(false)}>
                Close
              </button>
            </div>
            {nav}
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex min-h-14 flex-wrap items-center gap-2 border-b border-border bg-background/95 px-3 py-2 backdrop-blur">
          <button type="button" className="rounded border border-border px-2 py-1 text-xs lg:hidden" onClick={() => setDrawer(true)}>
            Menu
          </button>
          <button
            type="button"
            className="hidden min-w-0 flex-1 rounded border border-border bg-card px-3 py-1.5 text-left text-sm text-muted-foreground sm:block"
            onClick={() => setPalette(true)}
          >
            Search routes, tokens, wallets, agents, clusters
            <span className="float-right font-mono text-[11px]">Ctrl K</span>
          </button>
          <button type="button" className="rounded border border-border px-2 py-1 text-xs sm:hidden" onClick={() => setPalette(true)}>
            Search
          </button>
          <label className="sr-only" htmlFor="chain-selector">
            Chain
          </label>
          <select
            id="chain-selector"
            className="max-w-28 rounded border border-border bg-card px-2 py-1.5 font-mono text-xs sm:max-w-36"
            value={chain}
            onChange={(event) => setChain(event.target.value)}
          >
            <option value="all">All chains</option>
            {chains.map((item) => (
              <option key={item.slug} value={item.slug}>
                {item.name}
                {item.execution_supported ? "" : " · reachability"}
              </option>
            ))}
          </select>
          <span className="rounded border border-border px-2 py-1 font-mono text-[11px]">
            WS {socket}
            {stale ? " · STALE" : ""}
          </span>
          <span className="hidden rounded border border-border px-2 py-1 font-mono text-[11px] lg:inline">health {health}</span>
          <span className="hidden rounded border border-border px-2 py-1 font-mono text-[11px] xl:inline">
            wallet {session ? "session" : "signed out"}
          </span>
          <span className={`rounded border px-2 py-1 font-mono text-[11px] font-semibold ${modeClass}`}>{modeLabel}</span>
          <button
            type="button"
            className="rounded bg-destructive px-2 py-1 text-xs font-medium text-white"
            onClick={() => setEmergency(true)}
          >
            Emergency
          </button>
          <Link href="/alerts" className="rounded border border-border px-2 py-1 font-mono text-xs">
            Alerts {alerts}
          </Link>
          <div className="relative hidden sm:block">
            <Link href={session ? "/settings" : "/login"} className="rounded border border-border px-2 py-1 text-xs">
              {session ? session.email : "Sign in"}
            </Link>
          </div>
          <span className="hidden font-mono text-[11px] text-muted-foreground xl:inline">
            MFA {mfaEnrolled ? "enrolled" : "not enrolled"}
          </span>
          {session ? (
            <button type="button" className="hidden text-xs text-muted-foreground md:inline" onClick={signOut}>
              Sign out
            </button>
          ) : null}
          <button type="button" className="hidden text-xs text-primary xl:inline" onClick={() => setActivation(true)}>
            Live gate
          </button>
        </header>
        {mode === "live" ? (
          <div className="border-b border-up bg-up px-3 py-2 text-sm font-semibold text-black" role="status">
            LIVE trading environment. Orders can create real exposure only after risk authorization and signer gates.
          </div>
        ) : null}
        {mode === "emergency_suspension" ? (
          <div className="border-b border-destructive bg-destructive px-3 py-2 text-sm font-semibold text-white" role="status">
            Emergency stop is active. New entries are blocked. Protective position management remains subject to risk checks.
          </div>
        ) : null}
        {mode !== "live" && mode !== "emergency_suspension" ? (
          <div className="border-b border-border px-3 py-1.5 font-mono text-[11px] text-warn" role="status">
            PAPER book. Figures on this terminal are not live realized profit.
            {stale ? " Dashboard data is stale." : ""}
          </div>
        ) : null}
        <nav aria-label="Breadcrumb" className="flex flex-wrap gap-2 border-b border-border px-3 py-2 text-xs text-muted-foreground md:px-6">
          {crumbs.map((crumb, index) => (
            <span key={crumb.href}>
              {index > 0 ? <span className="mr-2">/</span> : null}
              {crumb.navigable ? (
                <Link href={crumb.href} className="hover:text-foreground">
                  {crumb.label}
                </Link>
              ) : (
                <span>{crumb.label}</span>
              )}
            </span>
          ))}
          {chain !== "all" ? <span className="font-mono text-primary">chain {chain}</span> : null}
        </nav>
        <main className="min-w-0 flex-1 px-3 py-5 md:px-6">{children}</main>
      </div>

      <CommandPalette open={palette} onClose={() => setPalette(false)} />
      <EmergencyModal open={emergency} onClose={() => setEmergency(false)} />
      <LiveActivationModal open={activation} onClose={() => setActivation(false)} />
    </div>
  );
}
