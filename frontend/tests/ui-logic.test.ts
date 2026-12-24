import assert from "node:assert/strict";
import test from "node:test";
import {
  apiErrorMessage,
  breadcrumbTrail,
  emergencyConfirmReady,
  filterByChain,
  holderSharePct,
  numericChartPoints,
  isForbidden,
  liveActivationReady,
  liveBroadcastAllowed,
  paginate,
  searchHits,
  sortRows,
} from "../src/lib/ui-logic.ts";

test("chain filter keeps every row for all chains and scopes a selected chain", () => {
  const rows = [
    { chain: "solana", id: "1" },
    { chain: "base", id: "2" },
    { chain: "solana", id: "3" },
  ];
  assert.equal(filterByChain(rows, "all").length, 3);
  assert.deepEqual(
    filterByChain(rows, "solana").map((row) => row.id),
    ["1", "3"],
  );
});

test("table sorting orders numeric and text columns", () => {
  const rows = [
    { symbol: "bbb", score: "2" },
    { symbol: "aaa", score: "10" },
    { symbol: "ccc", score: null },
  ];
  assert.deepEqual(
    sortRows(rows, "score", "asc").map((row) => row.symbol),
    ["bbb", "aaa", "ccc"],
  );
  assert.deepEqual(
    sortRows(rows, "symbol", "desc").map((row) => row.symbol),
    ["ccc", "bbb", "aaa"],
  );
});

test("table pagination returns the requested page and clamps overflow", () => {
  const rows = Array.from({ length: 30 }, (_, index) => index + 1);
  const first = paginate(rows, 1, 25);
  assert.equal(first.rows.length, 25);
  assert.equal(first.pages, 2);
  const second = paginate(rows, 2, 25);
  assert.deepEqual(second.rows, [26, 27, 28, 29, 30]);
  assert.equal(paginate(rows, 9, 25).page, 2);
});

test("Cmd-K search matches labels and keeps the full list for an empty query", () => {
  const hits = [
    { label: "Cluster alpha" },
    { label: "Strategy hybrid-intelligence" },
    { label: "Position BONK" },
  ];
  assert.equal(searchHits(hits, "").length, 3);
  assert.deepEqual(
    searchHits(hits, "strategy").map((hit) => hit.label),
    ["Strategy hybrid-intelligence"],
  );
});

test("emergency suspension confirmation requires a reason", () => {
  assert.equal(emergencyConfirmReady("  "), false);
  assert.equal(emergencyConfirmReady("ab"), false);
  assert.equal(emergencyConfirmReady("halt entries"), true);
});

test("live activation confirmation stays fail-closed until every gate is present", () => {
  assert.equal(liveActivationReady({ ready: false, confirmation: "ACTIVATE LIVE TRADING", mfa: "123456" }), false);
  assert.equal(liveActivationReady({ ready: true, confirmation: "activate", mfa: "123456" }), false);
  assert.equal(liveActivationReady({ ready: true, confirmation: "ACTIVATE LIVE TRADING", mfa: "123" }), false);
  assert.equal(liveActivationReady({ ready: true, confirmation: "ACTIVATE LIVE TRADING", mfa: "123456" }), true);
});

test("live broadcast gate stays disabled while readiness is false", () => {
  assert.equal(liveBroadcastAllowed(false, "proposal-1"), false);
  assert.equal(liveBroadcastAllowed(true, null), false);
  assert.equal(liveBroadcastAllowed(true, "proposal-1"), true);
});

test("API client helpers surface blocked reasons and 403 state", () => {
  assert.equal(apiErrorMessage(409, { blocked_reasons: ["paper_mode_does_not_broadcast"] }, "/api/v1/mle/execute"), "paper_mode_does_not_broadcast");
  assert.equal(apiErrorMessage(500, {}, "/metrics"), "/metrics failed with 500");
  assert.equal(isForbidden(403), true);
  assert.equal(isForbidden(401), false);
});

test("chain filter defaults to all when the selector is empty", () => {
  const rows = [{ chain: "solana" }, { chain: "base" }];
  assert.equal(filterByChain(rows, "").length, 2);
});

test("holder shares convert persisted fractions into percentages", () => {
  assert.equal(holderSharePct("0.25"), 25);
  assert.ok(Math.abs((holderSharePct("0.464309550132871") ?? 0) - 46.4309550132871) < 1e-9);
  assert.equal(holderSharePct("12.5"), 12.5);
  assert.equal(holderSharePct("nope"), null);
});

test("numeric chart points keep only persisted finite metrics", () => {
  assert.deepEqual(
    numericChartPoints({ windows: 6, pnl: null, nested: { closed_trades: "3" }, label: "simulated" }),
    [
      { label: "windows", value: 6 },
      { label: "pnl", value: null, state: "unavailable" },
      { label: "nested.closed_trades", value: 3 },
    ],
  );
});

test("breadcrumbs include overview and nested detail segments", () => {
  assert.deepEqual(breadcrumbTrail("/wallets/clusters/abc"), [
    { href: "/", label: "Overview", navigable: true },
    { href: "/wallets", label: "wallets", navigable: true },
    { href: "/wallets/clusters", label: "clusters", navigable: true },
    { href: "/wallets/clusters/abc", label: "abc", navigable: true },
  ]);
  assert.equal(breadcrumbTrail("/market/tokens/solana/mint")[1].navigable, false);
});
