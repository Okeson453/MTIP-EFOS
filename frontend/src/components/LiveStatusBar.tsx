"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { DashboardStatus } from "@/lib/api";
import { formatDashboardMetric } from "@/lib/api";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

function wsUrl(): string {
  const base = apiBase();
  if (base.startsWith("https://")) {
    return `${base.replace("https://", "wss://")}/api/v1/dashboard/ws`;
  }
  return `${base.replace("http://", "ws://")}/api/v1/dashboard/ws`;
}

type Props = {
  initial: DashboardStatus | null;
  initialAlerts: number;
};

export function LiveStatusBar({ initial, initialAlerts }: Props) {
  const [status, setStatus] = useState<DashboardStatus | null>(initial);
  const [socketState, setSocketState] = useState("connecting");
  const [alertCount, setAlertCount] = useState(initial?.alerts.unacknowledged ?? initialAlerts);

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;
    let retry = 1000;
    let timer: number | undefined;

    const connect = () => {
      if (closed) {
        return;
      }
      setSocketState("connecting");
      socket = new WebSocket(wsUrl());
      socket.onopen = () => {
        retry = 1000;
        setSocketState("live");
      };
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as { type: string; data?: DashboardStatus };
          if (payload.type === "dashboard.snapshot" && payload.data) {
            setStatus(payload.data);
            setAlertCount(payload.data.alerts.unacknowledged);
          }
        } catch {
          setSocketState("error");
        }
      };
      socket.onclose = () => {
        if (closed) {
          return;
        }
        setSocketState("reconnecting");
        timer = window.setTimeout(connect, retry);
        retry = Math.min(retry * 2, 15000);
      };
      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();
    return () => {
      closed = true;
      if (timer) {
        window.clearTimeout(timer);
      }
      socket?.close();
    };
  }, []);

  const market = status?.market.reliable ? "reliable" : "unreliable";
  const agents = status?.agents.runtime_status ?? "unavailable";
  const health = status?.health.status ?? "unknown";
  const livePnl = formatDashboardMetric(status?.portfolio.live_pnl);

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-terminal-line px-4 py-2 md:px-6">
      <div className="flex flex-wrap gap-3 font-mono text-[11px] uppercase tracking-[0.12em] text-terminal-muted">
        <Link href="/scanner" className="hover:text-terminal-accent">
          market {market}
        </Link>
        <Link href="/agents" className="hover:text-terminal-accent">
          agents {agents}
        </Link>
        <Link href="/monitoring" className="hover:text-terminal-accent">
          health {health}
        </Link>
        <Link href="/portfolio" className="hover:text-terminal-accent">
          live PnL {livePnl}
        </Link>
        <span>ws {socketState}</span>
      </div>
      <Link href="/alerts" className="font-mono text-xs text-terminal-accent">
        alerts {alertCount}
      </Link>
    </div>
  );
}
