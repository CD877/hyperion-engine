import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { SyncPanel } from "./sync-panel";
import { syncFixture } from "@/test-fixtures/private-api";
import { setAccountSession } from "@/lib/api";
vi.mock("./account-shell", () => ({
  useAccountScope: () => ({
    steamId: "76561198000000001",
    accountIncarnation: "00000000-0000-0000-0000-000000000001",
    epoch: 1,
    checking: false,
  }),
}));
const mocks = vi.hoisted(() => ({ fetch: vi.fn(), start: vi.fn() }));
vi.mock("@/lib/sync-api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sync-api")>()),
  fetchSyncStatus: mocks.fetch,
  startSync: mocks.start,
}));
beforeEach(() => {
  setAccountSession({
    accountIncarnation: "00000000-0000-0000-0000-000000000001",
    epoch: 1,
    checking: false,
  });
  mocks.fetch.mockReset();
  mocks.start.mockReset();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
const stage = (label: string) => screen.getByText(label, { selector: "dt" }).nextElementSibling;
const RAW = /never_synced|not_started|succeeded|running|partial|blocked|failed|_/;
it("observes automatic first sync without enqueuing on mount or showing 0/0", async () => {
  mocks.fetch.mockResolvedValue(syncFixture({ status: "running" }));
  render(<SyncPanel />);
  expect(await screen.findByText("Syncing your Steam library…")).toBeVisible();
  expect(mocks.start).not.toHaveBeenCalled();
  expect(screen.queryByText(/0\s*\/\s*0|0%/)).toBeNull();
  expect(screen.queryByText(/of 0/)).toBeNull();
  expect(screen.getByRole("status").textContent).not.toMatch(RAW);
});
it("keeps last successful data and privacy uncertainty with a fallback", async () => {
  const old = syncFixture();
  mocks.fetch.mockResolvedValue(
    syncFixture({
      status: "partial",
      freshness: "partial",
      last_success_at: "2026-05-11T10:00:00Z",
      stages: {
        ...old.stages,
        library: {
          ...old.stages.library,
          status: "blocked",
          error_code: "private_or_unavailable",
          last_success_at: "2026-05-11T10:00:00Z",
        },
      },
    }),
  );
  render(<SyncPanel />);
  expect(await screen.findByText(/last successful sync: .*11 May/i)).toBeVisible();
  expect(stage("Game library")).toHaveTextContent(
    /Couldn't read from Steam · last updated .*11 May/,
  );
  expect(screen.getByRole("status").textContent).not.toMatch(RAW);
  expect(screen.queryByText(/GMT|2026-05-11/)).toBeNull();
  expect(screen.getByRole("link", { name: /steam privacy settings/i })).toHaveAttribute(
    "href",
    "https://steamcommunity.com/my/edit/settings",
  );
  expect(screen.getByText(/private or temporarily unavailable/i)).toBeVisible();
  expect(screen.getByRole("link", { name: /continue with preferences/i })).toHaveAttribute(
    "href",
    "/dna#preferences",
  );
  expect(screen.queryByText(/0 games owned/)).toBeNull();
});
it("notifies first usable profile before achievements finish and retains navigation on later failure", async () => {
  const ready = syncFixture();
  ready.status = "running";
  ready.profile_version = "v1";
  ready.stages.profile.status = "succeeded";
  ready.stages.achievements.status = "running";
  mocks.fetch.mockResolvedValue(ready);
  const onReady = vi.fn();
  render(<SyncPanel onReady={onReady} />);
  expect(await screen.findByRole("link", { name: /review my profile/i })).toBeVisible();
  expect(onReady).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("link", { name: /help me choose/i })).toHaveAttribute(
    "href",
    "/decision-report",
  );
});
it("labels source freshness separately and offers deliberate retry on provider failure", async () => {
  const f = syncFixture({ status: "failed" });
  f.stages.library.last_success_at = "2026-05-11T10:00:00Z";
  f.stages.recent.error_code = "provider_unavailable";
  mocks.fetch.mockResolvedValue(f);
  mocks.start.mockResolvedValue({ job_id: "job", status: "queued", coalesced: false });
  render(<SyncPanel />);
  expect(await screen.findByText(/Steam is temporarily unavailable/i)).toBeVisible();
  expect(stage("Game library")).toHaveTextContent(/^Out of date · last updated .*11 May/);
  expect(stage("Achievements")).toHaveTextContent("Not synced yet");
  expect(screen.getByText(/Recent activity: Steam is temporarily unavailable/)).toBeVisible();
  expect(screen.queryByText(/provider_unavailable/)).not.toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: /try sync again/i }));
  await waitFor(() => expect(mocks.start).toHaveBeenCalledTimes(1));
  expect(mocks.start.mock.calls[0][1]).toMatch(/^[a-f0-9-]{36}$/);
});
it("offers known-empty import a preferences route without inventing ownership counts", async () => {
  const f = syncFixture({ status: "succeeded" });
  f.stages.library.status = "succeeded";
  f.stages.library.last_success_at = "2026-10-15T12:00:00Z";
  mocks.fetch.mockResolvedValue(f);
  render(<SyncPanel />);
  expect(await screen.findByRole("link", { name: /continue with preferences/i })).toBeVisible();
});
it("polls active visible work only and stops on terminal state/unmount", async () => {
  vi.useFakeTimers();
  mocks.fetch
    .mockResolvedValueOnce(syncFixture({ status: "running" }))
    .mockResolvedValue(syncFixture({ status: "succeeded" }));
  render(<SyncPanel />);
  await vi.advanceTimersByTimeAsync(0);
  await vi.advanceTimersByTimeAsync(2000);
  expect(mocks.fetch).toHaveBeenCalledTimes(2);
  await vi.advanceTimersByTimeAsync(10000);
  expect(mocks.fetch).toHaveBeenCalledTimes(2);
  cleanup();
});
it("ignores a delayed hidden-tab poll after a newer visible response", async () => {
  let resolveOld!: (v: ReturnType<typeof syncFixture>) => void;
  mocks.fetch
    .mockImplementationOnce(
      () =>
        new Promise((r) => {
          resolveOld = r;
        }),
    )
    .mockResolvedValue(syncFixture({ status: "succeeded", profile_version: "new" }));
  render(<SyncPanel />);
  await waitFor(() => expect(mocks.fetch).toHaveBeenCalledTimes(1));
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
  fireEvent(document, new Event("visibilitychange"));
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  fireEvent(document, new Event("visibilitychange"));
  await screen.findByText("Up to date");
  await act(async () => {
    resolveOld(syncFixture({ status: "running" }));
  });
  expect(screen.getByText("Up to date")).toBeVisible();
});
it("pauses while hidden and slows active polling after one minute", async () => {
  vi.useFakeTimers();
  mocks.fetch.mockResolvedValue(syncFixture({ status: "running" }));
  render(<SyncPanel />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(60_000);
  });
  expect(mocks.fetch).toHaveBeenCalledTimes(31);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(4999);
  });
  expect(mocks.fetch).toHaveBeenCalledTimes(31);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1);
  });
  expect(mocks.fetch).toHaveBeenCalledTimes(32);
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
  fireEvent(document, new Event("visibilitychange"));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(30_000);
  });
  expect(mocks.fetch).toHaveBeenCalledTimes(32);
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  fireEvent(document, new Event("visibilitychange"));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
  expect(mocks.fetch).toHaveBeenCalledTimes(33);
  cleanup();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(30_000);
  });
  expect(mocks.fetch).toHaveBeenCalledTimes(33);
});
it("retains usable profile and per-stage success after a later failed refresh", async () => {
  vi.useFakeTimers();
  const initial = syncFixture({ status: "running", profile_version: "saved" });
  initial.stages.profile.status = "succeeded";
  initial.stages.library.last_success_at = "2026-05-11T10:00:00Z";
  mocks.fetch.mockResolvedValueOnce(initial).mockResolvedValue(syncFixture({ status: "failed" }));
  const onReady = vi.fn();
  render(<SyncPanel onReady={onReady} />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(2000);
  });
  expect(screen.getByRole("link", { name: /review my profile/i })).toBeVisible();
  expect(stage("Game library")).toHaveTextContent(/Out of date/);
  expect(onReady).toHaveBeenCalledTimes(1);
});
it("calls onReady once per published successful version while enrichment continues", async () => {
  vi.useFakeTimers();
  const first = syncFixture({ status: "running", profile_version: "first" });
  first.stages.profile.status = "succeeded";
  const newer = structuredClone(first);
  newer.profile_version = "second";
  mocks.fetch
    .mockResolvedValueOnce(first)
    .mockResolvedValueOnce(first)
    .mockResolvedValueOnce(newer)
    .mockResolvedValue({ ...newer, status: "succeeded" });
  const onReady = vi.fn();
  render(<SyncPanel onReady={onReady} />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(6000);
  });
  expect(onReady).toHaveBeenCalledTimes(2);
});
it("shows defensible positive check counts without a guessed percentage", async () => {
  const f = syncFixture({ status: "running" });
  f.stages.achievements = {
    ...f.stages.achievements,
    status: "running",
    completed_count: 3,
    total_count: 12,
  };
  mocks.fetch.mockResolvedValue(f);
  render(<SyncPanel />);
  expect(await screen.findByText("Syncing… 3 of 12 achievement checks")).not.toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText("Syncing… 3 of 12 achievement checks")).toBeVisible();
  expect(screen.queryByText(/25%/)).toBeNull();
});
it("keeps a status fetch failure actionable and focuses it", async () => {
  mocks.fetch.mockRejectedValueOnce(new Error("timeout")).mockResolvedValue(syncFixture());
  render(<SyncPanel />);
  const alert = await screen.findByRole("alert");
  // ActionableError focuses itself in a passive effect after it mounts; the element can be
  // in the DOM before that effect has flushed on a slow runner, so wait for the focus.
  await waitFor(() => expect(alert).toHaveFocus());
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Your library hasn't been synced yet")).toBeVisible();
});
it("keeps raw codes, versions and the Steam ID out of the default view", async () => {
  const f = syncFixture({ status: "partial", freshness: "partial", profile_version: "pv-123" });
  f.stages.profile.status = "succeeded";
  f.stages.achievements.status = "partial";
  f.stages.achievements.error_code = "malformed_response";
  mocks.fetch.mockResolvedValue(f);
  render(<SyncPanel context="profile" />);
  expect(await screen.findByText("Partly updated", { selector: "p" })).toBeVisible();
  expect(stage("Achievements")).toHaveTextContent("Partly updated");
  expect(screen.getByRole("status").textContent).not.toMatch(RAW);
  expect(screen.getByText(/Achievements: Steam sent incomplete data/)).toBeVisible();
  expect(screen.getByText(/pv-123/)).not.toBeVisible();
  expect(screen.getByText(/malformed_response/)).not.toBeVisible();
  expect(screen.queryByText(/76561198000000001/)).toBeNull();
  expect(screen.getByRole("heading", { name: "Steam" })).toBeVisible();
  expect(screen.queryByRole("link", { name: /review my profile/i })).toBeNull();
  expect(screen.getByRole("link", { name: /help me choose/i })).toBeVisible();
});

it("presents the profile-page Steam card in the shared connector frame", async () => {
  const f = syncFixture({
    status: "succeeded",
    freshness: "fresh",
    profile_version: "pv-1",
    last_success_at: "2026-10-19T14:05:00Z",
  });
  mocks.fetch.mockResolvedValue(f);
  render(<SyncPanel context="profile" />);
  expect(await screen.findByText(/^Up to date · /)).toBeVisible();
  expect(screen.getByRole("region", { name: "Steam" })).toHaveAttribute("id", "steam");
  expect(screen.getByRole("button", { name: /Sync my library again/ })).toBeVisible();
  expect(screen.getByText("Your library and playtime.")).toBeVisible();
});
