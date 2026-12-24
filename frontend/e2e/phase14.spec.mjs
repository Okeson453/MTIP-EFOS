import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

const ARTIFACTS = "/opt/cursor/artifacts";
const OWNER_EMAIL = process.env.MTIP_BOOTSTRAP_OWNER_EMAIL || "owner@localhost";
const OWNER_PASSWORD = process.env.MTIP_BOOTSTRAP_OWNER_PASSWORD || "dev-only-owner-password";
const API = process.env.MTIP_E2E_API_URL || "http://localhost:8000";

mkdirSync(ARTIFACTS, { recursive: true });

async function ownerLogin(request) {
  const response = await request.post(`${API}/api/v1/auth/login`, {
    data: { email: OWNER_EMAIL, password: OWNER_PASSWORD },
  });
  expect(response.ok()).toBeTruthy();
  const body = await response.json();
  return body.access_token;
}

test.describe("Phase 14 operator journeys", () => {
  test("overview, scanner, and token detail stay live and fail-closed", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Executive Overview" })).toBeVisible();
    await expect(page.getByText(/CONNECTED|DEGRADED|DISCONNECTED/)).toBeVisible();

    await page.goto("/scanner");
    await expect(page.getByRole("heading", { name: "Live Token Scanner" })).toBeVisible();
    const tokenLink = page.locator('a[href^="/market/tokens/"]').first();
    await expect(tokenLink).toBeVisible();
    await tokenLink.click();
    await expect(page.getByRole("heading", { name: "MCIE risk panel" })).toBeVisible();
    await expect(page.getByText(/unverified|verified|pass|reject|quarantine/i).first()).toBeVisible();
  });

  test("paper trading stays labelled paper and never live profit", async ({ page, request }) => {
    const token = await ownerLogin(request);
    const validation = await request.post(`${API}/api/v1/hre/paper/validation`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(validation.ok()).toBeTruthy();
    const body = await validation.json();
    expect(body.result_label).toBe("paper");
    expect(body.live_realized_pnl).toBeFalsy();
    expect(body.live_book_unchanged).toBeTruthy();

    await page.goto("/paper");
    await expect(page.getByRole("heading", { name: "Paper Trading" })).toBeVisible();
    await expect(page.getByText("never live profit").first()).toBeVisible();
    await expect(page.getByText("label paper").first()).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase14_paper_trading.png`, fullPage: true });
  });

  test("autonomous trading keeps live broadcast blocked in paper mode", async ({ page }) => {
    await page.goto("/trading");
    await expect(page.getByRole("heading", { name: "Live Execution and Orders" })).toBeVisible();
    await expect(page.getByText(/broadcast/i).first()).toBeVisible();
    await expect(page.getByText(/LIVE EXECUTION BLOCKED/).first()).toBeVisible();
  });

  test("risk emergency suspension can be triggered and reset", async ({ page, request }) => {
    await page.goto("/risk");
    await expect(page.getByRole("heading", { name: "Risk Console RME" })).toBeVisible();
    await page.getByLabel("Owner password").first().fill(OWNER_PASSWORD);
    await page.getByRole("button", { name: "Trigger emergency suspension" }).click();
    const emergency = page.getByRole("dialog", { name: "Emergency suspension confirmation" });
    await expect(emergency).toBeVisible();
    await emergency.getByLabel("Owner password").fill(OWNER_PASSWORD);
    await emergency.getByLabel("Reason").fill("phase 14 browser emergency validation");
    await emergency.getByRole("button", { name: "Confirm halt" }).click();
    await expect(emergency.getByText("Operational mode is now emergency_suspension.")).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase14_risk_emergency.png`, fullPage: true });
    await emergency.getByRole("button", { name: "Cancel" }).click();
    await page.getByRole("button", { name: "Reset emergency suspension" }).click();
    await expect(page.getByRole("main").getByText(/Operational mode is now/)).toBeVisible();
    await page.getByRole("button", { name: "Return to paper mode" }).click();
    await expect(page.getByRole("main").getByText("Operational mode is now paper.")).toBeVisible();
    const mode = await request.get(`${API}/api/v1/rme/status`);
    expect((await mode.json()).mode).toBe("paper");
  });

  test("portfolio and performance analytics keep books separate", async ({ page }) => {
    await page.goto("/portfolio");
    await expect(page.getByRole("heading", { name: "Portfolio and Accounting TAE" })).toBeVisible();
    await page.goto("/analytics");
    await expect(page.getByRole("heading", { name: "Live book" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Paper book" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Shadow book" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Simulated book" })).toBeVisible();
    await expect(page.getByText(/Live PnL unavailable|live PnL unavailable/i)).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase14_performance_analytics.png`, fullPage: true });
  });

  test("alerts center loads and websocket snapshot is live", async ({ page, request }) => {
    await page.goto("/alerts");
    await expect(page.getByRole("heading", { name: "Alerts Center" })).toBeVisible();
    const snapshot = await page.evaluate(async (api) => {
      return await new Promise((resolve, reject) => {
        const socket = new WebSocket(`${api.replace("http", "ws")}/api/v1/aal/ws`);
        const timer = window.setTimeout(() => {
          socket.close();
          reject(new Error("aal websocket timeout"));
        }, 10000);
        socket.onmessage = (event) => {
          window.clearTimeout(timer);
          socket.close();
          resolve(JSON.parse(event.data));
        };
        socket.onerror = () => {
          window.clearTimeout(timer);
          reject(new Error("aal websocket error"));
        };
      });
    }, API);
    expect(snapshot.type).toBe("aal.snapshot");
    const health = await request.get(`${API}/api/v1/aal/health`);
    expect(health.ok()).toBeTruthy();
  });

  test("audit log unlock verifies the SHA-256 chain", async ({ page }) => {
    await page.goto("/audit");
    await expect(page.getByRole("heading", { name: "Audit Logs" })).toBeVisible();
    await page.getByLabel("Password").fill(OWNER_PASSWORD);
    await page.getByRole("button", { name: "Unlock audit log" }).click();
    await expect(page.getByText("Tamper-evident chain")).toBeVisible();
    await expect(page.getByText("intact")).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase14_audit_log.png`, fullPage: true });
  });

  test("system configuration masks secrets and shows paper mode", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "System Configuration" })).toBeVisible();
    await expect(page.getByText(/paper/i).first()).toBeVisible();
    await expect(page.getByText(/masked|configured|unconfigured/i).first()).toBeVisible();
  });
});
