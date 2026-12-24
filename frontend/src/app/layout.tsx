import type { Metadata } from "next";
import { TerminalShell } from "@/components/TerminalShell";
import { fetchDashboardStatus, fetchHealth } from "@/lib/api";
import "./globals.css";

export const metadata: Metadata = {
  title: "MTIP Terminal",
  description: "Meme Trader Intelligence Platform — institutional trading terminal",
  icons: { icon: "/favicon.svg" },
};

export const dynamic = "force-dynamic";

async function healthLabel(): Promise<string> {
  try {
    const health = await fetchHealth();
    return `${health.service} ${health.version} · ${health.status}`;
  } catch {
    return "API unreachable";
  }
}

async function dashboardStatus() {
  try {
    return await fetchDashboardStatus();
  } catch {
    return null;
  }
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const [label, dashboard] = await Promise.all([healthLabel(), dashboardStatus()]);
  return (
    <html lang="en">
      <body>
        <TerminalShell
          healthLabel={label}
          alertCount={dashboard?.alerts.unacknowledged ?? 0}
          dashboard={dashboard}
        >
          {children}
        </TerminalShell>
      </body>
    </html>
  );
}
