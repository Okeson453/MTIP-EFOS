"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LiveStatusBar } from "@/components/LiveStatusBar";
import type { DashboardStatus } from "@/lib/api";
import { NAV_SECTIONS } from "@/lib/nav";

type Props = {
  children: React.ReactNode;
  healthLabel: string;
  alertCount?: number;
  dashboard?: DashboardStatus | null;
};

export function TerminalShell({
  children,
  healthLabel,
  alertCount = 0,
  dashboard = null,
}: Props) {
  const pathname = usePathname();

  return (
    <div className="flex min-h-screen bg-terminal-bg text-terminal-text">
      <aside className="hidden w-72 shrink-0 border-r border-terminal-line bg-terminal-panel md:flex md:flex-col">
        <div className="border-b border-terminal-line px-5 py-4">
          <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-terminal-accent">MTIP</p>
          <h1 className="mt-1 text-lg font-semibold">Intelligence Terminal</h1>
          <p className="mt-1 font-mono text-xs text-terminal-muted">{healthLabel}</p>
        </div>
        <nav className="flex-1 overflow-y-auto px-2 py-3">
          {NAV_SECTIONS.map((section, index) => {
            const active = pathname === section.href;
            return (
              <Link
                key={section.id}
                href={section.href}
                className={`mb-0.5 flex items-center justify-between rounded px-3 py-2 text-sm ${
                  active ? "bg-terminal-line text-terminal-accent" : "text-terminal-muted hover:bg-terminal-line/60 hover:text-terminal-text"
                }`}
              >
                <span>
                  <span className="mr-2 font-mono text-[10px] text-terminal-muted">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  {section.label}
                </span>
              </Link>
            );
          })}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-terminal-line px-4 py-3 md:px-6">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-terminal-muted">
              Phase 14 · End-to-end and paper-trading validation
            </p>
            <p className="text-sm text-terminal-text">Institutional trading terminal</p>
          </div>
          <div className="text-right">
            <p className="font-mono text-xs text-terminal-muted">{healthLabel}</p>
          </div>
        </header>
        <LiveStatusBar initial={dashboard} initialAlerts={alertCount} />
        <div className="border-b border-terminal-line px-4 py-2 md:hidden">
          <label className="sr-only" htmlFor="mobile-nav">
            Navigate
          </label>
          <select
            id="mobile-nav"
            className="w-full rounded border border-terminal-line bg-terminal-panel px-3 py-2 text-sm"
            value={NAV_SECTIONS.some((section) => section.href === pathname) ? pathname : "/"}
            onChange={(event) => {
              window.location.href = event.target.value;
            }}
          >
            {NAV_SECTIONS.map((section) => (
              <option key={section.id} value={section.href}>
                {section.label}
              </option>
            ))}
          </select>
        </div>
        <main className="flex-1 px-4 py-6 md:px-6">{children}</main>
      </div>
    </div>
  );
}
