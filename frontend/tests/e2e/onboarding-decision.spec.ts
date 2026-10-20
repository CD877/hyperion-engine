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
  privateApi,
  focus,
  openDisclosure,
} from "./helpers";

test.describe("partial first value", () => {
  test.use({ holdAchievements: true });
  test("121-app first login publishes a real profile and decision before achievement work", async ({
    page,
    request,
  }) => {
    await login(page);
    const initial = await ready(page, request, true);
    const proof = await evidence(request);
    expect(proof.workflow.A.owned_count).toBe(121);
    expect(proof.achievement_calls).toBe(0);
    expect(proof.workflow.A.jobs).toHaveLength(1);
    expect(initial.run.items.every((item) => item.pool === "owned")).toBe(true);
    expect(initial.quota.used).toBe(0);
    await control(request, "release_achievements");
    await expect
      .poll(async () => (await evidence(request)).workflow.A.jobs[0]?.status, { timeout: 30000 })
      .toBe("succeeded");
    expect((await evidence(request)).achievement_calls).toBe(121);
  });
});

test("saved/history reloads are free, preferences cause one free current update", async ({
  page,
  request,
}) => {
  await login(page);
  const original = await ready(page, request);
  await page.reload();
  await expect(page.getByTestId("run-provenance")).toHaveAttribute(
    "data-run-id",
    original.run.run_id,
  );
  await page.goto("/recommend");
  await expect(page).toHaveURL(/\/decision-report$/);
  await expect(page.getByTestId("run-provenance")).toHaveAttribute(
    "data-run-id",
    original.run.run_id,
  );
  // Fixture catalog has deterministic RTS/JRPG/2D Fighter tags; the real worker builds
  // these candidates. Boosting fighters must change output, not just run versions.
  const fighterBefore = original.run.items.find((item) => item.app_id % 3 === 0)!;
  expect(fighterBefore).toBeDefined();
  expect(original.run.lead!.app_id % 3).toBe(2);
  expect(fighterBefore.explanation.facts).not.toEqual(
    expect.arrayContaining([expect.objectContaining({ kind: "explicit_interest" })]),
  );
  const correctionPosts: string[] = [];
  page.on("request", (r) => {
    if (r.url() === `${API}/recommend/runs` && r.method() === "POST")
      correctionPosts.push(r.postData()!);
  });
  const before = (await evidence(request)).workflow.A.runs.length;
  await page.goto("/dna");
  await openDisclosure(page, "Your preferences");
  await page.getByRole("combobox", { name: /^Traditional 2D fighters/ }).selectOption("1.5");
  await page.getByRole("button", { name: "Save corrections", exact: true }).click();
  await expect(page.getByText(/corrections saved/i)).toBeVisible();
  await page.getByRole("link", { name: "Help me choose", exact: true }).first().click();
  await expect(page.getByTestId("run-provenance")).not.toHaveAttribute(
    "data-run-id",
    original.run.run_id,
  );
  const changed = await current(page);
  expect(changed.run.versions).not.toEqual(original.run.versions);
  const fighterAfter = changed.run.items.find((item) => item.app_id === fighterBefore.app_id)!;
  expect(fighterAfter).toBeDefined();
  expect(fighterAfter.rank).toBeLessThan(fighterBefore.rank);
  expect(changed.run.lead!.app_id % 3).toBe(0);
  expect(fighterAfter.explanation.facts).toEqual(
    expect.arrayContaining([
      expect.objectContaining({
        kind: "explicit_interest",
        source: "explicit",
        detail: expect.objectContaining({
          facet_id: "traditional_2d_fighter",
          revision: changed.run.versions.preferences_revision,
        }),
      }),
    ]),
  );
  expect(fighterAfter.shown_reason).not.toBe(fighterBefore.shown_reason);
  expect(changed.quota.used).toBe(0);
  expect((await evidence(request)).workflow.A.runs).toHaveLength(before + 1);
  await page.reload();
  await focus(page);
  await expect(page.getByTestId("run-provenance")).toHaveAttribute(
    "data-run-id",
    changed.run.run_id,
  );
  expect((await evidence(request)).workflow.A.runs).toHaveLength(before + 1);
  await page.goto(`/decision-report?run=${original.run.run_id}`);
  await expect(page.getByText(/viewing a saved report/)).toBeVisible();
  await focus(page);
  await expect(page.getByTestId("run-provenance")).toHaveAttribute(
    "data-run-id",
    original.run.run_id,
  );
  expect((await evidence(request)).workflow.A.runs).toHaveLength(before + 1);
  const historical = await privateApi<import("../../src/lib/decision-api").RunEnvelope>(
    page,
    `/recommend/runs/${original.run.run_id}`,
  );
  expect(historical.status).toBe(200);
  expect(historical.body!.run).toEqual(original.run);
  expect(historical.body!.quota.used).toBe(0);
  expect(correctionPosts).toHaveLength(1);
  expect(JSON.parse(correctionPosts[0]).force_refresh).toBe(false);
});

test("explicit library/discovery/either scopes and unsupported context remain truthful", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  for (const [scope, pool] of [
    ["discovery", "unowned"],
    ["library", "owned"],
  ] as const) {
    await page.getByRole("combobox", { name: /^Choose from/ }).selectOption(scope);
    await expect.poll(async () => (await current(page)).run.scope).toBe(scope);
    expect((await current(page)).run.items.every((item) => item.pool === pool)).toBe(true);
  }
  await page.getByRole("combobox", { name: /^Choose from/ }).selectOption("either");
  await expect.poll(async () => (await current(page)).run.scope).toBe("either");
  await page.getByTestId("run-provenance").locator("summary").first().click();
  await expect(page.getByText(/Time available: not checked/)).toBeVisible();
  await expect(page.getByText(/Energy: not checked/)).toBeVisible();
  await expect(page.getByRole("combobox", { name: /available minutes|energy/i })).toHaveCount(0);
  const unsupported = await privateApi<import("../../src/lib/decision-api").RunEnvelope>(
    page,
    "/recommend/runs",
    "POST",
    {
      request_id: randomUUID(),
      mode: "playstyle",
      scope: "either",
      context: { social: "solo", discovery: "balanced", available_minutes: 30, energy: "low" },
    },
  );
  expect(unsupported.status).toBe(201);
  for (const field of ["social", "energy", "available_minutes"]) {
    expect(
      unsupported.body!.run.context_assessments.find((item) => item.field === field),
    ).toMatchObject({ status: "not_assessed", evidence_ids: [] });
  }
  const malformed = await privateApi(page, "/recommend/runs", "POST", {
    request_id: randomUUID(),
    mode: "playstyle",
    scope: "library",
    context: { social: "telepathy" },
  });
  expect(malformed.status).toBe(422);
  expect((await evidence(request)).workflow.A.runs.every((run) => !run.forced)).toBe(true);
});

test("not-for-me removes actual positive source support without rewriting imported history", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  const support = (await evidence(request)).workflow.A.supporting_app_ids;
  expect(support.length).toBeGreaterThan(1);
  const app = support[0];
  const before = await current(page);
  const write = await privateApi(page, `/library/games/${app}/state`, "PATCH", {
    expected_revision: 0,
    status: "unknown",
    enjoyment: "not_for_me",
    excluded: false,
    platform: null,
    note: "Synthetic explicit correction",
  });
  expect(write.status).toBe(200);
  await focus(page);
  await expect(page.getByTestId("run-provenance")).not.toHaveAttribute(
    "data-run-id",
    before.run.run_id,
  );
  const after = (await evidence(request)).workflow.A;
  expect(after.supporting_app_ids).not.toContain(app);
  expect(after.supporting_app_ids.length).toBeGreaterThan(0);
  expect(after.owned_count).toBe(121);
  expect((await current(page)).quota.used).toBe(0);
});

test("server failure does not spend; typed CSRF retry and duplicate force preserve exact IDs", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  const initial = (await evidence(request)).workflow.A.runs.length;
  await control(request, "fault", { name: "generation" });
  const failed = await privateApi(page, "/recommend/runs", "POST", {
    request_id: randomUUID(),
    mode: "playstyle",
    scope: "library",
    force_refresh: true,
  });
  expect(failed.status).toBe(503);
  expect((await current(page)).quota.used).toBe(0);
  expect((await evidence(request)).workflow.A.runs).toHaveLength(initial);
  await control(request, "fault", { name: "csrf" });
  const bodies: string[] = [];
  page.on("request", (r) => {
    if (r.url() === `${API}/recommend/runs` && r.method() === "POST") bodies.push(r.postData()!);
  });
  await page.getByRole("button", { name: "Refresh suggestions", exact: true }).click();
  await expect(page.getByText(/2 refreshes remaining/)).toBeVisible();
  expect(bodies).toHaveLength(2);
  expect(bodies[0]).toBe(bodies[1]);
  const replay = await privateApi(page, "/recommend/runs", "POST", JSON.parse(bodies[0]));
  expect(replay.status).toBe(200);
  expect((await current(page)).quota.used).toBe(1);
  expect((await evidence(request)).workflow.A.runs.filter((run) => run.forced)).toHaveLength(1);
});

test("two tabs and UTC midnight expose live quota on the same historical content", async ({
  page,
  context,
  request,
}) => {
  await login(page);
  const firstBodies: string[] = [];
  page.on("request", (r) => {
    if (r.url() === `${API}/recommend/runs` && r.method() === "POST")
      firstBodies.push(r.postData()!);
  });
  const original = await ready(page, request);
  expect(firstBodies).toHaveLength(1);
  const originalRequest = JSON.parse(firstBodies[0]);
  await page.goto(`/decision-report?run=${original.run.run_id}`);
  const second = await context.newPage();
  await second.goto("/decision-report");
  await second.getByRole("button", { name: "Refresh suggestions", exact: true }).click();
  await expect(second.getByText(/2 refreshes remaining/)).toBeVisible();
  await focus(page);
  await expect(page.getByText(/2 refreshes remaining/)).toBeVisible();
  await expect(page.getByTestId("run-provenance")).toHaveAttribute(
    "data-run-id",
    original.run.run_id,
  );
  const replay = await privateApi<import("../../src/lib/decision-api").RunEnvelope>(
    page,
    "/recommend/runs",
    "POST",
    originalRequest,
  );
  expect(replay.status).toBe(200);
  expect(replay.body!.run).toEqual(original.run);
  expect(replay.body!.quota.used).toBe(1);
  const before = (await evidence(request)).workflow.A.runs.length;
  await control(request, "clock", { seconds: 86400 });
  await focus(page);
  await expect(page.getByText(/3 refreshes remaining/)).toBeVisible();
  await expect(page.getByTestId("run-provenance")).toHaveAttribute(
    "data-run-id",
    original.run.run_id,
  );
  expect((await evidence(request)).workflow.A.runs).toHaveLength(before);
  const midnightReplay = await privateApi<import("../../src/lib/decision-api").RunEnvelope>(
    page,
    "/recommend/runs",
    "POST",
    originalRequest,
  );
  expect(midnightReplay.body!.run).toEqual(original.run);
  expect(midnightReplay.body!.quota.used).toBe(0);
  const historical = await privateApi<{ run: typeof original.run }>(
    page,
    `/recommend/runs/${original.run.run_id}`,
  );
  expect(historical.body!.run).toEqual(original.run);
});

test("preference revision conflict retains draft and explicit review causes one free corrected run", async ({
  page,
  request,
}) => {
  await login(page);
  const original = await ready(page, request);
  const before = (await evidence(request)).workflow.A.runs.length;
  await page.goto("/dna");
  await openDisclosure(page, "Your preferences");
  const facet = page.getByRole("combobox", { name: "Traditional 2D fighters", exact: true });
  await facet.selectOption("0.5");
  const write = await privateApi(page, "/preferences", "PATCH", {
    expected_revision: 0,
    facet_weights: { jrpg: 1.5 },
    timezone: null,
    typical_available_minutes: null,
  });
  expect(write.status).toBe(200);
  await page.getByRole("button", { name: "Save corrections", exact: true }).click();
  await expect(
    page.getByRole("region", { name: "Review revision conflict", exact: true }),
  ).toBeVisible();
  await expect(facet).toHaveValue("0.5");
  await page.getByRole("button", { name: "Keep my edits", exact: true }).click();
  await page.getByRole("button", { name: "Save corrections", exact: true }).click();
  await expect(page.getByText(/corrections saved/i)).toBeVisible();
  const stored = (await evidence(request)).preferences.A;
  expect(stored.revision).toBe(2);
  expect(stored.facet_weights).toEqual({ traditional_2d_fighter: 0.5 });
  await page.goto("/decision-report");
  await expect(page.getByTestId("run-provenance")).not.toHaveAttribute(
    "data-run-id",
    original.run.run_id,
  );
  expect((await current(page)).quota.used).toBe(0);
  expect((await evidence(request)).workflow.A.runs).toHaveLength(before + 1);
});
