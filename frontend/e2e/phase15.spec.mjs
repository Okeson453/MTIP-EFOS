import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

const ARTIFACTS = "/opt/cursor/artifacts";
const API = process.env.MTIP_E2E_API_URL || "http://localhost:8000";

mkdirSync(ARTIFACTS, { recursive: true });

test.describe("Phase 15 live deployment surfaces", () => {
  test("overview reports version 1.0.0 and paper default", async ({ page, request }) => {
    const status = await request.get(`${API}/api/v1/system/status`);
    expect(status.ok()).toBeTruthy();
    const body = await status.json();
    expect(body.version).toBe("1.0.0");
    expect(body.phase).toBe(15);
    expect(body.trading_mode).toBe("paper");

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Overview Dashboard" })).toBeVisible();
    await expect(page.getByText("Phase 15 · Live autonomous trading deployment")).toBeVisible();
    await expect(page.getByText("1.0.0", { exact: true })).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase15_overview.png`, fullPage: true });
  });

  test("autonomous trading shows the live-readiness gate", async ({ page }) => {
    await page.goto("/trading");
    await expect(page.getByRole("heading", { name: "Autonomous Trading" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Live readiness gate" })).toBeVisible();
    await expect(page.getByText(/blocked/i).first()).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase15_live_readiness.png`, fullPage: true });
  });

  test("system configuration shows MFA, treasury, and deployment status", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "System Configuration" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Security, MFA, and treasury" })).toBeVisible();
    await expect(page.getByText(/restricted|blocked|not enrolled|enrolled/i).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Production deployment status" })).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase15_security_settings.png`, fullPage: true });
  });

  test("risk management keeps live activation fail-closed", async ({ page, request }) => {
    const readiness = await request.get(`${API}/api/v1/deployment/readiness`);
    expect(readiness.ok()).toBeTruthy();
    expect((await readiness.json()).ready).toBeFalsy();

    await page.goto("/risk");
    await expect(page.getByRole("heading", { name: "Risk Management" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Live readiness gate" })).toBeVisible();
    await page.screenshot({ path: `${ARTIFACTS}/phase15_risk_management.png`, fullPage: true });
  });
});
