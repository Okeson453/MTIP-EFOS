import type { Metadata } from "next";
import { Suspense } from "react";
import { Geist_Mono, Inter } from "next/font/google";
import { AppShell } from "@/components/shell/AppShell";
import { ToastProvider } from "@/components/ui/Toast";
import { fetchChainAnalytics, fetchDashboardStatus, fetchPublicConfig } from "@/lib/api";
import { ChainFilterProvider } from "@/lib/chain-filter";
import { SessionProvider } from "@/lib/session";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-sans" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "MTIP Obsidian Signal",
  description: "Meme Trader Intelligence Platform — institutional trading terminal",
  icons: { icon: "/favicon.svg" },
};

export const dynamic = "force-dynamic";

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  let mode = "paper";
  let alerts = 0;
  let mfaEnrolled = false;
  let chains: { slug: string; name: string; execution_supported: boolean }[] = [
    { slug: "solana", name: "Solana", execution_supported: true },
  ];
  try {
    const [dashboard, analytics, config] = await Promise.all([
      fetchDashboardStatus(),
      fetchChainAnalytics(),
      fetchPublicConfig(),
    ]);
    mode = dashboard.trading_mode || config.trading_mode || "paper";
    alerts = dashboard.alerts?.unacknowledged ?? 0;
    mfaEnrolled = Boolean(config.mfa_enrolled);
    chains = analytics.chains.map((chain) => ({
      slug: chain.slug,
      name: chain.name,
      execution_supported: chain.execution_supported,
    }));
  } catch {
    mode = "paper";
  }

  return (
    <html lang="en" data-appearance="dark" className={`${inter.variable} ${geistMono.variable}`}>
      <body className="font-sans">
        <SessionProvider>
          <ToastProvider>
            <Suspense fallback={null}>
              <ChainFilterProvider>
                <AppShell initialMode={mode} initialAlerts={alerts} chains={chains} mfaEnrolled={mfaEnrolled}>
                  {children}
                </AppShell>
              </ChainFilterProvider>
            </Suspense>
          </ToastProvider>
        </SessionProvider>
      </body>
    </html>
  );
}
