import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const navSource = readFileSync(new URL("../src/lib/nav.ts", import.meta.url), "utf8");

test("terminal exposes all 23 navigation sections", () => {
  const labels = [
    "Overview Dashboard",
    "Live Token Scanner",
    "New Token Launches",
    "Token Security Intelligence",
    "Smart-Money Tracker",
    "Wallet Intelligence",
    "Wallet Relationship Graph",
    "Trader Rankings",
    "Strategy Management",
    "Autonomous Trading",
    "Open Positions",
    "Trade History",
    "Portfolio Management",
    "Performance Analytics",
    "Risk Management",
    "Historical Backtesting",
    "Paper Trading",
    "Multi-Chain Analytics",
    "Agent Monitoring",
    "Alerts Center",
    "Audit Logs",
    "System Health",
    "System Configuration",
  ];
  for (const label of labels) {
    assert.match(navSource, new RegExp(label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  }
  assert.equal(labels.length, 23);
});

test("navigation source contains no fabricated market figures", () => {
  assert.doesNotMatch(navSource, /\$[0-9]/);
  assert.doesNotMatch(navSource, /PnL\s*[:=]\s*[0-9]/i);
});

test("scanner and launches stay wired to live ingestion copy", () => {
  assert.match(navSource, /explicitly unverified results/);
  assert.match(navSource, /Adapter health appears after the ingestion worker/);
});

test("phase 13 sections stay wired to live aggregation copy", () => {
  assert.match(navSource, /ingested token\/pair\/launch counts/);
  assert.match(navSource, /Secrets stay masked/);
});

test("HTIS sections refuse fabricated wallet performance", () => {
  assert.match(navSource, /Unrealized gains and incomplete history never qualify a wallet/);
  assert.match(navSource, /Unrealized gains are excluded/);
});

test("WIE graph refuses fabricated relationships", () => {
  assert.match(navSource, /observed chain evidence/);
  assert.match(navSource, /verified, probable, and weak confidence filters/);
});

test("MSE strategy management refuses small-sample ranking", () => {
  assert.match(navSource, /insufficient-sample until out-of-sample evidence is large enough/);
  assert.match(navSource, /fail-closed opportunity scores/);
});

test("MAE monitoring refuses placeholder agent outputs", () => {
  assert.match(navSource, /Placeholder outputs are never shown/);
  assert.match(navSource, /Suspended proposals are not fabricated/);
});

test("RME risk management refuses fabricated exposure", () => {
  assert.match(navSource, /Exposure is never fabricated/);
  assert.match(navSource, /signer readiness/);
});

test("HRE backtesting and paper trading refuse live PnL labeling", () => {
  assert.match(navSource, /Simulated results are never live realized profit/);
  assert.match(navSource, /Paper and shadow PnL are never shown as live realized profit/);
});

test("MLE positions and history refuse paper fills as live trades", () => {
  assert.match(navSource, /Paper positions are labeled paper and are not live fills/);
  assert.match(navSource, /Paper fills stay on the paper ledger/);
  assert.match(navSource, /Paper and shadow books stay labeled/);
});

test("TAE analytics refuse blended or fabricated PnL", () => {
  assert.match(navSource, /Paper, shadow, and simulated PnL are never live profit/);
  assert.match(navSource, /unavailable, unconfigured, or insufficient_sample/);
});

test("AAL alerts refuse fabricated Telegram receipts", () => {
  assert.match(navSource, /Telegram stays unconfigured until bot credentials are set/);
  assert.match(navSource, /SHA-256 audit trail with chain verification/);
});
