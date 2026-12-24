import type { Metadata } from "next";
import { TerminalShell } from "@/components/TerminalShell";
import { fetchAalStatus, fetchHealth } from "@/lib/api";
import "./globals.css";

export const metadata: Metadata = {
  title: "MTIP Terminal",
  description: "Meme Trader Intelligence Platform — institutional trading terminal",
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

async function alertCount(): Promise<number> {
  try {
    const status = await fetchAalStatus();
    return status.counts.unacknowledged;
  } catch {
    return 0;
  }
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const [label, alerts] = await Promise.all([healthLabel(), alertCount()]);
  return (
    <html lang="en">
      <body>
        <TerminalShell healthLabel={label} alertCount={alerts}>
          {children}
        </TerminalShell>
      </body>
    </html>
  );
}
