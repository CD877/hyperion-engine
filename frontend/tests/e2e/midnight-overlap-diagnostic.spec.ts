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
  waitControl,
} from "./helpers";

// Actual day-boundary recovery regression; original response/route behavior stays unchanged.
test("midnight overlap diagnostic checks explicit post-settle focus recovery", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  const trace: { method: string; path: string; status: number }[] = [];
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (
      url.origin === API &&
      ["/recommend/runs", "/recommend/runs/current", "/me"].includes(url.pathname)
    ) {
      trace.push({
        method: response.request().method(),
        path: url.pathname,
        status: response.status(),
      });
    }
  });
  await waitControl(request, "run", "arm");
  const completed = page.waitForResponse(
    (response) =>
      response.url() === `${API}/recommend/runs` && response.request().method() === "POST",
  );
  try {
    const card = page.getByTestId("decision-card").first();
    await card.getByText("Skip this suggestion", { exact: true }).click();
    await card.getByRole("combobox", { name: /^Dismissal scope/ }).selectOption("until_tomorrow");
    await card.getByRole("button", { name: "Not for me tonight", exact: true }).click();
    await expect.poll(async () => (await waitControl(request, "run", "status")).held).toBe(true);
    await control(request, "clock", { seconds: 86400 });
    await waitControl(request, "me", "arm");
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await expect.poll(async () => (await waitControl(request, "me", "status")).held).toBe(true);
    await expect(page.getByText("Checking Steam connection\u2026", { exact: true })).toBeVisible();
    await waitControl(request, "run", "release");
    await (await completed).finished();
    await waitControl(request, "me", "release");
    await expect(page.getByText("Checking Steam connection\u2026", { exact: true })).toHaveCount(0);
    const settledCheck = page.waitForResponse(
      (response) => response.url() === `${API}/me` && response.status() === 200,
    );
    await focus(page);
    await (await settledCheck).finished();
    await expect(page.getByText("Checking Steam connection\u2026", { exact: true })).toHaveCount(0);
    try {
      await expect
        .poll(async () => (await current(page)).freshness.matches_current_inputs)
        .toBe(true);
    } finally {
      const saved = await current(page);
      const proof = await evidence(request);
      console.log(
        "Q1_POST_SETTLE_DIAGNOSTIC " +
          JSON.stringify({
            fresh: saved.freshness.matches_current_inputs,
            staleReasons: saved.freshness.stale_reasons,
            quotaUsed: saved.quota.used,
            forcedRuns: proof.workflow.A.runs.filter((run) => run.forced).length,
            retryVisible: await page
              .getByRole("button", { name: "Retry", exact: true })
              .isVisible(),
            trace,
          }),
      );
    }
  } finally {
    await waitControl(request, "run", "release");
    await waitControl(request, "me", "release");
  }
});
