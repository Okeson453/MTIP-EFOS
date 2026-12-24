export type NavSection = {
  href: string;
  id: string;
  label: string;
  phase: number;
  summary: string;
  emptyReason: string;
};

export const NAV_SECTIONS: NavSection[] = [
  {
    href: "/",
    id: "overview",
    label: "Overview Dashboard",
    phase: 1,
    summary: "Live platform health, adapter integrity, and ingested market records.",
    emptyReason: "Market tiles stay empty until the ingestion worker persists live provider data.",
  },
  {
    href: "/scanner",
    id: "scanner",
    label: "Live Token Scanner",
    phase: 3,
    summary: "Live MCIE scanner with prices, volume, holder concentration, screening verdicts, and fail-closed opportunity scores.",
    emptyReason: "No MCIE assessments yet. The scanner shows only live verified or explicitly unverified results.",
  },
  {
    href: "/launches",
    id: "launches",
    label: "New Token Launches",
    phase: 3,
    summary: "Launchpad monitoring with migration status and MCIE screening verdicts.",
    emptyReason: "No launch events are recorded yet.",
  },
  {
    href: "/security",
    id: "security",
    label: "Token Security Intelligence",
    phase: 3,
    summary: "Mint/freeze authority, LP lock, holder concentration, and sellability.",
    emptyReason: "Security assessments appear only after MCIE verification. Unverified checks stay unverified.",
  },
  {
    href: "/smart-money",
    id: "smart-money",
    label: "Smart-Money Tracker",
    phase: 4,
    summary: "Qualified profitable wallets and their reconstructed activity.",
    emptyReason: "No wallets currently qualify from complete realized reconstruction. Unrealized gains and incomplete history never qualify a wallet.",
  },
  {
    href: "/wallets",
    id: "wallets",
    label: "Wallet Intelligence",
    phase: 5,
    summary: "Wallet onboarding, classification, historical performance, clusters, and reputation.",
    emptyReason: "No reconstructed wallet profiles yet. Incomplete history stays marked incomplete.",
  },
  {
    href: "/graph",
    id: "graph",
    label: "Wallet Relationship Graph",
    phase: 5,
    summary: "Interactive wallet graph with verified, probable, and weak confidence filters.",
    emptyReason: "No wallet relationships have been persisted from observed chain evidence yet.",
  },
  {
    href: "/traders",
    id: "traders",
    label: "Trader Rankings",
    phase: 4,
    summary: "Rankings based on realized, fee-aware performance.",
    emptyReason: "Trader rankings require reconstructed realized PnL. Unrealized gains are excluded.",
  },
  {
    href: "/strategies",
    id: "strategies",
    label: "Strategy Management",
    phase: 6,
    summary: "Smart-money, independent, and hybrid strategy configuration, regime, comparison, and signals.",
    emptyReason: "Strategy rows appear after the MSE worker or API registers the three quantitative families. Ranks stay insufficient-sample until out-of-sample evidence is large enough.",
  },
  {
    href: "/trading",
    id: "trading",
    label: "Autonomous Trading",
    phase: 10,
    summary:
      "Operational mode, live-readiness gate, emergency suspension, agent handoff, and MLE execution status.",
    emptyReason:
      "Trade proposals appear only after a live MAE handoff. Suspended proposals are not fabricated. Live broadcast stays blocked in paper mode.",
  },
  {
    href: "/positions",
    id: "positions",
    label: "Open Positions",
    phase: 10,
    summary: "Open live positions from the MLE ledger. Paper positions stay labeled paper.",
    emptyReason: "No live positions are open. Paper positions are labeled paper and are not live fills.",
  },
  {
    href: "/history",
    id: "history",
    label: "Trade History",
    phase: 10,
    summary: "Live orders, receipts, and transaction signatures from MLE.",
    emptyReason: "No live orders are recorded. Paper fills stay on the paper ledger.",
  },
  {
    href: "/portfolio",
    id: "portfolio",
    label: "Portfolio Management",
    phase: 11,
    summary:
      "Live, paper, and shadow capital from TAE. Simulated results are never shown as live profit.",
    emptyReason:
      "Live portfolio value stays unavailable until live capital and verified fills exist. Paper and shadow books stay labeled.",
  },
  {
    href: "/analytics",
    id: "analytics",
    label: "Performance Analytics",
    phase: 11,
    summary:
      "Fail-closed TAE performance, costs, slippage, and attribution across live, paper, shadow, and simulated books.",
    emptyReason:
      "Analytics stay unavailable, unconfigured, or insufficient_sample until verified fills and capital exist. Paper, shadow, and simulated PnL are never live profit.",
  },
  {
    href: "/risk",
    id: "risk",
    label: "Risk Management",
    phase: 8,
    summary:
      "Deterministic limits, live-readiness gate, exposure, stop rules, signer readiness, and emergency suspension.",
    emptyReason: "Risk assessments appear after the RME worker records a deterministic decision. Exposure is never fabricated.",
  },
  {
    href: "/backtesting",
    id: "backtesting",
    label: "Historical Backtesting",
    phase: 9,
    summary: "Replay, walk-forward, Monte Carlo, and regime evaluation from persisted history.",
    emptyReason: "No backtests have been run. Simulated results are never live realized profit.",
  },
  {
    href: "/paper",
    id: "paper",
    label: "Paper Trading",
    phase: 9,
    summary: "Paper execution against real market data with independent accounting and a shadow portfolio.",
    emptyReason: "Paper trading is active. Paper and shadow PnL are never shown as live realized profit.",
  },
  {
    href: "/chains",
    id: "chains",
    label: "Multi-Chain Analytics",
    phase: 2,
    summary:
      "Supported networks, adapter health, ingested token/pair/launch counts, and fail-closed volume. Solana is the production priority.",
    emptyReason: "Adapter health appears after the ingestion worker completes a live probe cycle.",
  },
  {
    href: "/agents",
    id: "agents",
    label: "Agent Monitoring",
    phase: 7,
    summary: "Scout, Filter, Analyst, Risk, Executor, and Logger status, provenance, and costs.",
    emptyReason: "Agent decisions appear after the MAE worker completes a live cycle. Placeholder outputs are never shown.",
  },
  {
    href: "/alerts",
    id: "alerts",
    label: "Alerts Center",
    phase: 12,
    summary: "Dashboard, WebSocket, and Telegram notifications with acknowledgement workflow.",
    emptyReason:
      "No alerts have been recorded yet. Telegram stays unconfigured until bot credentials are set.",
  },
  {
    href: "/audit",
    id: "audit",
    label: "Audit Logs",
    phase: 1,
    summary: "Tamper-evident SHA-256 audit trail with chain verification.",
    emptyReason: "Audit events appear as the platform records real activity.",
  },
  {
    href: "/monitoring",
    id: "monitoring",
    label: "System Health",
    phase: 12,
    summary: "Worker heartbeat freshness, outage detection, and AAL monitoring.",
    emptyReason: "Heartbeat status appears after workers publish Redis health keys.",
  },
  {
    href: "/settings",
    id: "settings",
    label: "System Configuration",
    phase: 3,
    summary:
      "Live trading mode, MFA, treasury policy, deployment readiness, risk defaults, and masked integration status.",
    emptyReason: "Configuration is loaded from live operational settings. Secrets stay masked.",
  },
];

export function sectionByHref(href: string): NavSection | undefined {
  return NAV_SECTIONS.find((section) => section.href === href);
}
