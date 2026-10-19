import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PlaystationPanel } from "./playstation-panel";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
  account: { accountIncarnation: "account-a", epoch: 1, checking: false },
}));
vi.mock("./account-shell", () => ({ useAccountScope: () => mocks.account }));
vi.mock("@/lib/api", () => ({
  jsonRequest: mocks.request,
  assertAccountScope: (scope: { epoch: number }) => {
    if (scope.epoch !== mocks.account.epoch) throw new Error("account changed");
  },
  ApiError: class extends Error {},
}));
beforeEach(() => {
  mocks.account = { accountIncarnation: "account-a", epoch: 1, checking: false };
  mocks.request
    .mockReset()
    .mockResolvedValue({ connected: false, configured: true, streams: [], counts: {}, games: [] });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it("counts all included games separately from records and hides matching diagnostics", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example",
    streams: [],
    games: [],
    counts: {
      game: 111,
      game_history: 101,
      profile_game_records: 101,
      profile_games: 99,
      native_games: 20,
      matched_games: 79,
      matched_game_records: 81,
      media_records: 10,
      earned: 850,
    },
  });
  render(<PlaystationPanel />);
  expect(await screen.findByText("99 games in your profile")).toBeVisible();
  expect(screen.getByText(/101 game records/)).not.toBeVisible();
  expect(screen.getByText(/20 games without a recommendation catalog match/)).not.toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText(/101 game records/)).toBeVisible();
  expect(screen.getByText(/10 media records excluded/)).toBeVisible();
});

it("keeps the token masked and clears it immediately on submission", async () => {
  render(<PlaystationPanel />);
  const token = await screen.findByLabelText("PlayStation session token");
  expect(token).toHaveAttribute("type", "password");
  fireEvent.change(token, { target: { value: "a".repeat(64) } });
  fireEvent.click(screen.getByRole("button", { name: "Connect PlayStation" }));
  await waitFor(() => expect(token).toHaveValue(""));
  expect(mocks.request).toHaveBeenCalledWith(
    "/connections/playstation",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ npsso: "a".repeat(64) }),
    }),
    expect.objectContaining({ accountIncarnation: "account-a" }),
  );
});

it("keeps game history collapsed and includes console games without claiming Steam ownership", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example",
    streams: [],
    counts: {},
    games: [
      {
        source_key: "new",
        name: "Bloodborne",
        profile_included: true,
        catalog_app_id: null,
        playtime_seconds: 7200,
      },
    ],
    unmatched_games: [{ source_key: "old", name: "Older console exclusive" }],
  });
  render(<PlaystationPanel />);
  expect(await screen.findByText("Bloodborne")).not.toBeVisible();
  expect(screen.getByRole("button", { name: /Disconnect/ })).not.toBeVisible();
  fireEvent.click(screen.getByText(/Recently played games/));
  expect(screen.getByText("Bloodborne")).toBeVisible();
  expect(screen.getByText("Included in your profile")).toBeVisible();
  expect(screen.queryByText(/do not influence suggestions/)).toBeNull();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText("Older console exclusive")).toBeVisible();
  fireEvent.click(screen.getByText("Manage connection"));
  expect(screen.getByRole("button", { name: /Disconnect/ })).toBeVisible();
});

it("keeps update failures actionable outside advanced details", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example",
    counts: {},
    games: [],
    streams: [
      {
        kind: "games",
        status: "failed",
        error_code: "private_or_unavailable",
        last_success_at: null,
      },
    ],
  });
  render(<PlaystationPanel />);
  expect(await screen.findByText(/Check your PlayStation privacy settings/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Sync now" })).toBeEnabled();
});

it("clears private input and history when the account changes", async () => {
  const view = render(<PlaystationPanel />);
  const token = await screen.findByLabelText("PlayStation session token");
  fireEvent.change(token, { target: { value: "a".repeat(64) } });
  mocks.account = { accountIncarnation: "account-b", epoch: 2, checking: false };
  view.rerender(<PlaystationPanel />);
  await waitFor(() => expect(screen.getByLabelText("PlayStation session token")).toHaveValue(""));
});

it("retries a failed status read without reloading the page", async () => {
  mocks.request
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue({ connected: false, configured: true, streams: [], counts: {}, games: [] });
  render(<PlaystationPanel />);
  expect(await screen.findByRole("alert")).toHaveTextContent(/Could not load PlayStation status/);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByLabelText("PlayStation session token")).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("announces newly imported data once and discards an old account's delayed poll", async () => {
  vi.useFakeTimers();
  const initial = {
    connected: true,
    configured: true,
    online_id: "Example",
    counts: {},
    games: [],
    streams: [{ kind: "games", status: "running", error_code: null, last_success_at: null }],
  };
  const completed = {
    ...initial,
    counts: { profile_games: 99 },
    streams: [
      {
        kind: "games",
        status: "succeeded",
        error_code: null,
        last_success_at: "2026-10-19T03:00:00Z",
      },
    ],
  };
  const changes: unknown[] = [];
  const changed = (event: Event) => changes.push((event as CustomEvent).detail);
  window.addEventListener("hyperion:connected-history-changed", changed);
  mocks.request.mockResolvedValueOnce(initial).mockResolvedValue(completed);
  const view = render(<PlaystationPanel />);
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(screen.getByText("99 games in your profile")).toBeVisible();
  expect(changes).toEqual([{ accountIncarnation: "account-a", epoch: 1 }]);
  await act(() => vi.advanceTimersByTimeAsync(30000));
  expect(changes).toHaveLength(1);
  let finish!: (result: unknown) => void;
  mocks.request.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  await act(() => vi.advanceTimersByTimeAsync(30000));
  mocks.account = { accountIncarnation: "account-b", epoch: 2, checking: false };
  mocks.request.mockResolvedValue({
    connected: false,
    configured: true,
    streams: [],
    counts: {},
    games: [],
  });
  view.rerender(<PlaystationPanel />);
  await act(async () => {
    finish({ ...completed, counts: { profile_games: 100 } });
  });
  expect(screen.queryByText(/games in your profile/)).toBeNull();
  expect(changes).toHaveLength(1);
  window.removeEventListener("hyperion:connected-history-changed", changed);
});

it("cannot restore disconnected history from an already pending status poll", async () => {
  vi.useFakeTimers();
  const previous = {
    connected: true,
    configured: true,
    online_id: "Example",
    counts: {},
    streams: [],
    games: [{ source_key: "old", name: "Bloodborne", playtime_seconds: 120 }],
  };
  mocks.request.mockResolvedValue(previous);
  render(<PlaystationPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  let finish!: (result: unknown) => void;
  mocks.request.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  await act(() => vi.advanceTimersByTimeAsync(30000));
  mocks.request.mockImplementation(async (_url, init) => {
    if (init.method === "DELETE") return undefined;
    throw new Error("offline");
  });
  const race = () => finish(previous);
  window.addEventListener("hyperion:connected-history-changed", race, { once: true });
  fireEvent.click(screen.getByText("Manage connection"));
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: /Disconnect & remove/ }));
    await vi.advanceTimersByTimeAsync(0);
  });
  expect(screen.getByRole("alert")).toHaveTextContent(/Could not load PlayStation status/);
  expect(screen.queryByText("Bloodborne")).toBeNull();
  expect(screen.queryByText("Example")).toBeNull();
});

it("explains trophy-only history separately from game-record totals in advanced details", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example",
    games: [],
    streams: [],
    counts: { profile_games: 87, profile_game_records: 101, trophy_only_games: 1 },
    unmatched_games: [
      {
        source_key: "trophy:old",
        name: "FIFA 15",
        history_source: "trophies",
        playtime_seconds: null,
      },
    ],
  });
  render(<PlaystationPanel />);
  expect(await screen.findByText("87 games in your profile")).toBeVisible();
  expect(screen.getByText(/1 additional game found through trophy history/)).not.toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText(/1 additional game found through trophy history/)).toBeVisible();
  expect(screen.getByText(/101 game records/)).toBeVisible();
  expect(screen.getByText(/FIFA 15.*trophy history/)).toBeVisible();
});
