import type { Metadata } from "next";
import { TerminalShell } from "@/components/TerminalShell";
import { fetchHealth } from "@/lib/api";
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

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const label = await healthLabel();
  return (
    <html lang="en">
      <body>
        <TerminalShell healthLabel={label}>{children}</TerminalShell>
      </body>
    </html>
  );
}
