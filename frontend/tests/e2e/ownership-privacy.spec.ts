import { randomUUID } from "node:crypto";
import {
  test,
  expect,
  API,
  IDS,
  login,
  ready,
  current,
  evidence,
  control,
  privateApi,
  identity,
  switchAccount,
  screenshot,
  focus,
  waitControl,
  openDisclosure,
} from "./helpers";

test("plans, visibility and store telemetry are not reported outcomes; exact event replay is once", async ({
  page,
  request,
}) => {
  await login(page);
  const initial = await ready(page, request);
  const lead = page.getByTestId("decision-card").first();
  const bodies: Record<string, unknown>[] = [];
  page.on("request", (r) => {
    if (/\/events$/.test(r.url()) && r.method() === "POST") bodies.push(r.postDataJSON());
  });
  await lead.getByRole("button", { name: "Playing tonight", exact: true }).click();
  await expect(lead.getByText(/plan saved/i).first()).toBeVisible();
  let proof = (await evidence(request)).workflow.A;
  expect(proof.events.intended_play).toBe(1);
  expect(proof.events.started_reported ?? 0).toBe(0);
  expect(proof.events.enjoyed_reported ?? 0).toBe(0);
  const planned = bodies.find((body) => body.kind === "intended_play")!;
  expect(planned).toMatchObject({ impression_id: initial.run.lead!.impression_id });
  expect(Object.keys(planned).sort()).toEqual(["event_id", "impression_id", "kind"]);
  const replay = await privateApi(
    page,
    `/recommend/runs/${initial.run.run_id}/events`,
    "POST",
    planned,
  );
  expect(replay.status).toBe(200);
  expect((await evidence(request)).workflow.A.events.intended_play).toBe(1);
  await lead.getByText("More options", { exact: true }).click();
  await lead.getByRole("button", { name: "I started it", exact: true }).click();
  await expect(lead.getByText(/report was saved/).first()).toBeVisible();
  proof = (await evidence(request)).workflow.A;
  expect(proof.events.started_reported).toBe(1);
  expect(proof.events.enjoyed_reported ?? 0).toBe(0);
  expect((await current(page)).quota.used).toBe(0);
});

test("this-run dismissal promotes an issued alternative and reloads without ranking or spending", async ({
  page,
  request,
}) => {
  await login(page);
  const initial = await ready(page, request);
  const before = (await evidence(request)).workflow.A.runs.length;
  const first = page.getByTestId("decision-card").first();
  await first.getByText("More options", { exact: true }).click();
  await first.getByRole("button", { name: "Skip this pick", exact: true }).click();
  await expect(page.getByTestId("decision-card").first()).toHaveAttribute(
    "data-impression-id",
    initial.run.alternatives[0].impression_id,
  );
  await page.reload();
  await expect(page.getByTestId("decision-card").first()).toHaveAttribute(
    "data-impression-id",
    initial.run.alternatives[0].impression_id,
  );
  expect((await evidence(request)).workflow.A.runs).toHaveLength(before);
  expect((await evidence(request)).workflow.A.events.dismissed).toBe(1);
  expect((await current(page)).quota.used).toBe(0);
});

test("game-state revision conflict retains the actual draft and explicit reapply is free", async ({
  page,
  request,
}) => {
  await login(page);
  const initial = await ready(page, request);
  const app = initial.run.lead!.app_id;
  const editor = page.getByTestId("decision-card").first();
  await editor.getByText("More options", { exact: true }).click();
  await editor.getByText("Correct this game or exclude it", { exact: true }).click();
  await editor.getByRole("combobox", { name: /^Enjoyment report/ }).selectOption("not_for_me");
  const concurrent = await privateApi(page, `/library/games/${app}/state`, "PATCH", {
    expected_revision: 0,
    status: "paused",
    excluded: false,
    enjoyment: null,
    platform: null,
    note: null,
  });
  expect(concurrent.status).toBe(200);
  await editor.getByRole("button", { name: "Save game correction", exact: true }).click();
  await expect(editor.getByText(/This game changed in another view/)).toBeVisible();
  await expect(editor.getByRole("combobox", { name: /^Enjoyment report/ })).toHaveValue(
    "not_for_me",
  );
  await editor.getByRole("button", { name: "Reload revision, keep draft", exact: true }).click();
  await editor.getByRole("button", { name: "Save game correction", exact: true }).click();
  await expect(page.getByTestId("run-provenance")).not.toHaveAttribute(
    "data-run-id",
    initial.run.run_id,
  );
  const persisted = await privateApi<{ revision: number; enjoyment: string }>(
    page,
    `/library/games/${app}/state`,
  );
  expect(persisted.body).toMatchObject({ revision: 2, enjoyment: "not_for_me" });
  expect((await current(page)).quota.used).toBe(0);
});

test("B cannot read A run/events and export/profile identity always comes from B session", async ({
  page,
  context,
  request,
}) => {
  const a = await login(page);
  const saved = await ready(page, request);
  const second = await context.newPage();
  const b = await switchAccount(second, "B");
  expect((await privateApi(second, `/recommend/runs/${saved.run.run_id}`)).status).toBe(404);
  expect((await privateApi(second, `/recommend/runs/${saved.run.run_id}/events`)).status).toBe(404);
  expect((await privateApi(second, "/preferences", "GET", undefined, a)).status).toBe(409);
  const exported = await privateApi<{ steam_id: string; users: { steam_id: string }[] }>(
    second,
    `/me/export?steam_id=${IDS.A}`,
  );
  expect(exported.status).toBe(200);
  expect(exported.body!.steam_id).toBe(IDS.B);
  expect(JSON.stringify(exported.body)).not.toContain(IDS.A);
  // B's first sync is still publishing, so /profile may answer 409 inputs_changed with
  // retry_after until the inputs settle; the identity it finally reports must be B's.
  await expect
    .poll(async () => privateApi<{ steam_id: string }>(second, `/profile?steam_id=${IDS.A}`), {
      timeout: 20000,
    })
    .toMatchObject({ status: 200, body: { steam_id: IDS.B } });
  expect((await identity(second)).account_incarnation).toBe(b.account_incarnation);
});

test("real export and guarded deletion reject a surviving stale Redis session after same-Steam relogin", async ({
  page,
  context,
  request,
}) => {
  const old = await login(page);
  const saved = await ready(page, request);
  await privateApi(page, `/recommend/runs/${saved.run.run_id}/events`, "POST", {
    event_id: randomUUID(),
    impression_id: saved.run.lead!.impression_id,
    kind: "intended_play",
  });
  await page.goto("/dna");
  await expect(
    page.getByRole("heading", { name: "Your gaming profile", exact: true }),
  ).toBeVisible();
  await openDisclosure(page, "Your preferences");
  await page.getByRole("combobox", { name: /^Traditional 2D fighters/ }).selectOption("1.5");
  const updatedProfile = page.waitForResponse(
    (r) => r.url() === `${API}/profile` && r.status() === 200,
  );
  await page.getByRole("button", { name: "Save corrections", exact: true }).click();
  await expect(page.getByText(/corrections saved/i)).toBeVisible();
  await (await updatedProfile).finished();
  await expect(
    page.getByRole("heading", { name: "Your gaming profile", exact: true }),
  ).toBeVisible();
  const downloadPending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data", exact: true }).click();
  const download = await downloadPending;
  expect(download.suggestedFilename()).toBe("hyperion-owner-export.json");
  const stream = await download.createReadStream();
  if (!stream) throw new Error("Synthetic export download stream unavailable");
  const chunks: Buffer[] = [];
  for await (const chunk of stream) chunks.push(Buffer.from(chunk));
  const exported = JSON.parse(Buffer.concat(chunks).toString("utf8"));
  expect(exported.schema_version).toBe(1);
  expect(exported.steam_id).toBe(IDS.A);
  expect(exported.recommendation_runs).toHaveLength(1);
  expect(Object.keys(exported).length).toBeGreaterThanOrEqual(30);
  await screenshot(page, "privacy-synthetic");
  await page.getByRole("button", { name: "Delete my Hyperion data", exact: true }).click();
  const checkbox = page.getByRole("checkbox", { name: /I understand this removes/ });
  await expect(checkbox).toBeFocused();
  await page.getByRole("button", { name: "Cancel deletion", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Delete my Hyperion data", exact: true }),
  ).toBeFocused();
  const cookie = (await context.cookies(API)).find((item) => item.name === "hyperion_session");
  if (!cookie) throw new Error("Synthetic session was not issued");
  // The value remains in this process only; never included in assertions, logs or artifacts.
  const retained = cookie.value;
  await control(request, "pause");
  await control(request, "fault", { name: "revoke" });
  await page.getByRole("button", { name: "Delete my Hyperion data", exact: true }).click();
  await checkbox.check();
  await page
    .getByRole("button", { name: "Permanently delete my Hyperion data", exact: true })
    .click();
  await expect(page.getByRole("link", { name: "Connect Steam", exact: true })).toBeVisible();
  let proof = await evidence(request);
  expect(proof.workflow.A.generation).toBeNull();
  expect(proof.workflow.A.runs).toHaveLength(0);
  expect(proof.session_counts.A).toBeGreaterThan(0);
  const replacement = await login(page);
  expect(replacement.account_incarnation).not.toBe(old.account_incarnation);
  const stale = await context.request.get(`${API}/me`, {
    headers: { Cookie: `hyperion_session=${retained}` },
  });
  expect(stale.status()).toBe(401);
  proof = await evidence(request);
  expect(proof.workflow.A.profile_count).toBe(0);
  expect(proof.workflow.A.runs).toHaveLength(0);
  expect(proof.workflow.A.events).toEqual({});
  expect(proof.preferences.A).toMatchObject({ revision: 0, facet_weights: {} });
  expect(proof.session_counts.A).toBeGreaterThan(1);
  expect((await identity(page)).account_incarnation).toBe(replacement.account_incarnation);
});

test("real Redis session expiry clears private UI without erasing persisted account data", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  // The lead card posts a one-shot impression_visible event a second after it is visible. Let
  // that authenticated request land first, or it renews the idle TTL right after the expiry.
  await expect
    .poll(async () => (await evidence(request)).workflow.A.events.impression_visible ?? 0)
    .toBeGreaterThan(0);
  await control(request, "expire", { account: "A" });
  // Token-only readback does not renew the actual idle session TTL.
  await expect.poll(async () => (await evidence(request)).session_counts.A).toBe(0);
  expect(
    await page.evaluate(
      async (api) => (await fetch(`${api}/me`, { credentials: "include" })).status,
      API,
    ),
  ).toBe(401);
  await focus(page);
  await expect(page.getByRole("link", { name: "Connect Steam", exact: true })).toBeVisible();
  await expect(page.getByTestId("decision-card")).toHaveCount(0);
  expect((await evidence(request)).workflow.A.runs.length).toBeGreaterThan(0);
});

test("held permanent correction survives this-run dismissal unmount and regenerates once for free", async ({
  page,
  request,
}) => {
  await login(page);
  const initial = await ready(page, request);
  const app = initial.run.lead!.app_id;
  const count = (await evidence(request)).workflow.A.runs.length;
  const card = page.getByTestId("decision-card").first();
  await card.getByText("More options", { exact: true }).click();
  await card.getByText("Correct this game or exclude it", { exact: true }).click();
  await card
    .getByRole("checkbox", { name: "Exclude from future suggestions", exact: true })
    .check();
  await waitControl(request, "state", "arm", { app_id: app });
  await card.getByRole("button", { name: "Save game correction", exact: true }).click();
  await expect.poll(async () => (await waitControl(request, "state", "status")).held).toBe(true);
  await card.getByRole("button", { name: "Skip this pick", exact: true }).click();
  await expect(page.getByTestId("decision-card").first()).not.toHaveAttribute(
    "data-impression-id",
    initial.run.lead!.impression_id,
  );
  await waitControl(request, "state", "release");
  await expect(page.getByTestId("run-provenance")).not.toHaveAttribute(
    "data-run-id",
    initial.run.run_id,
  );
  const updated = await current(page);
  expect(updated.run.items.some((item) => item.app_id === app)).toBe(false);
  expect(updated.quota.used).toBe(0);
  expect((await evidence(request)).workflow.A.runs).toHaveLength(count + 1);
});

test("export overlapping real post-correction profile activity completes without serialization failure", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  await page.goto("/dna");
  await expect(
    page.getByRole("heading", { name: "Your gaming profile", exact: true }),
  ).toBeVisible();
  await openDisclosure(page, "Your preferences");
  await page
    .getByRole("combobox", { name: "Traditional 2D fighters", exact: true })
    .selectOption("1.5");
  await control(request, "export_race", { phase: "arm" });
  try {
    await page.getByRole("button", { name: "Save corrections", exact: true }).click();
    await expect
      .poll(async () => (await control(request, "export_race", { phase: "status" })).profile_held)
      .toBe(true);
    await page.getByRole("button", { name: "Download my data", exact: true }).click();
    await expect
      .poll(
        async () => (await control(request, "export_race", { phase: "status" })).export_snapshotted,
      )
      .toBe(true);
    await control(request, "export_race", { phase: "release" });
    // A pre-header server failure may close the network request without a response event.
    // Observe the actual UI outcome, retaining the product regression without timeout/xfail.
    const success = "Export download started. Keep the file somewhere private.";
    const failure =
      "We could not download your complete export. Check your connection and try Download my data again.";
    const outcome = page
      .getByText(success, { exact: true })
      .or(page.getByText(failure, { exact: true }));
    await outcome.waitFor({ state: "visible" });
    expect(await outcome.innerText()).toBe(success);
  } finally {
    await control(request, "export_race", { phase: "release" });
  }
});
