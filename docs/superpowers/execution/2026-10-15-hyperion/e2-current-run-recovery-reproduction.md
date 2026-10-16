# E2 actual current-run recovery reproduction

Blocking UI behavior observed on exact accepted `860a023082ef6f9cea0c11eea10704da7b91221f`, adopted in Q1 merge `4e1d9d609eebd79109be49c631c39290336e1dac`. Q1 made no production edits. Selected checkout is `X:/Projects/Hyperion-worktrees/browser-workflows`, branch `codex/hyperion-browser-workflows`; exact final owned checkpoint follows in coordinator handoff.

Verified Node executable: `C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q1-node-22.23.3-20261016/node-v22.23.3-win-x64/node.exe`, actual v22.23.3. Official ZIP checksum matched `2b0ff57b049cda1bbcea2240eec20467018713c1efe1f7360c2681859b90ed71` before extraction into a new task C cache. PATH changes were process-only. Python is `X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe`, actual3.12.13 with selected-source PYTHONPATH. Frontend modules are task-owned/frozen. Browser cache remains `C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/browser-runtime-preflight-20261016` (Playwright1.64.1/Chromium1248), and shell is explicit `C:/Program Files/Git/bin/bash.exe`. No global/F1 environment, dependency lock or browser install change.

## Reproduction and actual result

1. Actual anonymous Connect Steam login, first-login queue, synthetic outbound ingestion and real worker/profile/current decision.
2. Hold only the actual dismissal-triggered **free** POST response after domain execution. Its body/headers remain unchanged.
3. Advance guarded test-process clock86400 seconds, enter real AccountShell checking through held `/me`, deliver original POST201, wait `response.finished()`, release `/me`.
4. Perform explicit second focus **after** the old POST settles and account checking ends. Revalidate current run.

Focused run `388742e30926` observed `fresh=false`, stale reasons `profile_changed`, `as_of_day_changed`, `dismissal_changed` for over10seconds after that explicit focus. Retry stayed visible; quota used0 and forced runs0. HTTP observation: one original POST `/recommend/runs`201, subsequent `/me`200 and current GET200, no further POST. Repeated GETs include explicit diagnostic probes, not proof of an automatic UI polling loop. Same account/incarnation throughout; no paid spend or account rebinding.

The focused batch was **3 passed /1 failed1.0m**: corrected isolated expiry PASS (real free update settled, candidate removed then restored, quota0), this diagnostic FAIL, late-A/B PASS, immediately following blocked-sparse PASS.27 focused guard/compat/provider/diagnostic checks passed11.08s and build passed. Both app processes stopped/waited before exact D0/state teardown then journal/check/log scratch deletion.

Actual source seam: `frontend/src/app/decision-report/decision-report-client.tsx`: `read()`126; stale-generation condition153 requires `!pending.current`; unresolved same-scope handling190-200 sets needsRecovery for interrupted work; cleanup `cancel`236-240 fences old response. The unresolved free operation blocks a new current-input free update after settlement. This identifies investigation points, not permission for generic pending clearing or replacement request IDs. Preserve manual uncertain **paid** recovery, exact originating IDs, A10, history, selection and existing U3 cases.

Original full batch `02fa47e7ff66` on the same source/Node was27 passed/2 failed4.8m, all29 ran. E1 retained export concurrency **passed**. Expiry test clock jumped while its real free POST was still in flight: started03:41:40.627UTC, clock advanced03:41:40.757, old-as_of POST201 committed03:41:42.580. Its corrected isolated case now waits actual freshness before the controlled expiry jump. Stable completed-run midnight replay does not cover this in-flight boundary.

The other failure was test-only `/__test/workflow/reset`500 before the blocked-sparse body. Cause remains **unknown**, not fixed or classified: old tail-only diagnostics omitted its exception before owned log deletion. The focused late-A then blocked sequence passed. Secret-safe exception-class/WinError summaries were added and unit tested; no reset retry, guard weakening or host tuning. Final common-head full matrix must run with these diagnostics.

## Run and preserved source

Use the verified Node directory first on process PATH, selected `backend/src` and `backend` on PYTHONPATH, the interpreter/cache/Git Bash above, then `python -m tests.e2e_runner midnight-overlap-diagnostic.spec.ts`. The runner alone creates/migrates/verifies its disposable D0 project and initializes owned journals before apps; never supply operator datastore/journal paths. Random control token stays request-only; no token values/cookies/headers/raw payloads/traces are recorded here.

Q1 promoted the exact diagnostic to a retained regression in `frontend/tests/e2e/midnight-overlap-diagnostic.spec.ts`, preserving all original29 cases (only the separately approved expiry synchronization changed). Discovery now proves **30 tests in6 files**, not31. Helpers import actual login/session/CSRF/account routes and token-only barriers/readback; no frontend API mock or manufactured profile/run.

Exact promoted test SHA256: `71805df43dca434e8c34fb260fc00cbbf00a4dc7ad0350a76ff4b0238e625972`. Its complete source follows.

```ts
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

```
