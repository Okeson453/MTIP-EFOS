import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const navSource = readFileSync(new URL("../src/lib/nav.ts", import.meta.url), "utf8");

test("terminal exposes the six Obsidian Signal navigation groups", () => {
  const labels = [
    "Executive Overview",
    "Alerts Center",
    "Live Token Scanner",
    "Token Directory",
    "New Launches",
    "Pump.fun Intelligence",
    "Whale Tracker",
    "Narrative Hunter",
    "Predictive Intelligence",
    "Adversarial Detection",
    "Token Security MCIE",
    "Pairs & Liquidity",
    "Smart-Money Tracker",
    "Wallet Onboarding",
    "Watchlists",
    "Wallet Clusters",
    "Opportunity Board",
    "Six-Agent Command Center",
    "Strategies",
    "Backtesting Lab",
    "Paper Trading",
    "Position Management",
    "Live Execution & Orders",
    "Portfolio & Accounting TAE",
    "Risk Console RME",
    "Multi-Chain & RPC",
    "System Health",
    "Audit Logs SHA-256",
    "Settings & Admin",
  ];
  for (const label of labels) {
    assert.match(navSource, new RegExp(label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  }
  assert.equal(labels.length, 29);
});

test("navigation source contains no fabricated market figures", () => {
  assert.doesNotMatch(navSource, /\$[0-9]/);
  assert.doesNotMatch(navSource, /PnL\s*[:=]\s*[0-9]/i);
});

test("honesty copy refuses fabricated live results", () => {
  assert.match(navSource, /Paper and shadow PnL are never shown as live realized profit/);
  assert.match(navSource, /Simulated results are never live realized profit/);
  assert.match(navSource, /Telegram stays unconfigured until bot credentials are set/);
  assert.match(navSource, /Unrealized gains and incomplete history never qualify a wallet/);
  assert.match(navSource, /Secrets stay masked/);
  assert.match(navSource, /Exposure is never fabricated/);
});
