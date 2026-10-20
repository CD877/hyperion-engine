import { randomUUID } from "node:crypto";
import {
  test,
  expect,
  API,
  login,
  ready,
  current,
  control,
  evidence,
  focus,
  switchAccount,
  identity,
  waitControl,
  privateApi,
  openDisclosure,
} from "./helpers";

test("current503 preserves no-saved absence and does not manufacture an automatic POST", async ({
  page,
  request,
}) => {
  await login(page);
  await expect
    .poll(async () => (await evidence(request)).workflow.A.profile_count)
    .toBeGreaterThan(0);
  await expect
    .poll(async () => (await evidence(request)).workflow.A.jobs[0]?.status)
    .toBe("succeeded");
  await control(request, "fault", { name: "current" });
  await page.goto("/decision-report");
  await expect(page.getByRole("button", { name: "Retry", exact: true })).toBeVisible();
  expect((await evidence(request)).workflow.A.runs).toHaveLength(0);
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByTestId("run-provenance")).toBeVisible();
  expect((await evidence(request)).workflow.A.runs).toHaveLength(1);
});

test("paid response during real AccountShell checking is recovered with its original byte-identical body", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  const bodies: string[] = [];
  page.on("request", (r) => {
    if (r.url() === `${API}/recommend/runs` && r.method() === "POST") bodies.push(r.postData()!);
  });
  await waitControl(request, "run", "arm");
  const responsePending = page.waitForResponse(
    (r) => r.url() === `${API}/recommend/runs` && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Refresh suggestions", exact: true }).click();
  await expect.poll(async () => (await waitControl(request, "run", "status")).held).toBe(true);
  await waitControl(request, "me", "arm");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect.poll(async () => (await waitControl(request, "me", "status")).held).toBe(true);
  await expect(page.getByText("Checking Steam connection\u2026", { exact: true })).toBeVisible();
  await waitControl(request, "run", "release");
  await (await responsePending).finished();
  await waitControl(request, "me", "release");
  await expect(page.getByRole("button", { name: "Retry", exact: true })).toBeVisible();
  expect((await evidence(request)).workflow.A.runs.filter((r) => r.forced)).toHaveLength(1);
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByText(/2 refreshes remaining/)).toBeVisible();
  expect(bodies).toHaveLength(2);
  expect(bodies[0]).toBe(bodies[1]);
  expect(JSON.parse(bodies[0]).force_refresh).toBe(true);
  expect((await evidence(request)).workflow.A.runs.filter((r) => r.forced)).toHaveLength(1);
});

test("late paid A response cannot rebind B or charge B", async ({ page, context, request }) => {
  await login(page);
  await ready(page, request);
  await waitControl(request, "run", "arm");
  const responsePending = page.waitForResponse(
    (r) => r.url() === `${API}/recommend/runs` && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Refresh suggestions", exact: true }).click();
  await expect.poll(async () => (await waitControl(request, "run", "status")).held).toBe(true);
  const second = await context.newPage();
  const b = await switchAccount(second, "B");
  await focus(page);
  await expect(page.getByTestId("account-status")).toHaveAttribute("data-steam-id", b.steam_id);
  await waitControl(request, "run", "release");
  await (await responsePending).finished();
  expect((await identity(page)).account_incarnation).toBe(b.account_incarnation);
  await expect
    .poll(async () => (await evidence(request)).workflow.B.profile_count)
    .toBeGreaterThan(0);
  await expect
    .poll(async () => (await evidence(request)).workflow.B.jobs[0]?.status)
    .toBe("succeeded");
  await second.goto("/decision-report");
  await expect(second.getByTestId("run-provenance")).toBeVisible();
  expect((await current(second)).quota.used).toBe(0);
  expect((await evidence(request)).workflow.B.runs.every((r) => !r.forced)).toBe(true);
});

for (const scenario of ["blocked", "empty"] as const) {
  test.describe(`${scenario} sparse import`, () => {
    test.use({ scenario });
    test("offers explicit declaration/skip and either exploration without invented ownership", async ({
      page,
      request,
    }) => {
      await login(page);
      await expect
        .poll(async () => (await evidence(request)).workflow.A.profile_count)
        .toBeGreaterThan(0);
      await page.goto("/decision-report");
      await expect(page.getByRole("alert")).toBeVisible();
      expect((await evidence(request)).workflow.A.runs).toHaveLength(0);
      await page.getByRole("combobox", { name: /^Choose from/ }).selectOption("either");
      await expect(page.getByTestId("run-provenance")).toBeVisible();
      const saved = await current(page);
      expect(saved.run.items.length).toBeGreaterThan(0);
      if (scenario === "blocked")
        expect(saved.run.items.every((item) => item.pool === "unknown")).toBe(true);
      else expect(saved.run.items.every((item) => item.pool === "unowned")).toBe(true);
      await page.goto("/dna");
      await openDisclosure(page, "Your preferences");
      await page.getByRole("combobox", { name: /^Traditional 2D fighters/ }).selectOption("1.5");
      await page.getByRole("combobox", { name: /^JRPGs/ }).selectOption("1.5");
      await page.getByRole("button", { name: "Save corrections", exact: true }).click();
      await expect(page.getByText(/corrections saved/i)).toBeVisible();
      expect((await evidence(request)).preferences.A.facet_weights).toMatchObject({
        traditional_2d_fighter: 1.5,
        jrpg: 1.5,
      });
    });
  });
}

test.describe("unavailable catalog", () => {
  test.use({ scenario: "no_catalog" });
  test("no eligible choice is corrective and never spends or invents a recommendation", async ({
    page,
    request,
  }) => {
    await login(page);
    await expect
      .poll(async () => (await evidence(request)).workflow.A.profile_count)
      .toBeGreaterThan(0);
    await page.goto("/decision-report");
    await page.getByRole("combobox", { name: /^Choose from/ }).selectOption("either");
    await expect(page.getByRole("alert")).toBeVisible();
    await expect(page.getByTestId("decision-card")).toHaveCount(0);
    expect((await evidence(request)).workflow.A.runs).toHaveLength(0);
  });
});

test("blocked later attempts preserve the older successful library source timestamp", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  type Status = {
    status: string;
    stages: {
      library: { status: string; last_success_at: string | null; last_attempt_at: string | null };
    };
  };
  const original = (await privateApi<Status>(page, "/sync/status")).body!;
  expect(original.stages.library.last_success_at).not.toBeNull();
  await control(request, "pause");
  await control(request, "clock", { seconds: 86400 });
  await control(request, "provider_scenario", { scenario: "blocked" });
  const queued = await privateApi(page, "/sync", "POST", { request_id: randomUUID() });
  expect(queued.status).toBe(202);
  await expect
    .poll(async () => (await privateApi<Status>(page, "/sync/status")).body!.status)
    .toBe("blocked");
  const attempted = (await privateApi<Status>(page, "/sync/status")).body!;
  expect(attempted.stages.library.last_success_at).toBe(original.stages.library.last_success_at);
  expect(Date.parse(attempted.stages.library.last_attempt_at!)).toBeGreaterThan(
    Date.parse(original.stages.library.last_success_at!),
  );
  await page.goto("/");
  // Per-stage rows live under the Steam card's "Advanced details" since 5ae8eec.
  const steamCard = page.locator("section[aria-labelledby='sync-title']");
  await openDisclosure(page, "Advanced details", { within: steamCard });
  await expect(page.getByText(/Couldn't read from Steam · last updated /).first()).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Steam privacy settings", exact: true }),
  ).toHaveAttribute("rel", /noopener/);
  expect((await evidence(request)).workflow.A.owned_count).toBe(121);
});
