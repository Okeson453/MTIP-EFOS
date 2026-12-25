import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { API, authHeaders, ownerLogin, signIn } from "./auth.mjs";

const ARTIFACTS = "/opt/cursor/artifacts";
mkdirSync(ARTIFACTS, { recursive: true });

const ROUTES = [
  ["/", "Executive Overview"],
  ["/market/scanner", "Live Token Scanner"],
  ["/market/directory", "Token Directory"],
  ["/market/launches", "New Token Launches"],
  ["/market/security", "Token Security Intelligence"],
  ["/market/pairs", "Pairs"],
  ["/wallets", "Smart-Money Tracker"],
  ["/wallets/new", "Wallet Onboarding"],
  ["/wallets/import", "Wallet import"],
  ["/wallets/watchlists", "Watchlists"],
  ["/wallets/clusters", "Wallet Relationship Graph"],
  ["/opportunities", "Opportunity Intelligence Board"],
  ["/agents", "Six-Agent Command Center"],
  ["/risk", "Risk Console RME"],
  ["/strategies", "Strategy Management"],
  ["/backtesting", "Historical Backtesting Lab"],
  ["/paper-trading", "Paper Trading"],
  ["/execution", "Live Execution and Orders"],
  ["/portfolio", "Portfolio and Accounting TAE"],
  ["/infrastructure/chains", "Multi-Chain and RPC"],
  ["/alerts", "Alerts Center"],
  ["/infrastructure/health", "System Health"],
  ["/governance/audit", "Audit Logs"],
  ["/settings", "System Configuration"],
  ["/login", "Operator Sign-In"],
];

async function assertNoOverflow(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

test.describe("Obsidian Signal redesign", () => {
  test.beforeEach(async ({ page }) => {
    await signIn(page);
  });

  test("primary routes render without page errors", async ({ page }) => {
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") {
        errors.push(message.text());
      }
    });
    await page.setViewportSize({ width: 1440, height: 900 });
    for (const [route, heading] of ROUTES) {
      await page.goto(route);
      await expect(page.getByRole("heading", { name: heading }).first()).toBeVisible();
      await assertNoOverflow(page);
    }
    for (const viewport of [
      { width: 1024, height: 768 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      for (const route of ["/", "/market/scanner", "/wallets", "/opportunities", "/portfolio", "/risk", "/execution"]) {
        await page.goto(route);
        await assertNoOverflow(page);
      }
    }
    expect(errors.filter((item) => !/websocket|WebSocket|favicon/i.test(item))).toEqual([]);
  });

  test("command palette, emergency modal, and live activation ceremony", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Search routes, tokens, wallets, agents/ }).click();
    await expect(page.getByRole("dialog", { name: "Command palette" })).toBeVisible();
    await page.keyboard.press("Control+K");
    await page.screenshot({ path: `${ARTIFACTS}/ui-cmd-k-palette.png` });
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: "Command palette" })).toHaveCount(0);

    await page.getByRole("button", { name: "Emergency" }).click();
    await expect(page.getByRole("dialog", { name: "Emergency suspension confirmation" })).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/ui-risk-console-modal.png` });
    await page.getByRole("button", { name: "Cancel" }).click();

    await page.getByRole("button", { name: "Live gate" }).click();
    await expect(page.getByRole("dialog", { name: "Owner live activation ceremony" })).toBeVisible();
    await expect(page.getByText(/LIVE EXECUTION BLOCKED|ready: false|Loading readiness/)).toBeVisible();
    await page.getByRole("button", { name: "Cancel" }).click();
  });

  test("detail routes stay reachable and overflow-free", async ({ page, request }) => {
    async function liveDetails() {
      const sessionToken = await ownerLogin(request);
      const headers = authHeaders(sessionToken);
      const scanner = await request.get(`${API}/api/v1/mcie/scanner`, { headers });
      const pairs = await request.get(`${API}/api/v1/pairs`, { headers });
      const rankings = await request.get(`${API}/api/v1/htis/rankings`, { headers });
      const opportunities = await request.get(`${API}/api/v1/mse/opportunities`, { headers });
      const clusters = await request.get(`${API}/api/v1/wie/clusters`, { headers });
      const strategies = await request.get(`${API}/api/v1/mse/strategies`, { headers });
      const backtests = await request.get(`${API}/api/v1/hre/backtests`, { headers });
      const decisions = await request.get(`${API}/api/v1/mae/decisions`, { headers });
      const token = (await scanner.json()).tokens[0];
      const pair = (await pairs.json()).pairs[0];
      const wallet = (await rankings.json()).rankings[0];
      const opportunity = (await opportunities.json()).opportunities[0];
      const cluster = (await clusters.json()).clusters[0];
      const strategy = (await strategies.json()).strategies[0];
      const backtest = (await backtests.json()).backtests[0];
      const decision = (await decisions.json()).decisions[0];
      return [
        [`/market/tokens/${token.chain}/${token.address}`, "MCIE risk panel"],
        [`/market/pairs/${pair.pair_address}`, "Pair and liquidity detail"],
        [`/wallets/${wallet.chain}/${wallet.address}`, "Wallet intelligence"],
        [`/opportunities/${opportunity.token_id}`, "MSE breakdown"],
        ["/agents/scout", "scout agent"],
        [`/wallets/clusters/${cluster.id}`, "Cluster membership"],
        [`/wallets/clusters?cluster=${cluster.id}`, "Focused cluster"],
        [`/strategies/${strategy.id}`, "Send to backtest"],
        [`/backtesting/${backtest.id}`, "SIMULATED BACKTEST"],
        [`/agents/decisions/${decision.id}`, "Decision provenance"],
      ];
    }
    async function openDetail(route, marker) {
      await page.goto(route);
      if (await page.getByText(/failed with 429/).count()) {
        await page.waitForTimeout(5000);
        await page.reload();
      }
      if (marker === "Focused cluster" && (await page.getByText(marker).count()) === 0) {
        const refreshed = (await liveDetails()).find(([, label]) => label === marker);
        if (refreshed) {
          await page.goto(refreshed[0]);
        }
      }
      await expect(page.getByText(marker).first()).toBeVisible();
      await assertNoOverflow(page);
    }
    const allDetails = await liveDetails();
    await page.setViewportSize({ width: 1440, height: 900 });
    for (const [route, marker] of allDetails) {
      await openDetail(route, marker);
    }
    for (const viewport of [
      { width: 1024, height: 768 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      const focused = (await liveDetails()).filter(([route]) => /clusters|strategies|backtesting|decisions/.test(route));
      for (const [route, marker] of focused) {
        await openDetail(route, marker);
      }
    }
  });

  test("key screenshots and responsive viewports", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.screenshot({ path: `${ARTIFACTS}/ui-executive-overview.png` });
    await page.goto("/market/scanner");
    await page.screenshot({ path: `${ARTIFACTS}/ui-token-scanner.png` });
    await page.goto("/wallets/clusters");
    await page.screenshot({ path: `${ARTIFACTS}/ui-wallet-clusters.png` });
    await page.goto("/agents");
    await page.screenshot({ path: `${ARTIFACTS}/ui-six-agent-center.png` });
    await page.goto("/portfolio");
    await page.screenshot({ path: `${ARTIFACTS}/ui-portfolio-tae.png` });

    for (const viewport of [
      { width: 1440, height: 900 },
      { width: 1024, height: 768 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto("/");
      await assertNoOverflow(page);
      await page.goto("/market/scanner");
      await assertNoOverflow(page);
    }

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Menu" }).click();
    await expect(page.getByRole("link", { name: "Live Token Scanner" })).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/ui-mobile-overview.png` });
  });

  test("chain filter, sorting, pagination, and risk confirmation", async ({ page, request }) => {
    for (const viewport of [
      { width: 1440, height: 900 },
      { width: 1024, height: 768 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto("/market/scanner");
      await page.getByRole("button", { name: /Price/ }).click();
      await expect(page.getByText(/rows · page/)).toBeVisible();
      await page.getByRole("button", { name: "Next" }).click();
      await expect(page.getByText(/page 2 of/)).toBeVisible();
      await page.locator("#chain-selector").selectOption("solana");
      await expect(page).toHaveURL(/chain=solana/);
      await expect(page.getByText("chain solana")).toBeVisible();
      await assertNoOverflow(page);

      await page.goto("/risk");
      await page.getByRole("button", { name: "Trigger emergency suspension" }).click();
      await expect(page.getByRole("dialog", { name: "Emergency suspension confirmation" })).toBeVisible();
      await page.getByRole("button", { name: "Cancel" }).click();
      await expect(page.getByRole("dialog", { name: "Emergency suspension confirmation" })).toHaveCount(0);
    }

    const token = await ownerLogin(request);
    const mode = await request.get(`${API}/api/v1/rme/status`, { headers: authHeaders(token) });
    expect((await mode.json()).mode).toBe("paper");
  });
});
