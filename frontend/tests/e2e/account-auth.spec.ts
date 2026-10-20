import { test, expect, type Page, type APIRequestContext } from "@playwright/test";
import { openDisclosure } from "./helpers";

const API = "http://127.0.0.1:18000";
const IDS = { A: "76561198000001001", B: "76561198000001002" };

async function control(request: APIRequestContext, action: string) {
  const response = await request.post(`${API}/__test/barrier/${action}`, {
    headers: { "X-Test-Run-Token": process.env.HYPERION_E2E_TOKEN! },
  });
  expect(response.status()).toBe(200);
  return response.json() as Promise<{ held: boolean }>;
}

async function identity(page: Page) {
  return page.evaluate(async (api) => {
    const response = await fetch(`${api}/me`, { credentials: "include" });
    return { status: response.status, body: response.ok ? await response.json() : null };
  }, API);
}

async function loginFromAnonymousUi(page: Page, account: "A" | "B") {
  await page.goto("/");
  const connect = page.getByRole("link", { name: "Connect Steam", exact: true });
  await expect(connect).toBeVisible();
  await expect(connect).toHaveAttribute("href", `${API}/auth/steam/login`);
  await connect.click();
  return finishProviderLogin(page, account);
}

async function switchAccountThroughLoginRoute(page: Page, account: "A" | "B") {
  // Intentional account switch, including while the old logout response is held.
  await page.goto(`${API}/auth/steam/login`);
  return finishProviderLogin(page, account);
}

async function finishProviderLogin(page: Page, account: "A" | "B") {
  await expect(page.getByRole("heading", { name: /Mock Steam provider/ })).toBeVisible();
  await page.getByRole("link", { name: `Synthetic ${account}`, exact: true }).click();
  await expect(page.getByTestId("account-status")).toHaveAttribute("data-steam-id", IDS[account]);
  const result = await identity(page);
  expect(result.status).toBe(200);
  expect(result.body.steam_id).toBe(IDS[account]);
  return result.body as { steam_id: string; account_incarnation: string };
}

test.beforeEach(async ({ context }) => {
  // No live provider, image or model requests; application APIs remain untouched.
  await context.route("**/*", (route) => {
    const url = new URL(route.request().url());
    return url.hostname === "127.0.0.1" && ["13000", "18000"].includes(url.port)
      ? route.continue()
      : route.abort("blockedbyclient");
  });
});

test("ordinary logout revokes the real session and the UI reconnects", async ({ page }) => {
  const account = await loginFromAnonymousUi(page, "A");
  const rejected = await page.evaluate(
    async ({ api, incarnation }) =>
      (
        await fetch(`${api}/auth/logout`, {
          method: "POST",
          credentials: "include",
          headers: { "X-Account-Incarnation": incarnation },
        })
      ).status,
    { api: API, incarnation: account.account_incarnation },
  );
  expect(rejected).toBe(403);
  expect((await identity(page)).body).toEqual(account);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page.getByRole("link", { name: "Connect Steam", exact: true })).toBeVisible();
  expect((await identity(page)).status).toBe(401);
});

test("two pages sharing cookies preserve B after delayed A logout headers", async ({
  page,
  context,
  request,
}) => {
  const baseline = await request.get(`${API}/__test/evidence`, {
    headers: { "X-Test-Run-Token": process.env.HYPERION_E2E_TOKEN! },
  });
  const counts = (await baseline.json()).session_counts;
  const a = await loginFromAnonymousUi(page, "A");
  const second = await context.newPage();
  expect(second.context()).toBe(context);
  expect(context.pages()).toHaveLength(2);
  await second.goto("/");
  await control(request, "logout");
  const logoutResponse = page.waitForResponse(
    (response) => response.url() === `${API}/auth/logout` && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect.poll(async () => (await control(request, "status")).held).toBe(true);
  const b = await switchAccountThroughLoginRoute(second, "B");
  expect(b.account_incarnation).not.toBe(a.account_incarnation);
  await page.bringToFront();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByTestId("account-status")).toHaveAttribute("data-steam-id", IDS.B);
  expect((await identity(page)).status).toBe(200);
  const before = await second.evaluate(
    async ({ api, incarnation }) =>
      (
        await fetch(`${api}/preferences`, {
          credentials: "include",
          headers: { "X-Account-Incarnation": incarnation },
        })
      ).status,
    { api: API, incarnation: b.account_incarnation },
  );
  expect(before).toBe(200);
  await control(request, "release");
  // Wait for the original XHR to finish so Chromium applies its actual headers.
  const completed = await logoutResponse;
  expect(completed.status()).toBe(204);
  await completed.finished();
  const afterA = await identity(page);
  const afterB = await identity(second);
  const privateResponse = await second.evaluate(
    async ({ api, incarnation }) => {
      return (
        await fetch(`${api}/preferences`, {
          credentials: "include",
          headers: {
            "X-Account-Incarnation": incarnation,
          },
        })
      ).status;
    },
    { api: API, incarnation: b.account_incarnation },
  );
  const evidence = await request.get(`${API}/__test/evidence`, {
    headers: { "X-Test-Run-Token": process.env.HYPERION_E2E_TOKEN! },
  });
  expect(evidence.status()).toBe(200);
  expect((await evidence.json()).session_counts).toEqual({ A: counts.A, B: counts.B + 1 });
  expect({ pageA: afterA.status, pageB: afterB.status, preferences: privateResponse }).toEqual({
    pageA: 200,
    pageB: 200,
    preferences: 200,
  });
  expect(afterB.body).toEqual(b);
});

test("A assertion with shared B cookie cannot read, refresh CSRF, mutate or logout B", async ({
  page,
  context,
  request,
}) => {
  const a = await loginFromAnonymousUi(page, "A");
  await page.goto("/dna");
  await openDisclosure(page, "Your preferences");
  const draft = page.getByRole("combobox", { name: /^Traditional 2D fighters/ });
  await expect(draft).toBeVisible();
  await draft.selectOption("1.5");
  const second = await context.newPage();
  const b = await switchAccountThroughLoginRoute(second, "B");
  const result = await second.evaluate(
    async ({ api, old, current }) => {
      const tokenResponse = await fetch(`${api}/api/csrf`, {
        credentials: "include",
        headers: {
          "X-Account-Incarnation": current,
        },
      });
      const token = (await tokenResponse.json()).token;
      const results = [];
      for (const [path, method, assertion, csrf] of [
        ["/preferences", "GET", old, ""],
        ["/api/csrf", "GET", old, ""],
        ["/preferences", "PATCH", old, "invalid-A-token"],
        ["/preferences", "PATCH", old, token],
        ["/auth/logout", "POST", old, token],
        ["/preferences", "GET", "", ""],
        ["/preferences", "GET", "malformed", ""],
      ]) {
        const headers: Record<string, string> = { "Content-Type": "application/json" };
        if (assertion) headers["X-Account-Incarnation"] = assertion;
        if (csrf) headers["X-CSRF-Token"] = csrf;
        const response = await fetch(`${api}${path}`, {
          credentials: "include",
          method,
          headers,
          ...(method === "PATCH"
            ? {
                body: JSON.stringify({
                  expected_revision: 0,
                  facet_weights: { traditional_2d_fighter: 1.5 },
                  timezone: null,
                  typical_available_minutes: null,
                }),
              }
            : {}),
        });
        results.push({ status: response.status, code: (await response.json()).detail.code });
      }
      return results;
    },
    { api: API, old: a.account_incarnation, current: b.account_incarnation },
  );
  expect(result).toEqual([
    ...Array.from({ length: 5 }, () => ({ status: 409, code: "account_context_changed" })),
    ...Array.from({ length: 2 }, () => ({ status: 400, code: "account_context_required" })),
  ]);
  await page.bringToFront();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByTestId("account-status")).toHaveAttribute("data-steam-id", IDS.B);
  await openDisclosure(page, "Your preferences");
  await expect(page.getByRole("combobox", { name: /^Traditional 2D fighters/ })).toHaveValue("");
  expect((await identity(second)).body).toEqual(b);
  const evidence = await request.get(`${API}/__test/evidence`, {
    headers: { "X-Test-Run-Token": process.env.HYPERION_E2E_TOKEN! },
  });
  expect(evidence.status()).toBe(200);
  expect((await evidence.json()).preferences.B).toMatchObject({ revision: 0, facet_weights: {} });
});
