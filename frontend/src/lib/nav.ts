export type NavItem = {
  href: string;
  label: string;
};

export type NavGroup = {
  id: string;
  label: string;
  items: NavItem[];
};

export const NAV_GROUPS: NavGroup[] = [
  {
    id: "command",
    label: "Command",
    items: [
      { href: "/", label: "Executive Overview" },
      { href: "/alerts", label: "Alerts Center" },
    ],
  },
  {
    id: "market",
    label: "Market Intelligence",
    items: [
      { href: "/market/scanner", label: "Live Token Scanner" },
      { href: "/market/directory", label: "Token Directory" },
      { href: "/market/launches", label: "New Launches" },
      { href: "/market/pumpfun", label: "Pump.fun Intelligence" },
      { href: "/market/whales", label: "Whale Tracker" },
      { href: "/market/narratives", label: "Narrative Hunter" },
      { href: "/market/predictive", label: "Predictive Intelligence" },
      { href: "/market/adversarial", label: "Adversarial Detection" },
      { href: "/market/specialists", label: "Specialist Intelligence" },
      { href: "/market/security", label: "Token Security MCIE" },
      { href: "/market/pairs", label: "Pairs & Liquidity" },
      { href: "/market/multichain", label: "Cross-Chain Intelligence" },
    ],
  },
  {
    id: "wallets",
    label: "Wallet & Graph",
    items: [
      { href: "/wallets", label: "Smart-Money Tracker" },
      { href: "/wallets/new", label: "Wallet Onboarding" },
      { href: "/wallets/watchlists", label: "Watchlists" },
      { href: "/wallets/clusters", label: "Wallet Clusters" },
      { href: "/copytrade", label: "Copy Trading" },
    ],
  },
  {
    id: "quant",
    label: "Quantitative & AI",
    items: [
      { href: "/opportunities", label: "Opportunity Board" },
      { href: "/agents", label: "Six-Agent Command Center" },
      { href: "/strategies", label: "Strategies" },
      { href: "/backtesting", label: "Backtesting Lab" },
    ],
  },
  {
    id: "execution",
    label: "Execution & Books",
    items: [
      { href: "/paper-trading", label: "Paper Trading" },
      { href: "/positions", label: "Position Management" },
      { href: "/profit", label: "Adaptive Profit Capture" },
      { href: "/momentum", label: "Momentum Continuation" },
      { href: "/execution", label: "Live Execution & Orders" },
      { href: "/portfolio", label: "Portfolio & Accounting TAE" },
    ],
  },
  {
    id: "infra",
    label: "Infrastructure & Governance",
    items: [
      { href: "/risk", label: "Risk Console RME" },
      { href: "/infrastructure/chains", label: "Multi-Chain & RPC" },
      { href: "/infrastructure/health", label: "System Health" },
      { href: "/governance/audit", label: "Audit Logs SHA-256" },
      { href: "/settings", label: "Settings & Admin" },
    ],
  },
];

export const NAV_ITEMS = NAV_GROUPS.flatMap((group) => group.items);

export const HONESTY_COPY = {
  paper: "Paper and shadow PnL are never shown as live realized profit.",
  simulated: "Simulated results are never live realized profit.",
  telegram: "Telegram stays unconfigured until bot credentials are set.",
  wallets: "Unrealized gains and incomplete history never qualify a wallet.",
  graph: "Relationships come from observed chain evidence only.",
  scores: "Opportunity scores stay fail-closed when security or market data is unverified.",
  agents: "Placeholder outputs are never shown. Suspended proposals are not fabricated.",
  exposure: "Exposure is never fabricated.",
  secrets: "Secrets stay masked.",
};
