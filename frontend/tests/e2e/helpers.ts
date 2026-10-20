import {
  test as base,
  expect,
  type Locator,
  type Page,
  type APIRequestContext,
} from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import type { RunEnvelope } from "../../src/lib/decision-api";

export const API = "http://127.0.0.1:18000";
export const IDS = { A: "76561198000001001", B: "76561198000001002" };
export interface Identity {
  steam_id: string;
  account_incarnation: string;
}
export interface Evidence {
  preferences: Record<string, { revision: number; facet_weights: Record<string, number> }>;
  session_counts: Record<string, number>;
  workflow: Record<
    string,
    {
      generation: string | null;
      owned_count: number;
      profile_count: number;
      events: Record<string, number>;
      runs: { id: string; forced: boolean }[];
      supporting_app_ids: number[];
      jobs: { status: string; stages: Record<string, unknown> }[];
    }
  >;
  profile_failure: { type: string; frames: string[] } | null;
  worker_error: string | null;
  achievement_calls: number;
  clock: string;
}
export type Scenario = "standard" | "partial" | "empty" | "blocked" | "no_catalog";

export async function control(request: APIRequestContext, action: string, body: object = {}) {
  const response = await request.post(`${API}/__test/workflow/${action}`, {
    headers: { "X-Test-Run-Token": process.env.HYPERION_E2E_TOKEN! },
    data: body,
  });
  expect(response.status()).toBe(200);
  const result = await response.json();
  expect(result.worker_error).toBeNull();
  return result;
}
export async function evidence(request: APIRequestContext): Promise<Evidence> {
  const response = await request.get(`${API}/__test/evidence`, {
    headers: { "X-Test-Run-Token": process.env.HYPERION_E2E_TOKEN! },
  });
  expect(response.status()).toBe(200);
  const result = (await response.json()) as Evidence;
  expect(result.worker_error).toBeNull();
  return result;
}
export async function waitControl(
  request: APIRequestContext,
  name: string,
  action: string,
  body: object = {},
) {
  const response = await request.post(`${API}/__test/wait/${name}/${action}`, {
    headers: { "X-Test-Run-Token": process.env.HYPERION_E2E_TOKEN! },
    data: body,
  });
  expect(response.status()).toBe(200);
  return response.json() as Promise<{ held: boolean }>;
}
export async function identity(page: Page): Promise<Identity> {
  const result = await page.evaluate(async (api) => {
    const response = await fetch(`${api}/me`, { credentials: "include" });
    return { status: response.status, body: response.ok ? await response.json() : null };
  }, API);
  expect(result.status).toBe(200);
  return result.body;
}
async function completeLogin(page: Page, account: "A" | "B") {
  await expect(page.getByRole("heading", { name: /Mock Steam provider/ })).toBeVisible();
  await page.getByRole("link", { name: `Synthetic ${account}`, exact: true }).click();
  await expect(page.getByTestId("account-status")).toHaveAttribute("data-steam-id", IDS[account]);
  return identity(page);
}
export async function login(page: Page, account: "A" | "B" = "A") {
  await page.goto("/");
  const connect = page.getByRole("link", { name: "Connect Steam", exact: true });
  await expect(connect).toBeVisible();
  await expect(connect).toHaveAttribute("href", `${API}/auth/steam/login`);
  await connect.click();
  return completeLogin(page, account);
}
export async function switchAccount(page: Page, account: "A" | "B") {
  await page.goto(`${API}/auth/steam/login`);
  return completeLogin(page, account);
}
export async function privateApi<T = Record<string, unknown>>(
  page: Page,
  path: string,
  method = "GET",
  body?: unknown,
  captured?: Identity,
): Promise<{ status: number; body: T | null }> {
  const scope = captured ?? (await identity(page));
  return page.evaluate(
    async ({ api, path, method, body, incarnation }) => {
      const headers: Record<string, string> = { "X-Account-Incarnation": incarnation };
      if (!["GET", "HEAD"].includes(method)) {
        const token = await fetch(`${api}/api/csrf`, { credentials: "include", headers });
        if (!token.ok) return { status: token.status, body: await token.json() };
        headers["X-CSRF-Token"] = (await token.json()).token;
        headers["Content-Type"] = "application/json";
      }
      const response = await fetch(`${api}${path}`, {
        method,
        credentials: "include",
        headers,
        ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      });
      return {
        status: response.status,
        body: response.status === 204 ? null : await response.json(),
      };
    },
    { api: API, path, method, body, incarnation: scope.account_incarnation },
  );
}
export async function current(page: Page) {
  const response = await privateApi<RunEnvelope>(page, "/recommend/runs/current");
  expect(response.status).toBe(200);
  return response.body!;
}
export async function ready(page: Page, request: APIRequestContext, partial = false) {
  await expect
    .poll(
      async () => {
        const proof = await evidence(request);
        return {
          profiles: proof.workflow.A.profile_count > 0,
          jobs: proof.workflow.A.jobs,
          failure: proof.profile_failure,
        };
      },
      { timeout: 30000 },
    )
    .toMatchObject({ profiles: true, failure: null });
  if (!partial)
    await expect
      .poll(async () => (await evidence(request)).workflow.A.jobs[0]?.status, { timeout: 30000 })
      .toBe("succeeded");
  await page.goto("/decision-report");
  await expect(page.getByTestId("run-provenance")).toBeVisible();
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  return current(page);
}
export async function focus(page: Page) {
  await page.bringToFront();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
}
/** Open a <details> by its summary text (no-op when already open); keyboard uses Enter. */
export async function openDisclosure(
  page: Page,
  summary: string,
  {
    keyboard = false,
    within = page as Page | Locator,
  }: { keyboard?: boolean; within?: Page | Locator } = {},
) {
  const details = within
    .locator("details")
    .filter({ has: page.locator("summary", { hasText: summary }) })
    .first();
  await expect(details).toBeVisible();
  if (await details.evaluate((element) => (element as HTMLDetailsElement).open)) return;
  const toggle = details.locator("summary").first();
  if (keyboard) {
    await toggle.focus();
    await page.keyboard.press("Enter");
  } else await toggle.click();
  await expect(details).toHaveJSProperty("open", true);
}
export async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
}
export async function screenshot(page: Page, name: string) {
  const directory = resolve("artifacts/e2e");
  mkdirSync(directory, { recursive: true });
  await page.screenshot({ path: resolve(directory, `${name}.png`), fullPage: true });
}
export const test = base.extend<{ scenario: Scenario; holdAchievements: boolean }>({
  scenario: ["standard", { option: true }],
  holdAchievements: [false, { option: true }],
  page: async ({ page, context, request, scenario, holdAchievements }, runPage) => {
    await context.route("**/*", (route) => {
      const url = new URL(route.request().url());
      return url.hostname === "127.0.0.1" && ["13000", "18000"].includes(url.port)
        ? route.continue()
        : route.abort("blockedbyclient");
    });
    await control(request, "reset", { scenario, hold_achievements: holdAchievements });
    await runPage(page);
  },
});
export { expect };
