import { expect } from "@playwright/test";

export const OWNER_EMAIL = process.env.MTIP_BOOTSTRAP_OWNER_EMAIL || "owner@localhost";
export const OWNER_PASSWORD = process.env.MTIP_BOOTSTRAP_OWNER_PASSWORD || "dev-only-owner-password";
export const API = process.env.MTIP_E2E_API_URL || "http://localhost:8000";

export async function ownerLogin(request) {
  const response = await request.post(`${API}/api/v1/auth/login`, {
    data: { email: OWNER_EMAIL, password: OWNER_PASSWORD },
  });
  expect(response.ok()).toBeTruthy();
  const body = await response.json();
  expect(body.access_token).toBeTruthy();
  return body.access_token;
}

export async function signIn(page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(OWNER_EMAIL);
  await page.getByLabel("Password").fill(OWNER_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Executive Overview" })).toBeVisible({ timeout: 30000 });
}

export function authHeaders(token) {
  return { Authorization: `Bearer ${token}` };
}
