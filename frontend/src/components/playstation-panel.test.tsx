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
  expect(screen.getByText(/20 games without a game catalog match/)).not.toBeVisible();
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
  // A settled import adds data, so the profile refresh is quiet (no blanking).
  expect(changes).toEqual([{ accountIncarnation: "account-a", epoch: 1, quiet: true }]);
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

it("describes record identities in plain words inside advanced details and keeps uncertainty explicit", async () => {
  const game = "hyp_g_00000000-0000-4000-8000-000000000001";
  const release = "hyp_r_00000000-0000-4000-8000-000000000002";
  const source = "hyp_s_00000000-0000-4000-8000-000000000003";
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example",
    streams: [],
    counts: {},
    games: [
      {
        source_key: "CUSA13801_00",
        name: "Sekiro: Shadows Die Twice",
        category: "ps4_game",
        playtime_seconds: 7200,
        catalog_app_id: 814380,
        profile_included: true,
        identity_status: "release",
        hyperion_game_id: game,
        hyperion_release_id: release,
        hyperion_source_id: source,
        uncertain_hyperion_game_ids: [],
      },
      {
        source_key: "CUSA00917_00",
        name: "UNCHARTED: Legacy of Thieves Collection",
        category: "ps4_game",
        playtime_seconds: 3600,
        catalog_app_id: null,
        profile_included: true,
        identity_status: "uncertain",
        hyperion_game_id: null,
        hyperion_release_id: null,
        hyperion_source_id: "hyp_s_00000000-0000-4000-8000-000000000004",
        uncertain_hyperion_game_ids: ["hyp_g_00000000-0000-4000-8000-000000000005"],
      },
    ],
  });
  render(<PlaystationPanel />);
  const releaseText = await screen.findByText("Matched to this edition in the game catalog");
  expect(releaseText).not.toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  fireEvent.click(screen.getByText("Imported record details"));
  expect(releaseText).toBeVisible();
  expect(document.body.textContent).not.toMatch(/hyp_[grs]_|CUSA\d+_00|ps4_game|Hyperion game/);
  expect(
    screen.getByText(/Release not confirmed: conflicting edition or platform evidence/),
  ).toBeVisible();
  // The uncertain candidate is never presented as the record's identity.
  expect(screen.queryByText(/000000000005/)).toBeNull();
});

it("guides the token step as three numbered actions inside the same card", async () => {
  render(<PlaystationPanel />);
  const region = await screen.findByRole("region", { name: "PlayStation" });
  expect(region).toHaveAttribute("id", "playstation");
  expect(screen.getByText("Not connected")).toBeVisible();
  expect(screen.getByRole("link", { name: /Open PlayStation sign-in/ })).toHaveAttribute(
    "href",
    "https://www.playstation.com/",
  );
  expect(screen.getByRole("link", { name: /Open Sony’s session page/ })).toHaveAttribute(
    "href",
    "https://ca.account.sony.com/api/v1/ssocookie",
  );
  const steps = screen.getAllByRole("listitem");
  expect(steps).toHaveLength(3);
  expect(steps[2]).toContainElement(screen.getByLabelText("PlayStation session token"));
});

it("rewards a completed import with what now shapes the profile and links to it", async () => {
  vi.useFakeTimers();
  const completions: unknown[] = [];
  const completed = (event: Event) => completions.push((event as CustomEvent).detail);
  window.addEventListener("hyperion:connector-completed", completed);
  const importing = {
    connected: true,
    configured: true,
    online_id: "Example",
    counts: { profile_games: 0, earned: 0 },
    games: [],
    streams: [
      { kind: "games", status: "running", error_code: null, last_success_at: null },
      { kind: "trophies", status: "queued", error_code: null, last_success_at: null },
    ],
  };
  const settled = {
    ...importing,
    counts: { profile_games: 112, earned: 1340 },
    streams: importing.streams.map((s) => ({
      ...s,
      status: "succeeded",
      last_success_at: "2026-10-19T14:05:00Z",
    })),
  };
  mocks.request.mockResolvedValueOnce(importing).mockResolvedValue(settled);
  render(<PlaystationPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByText("Importing")).toBeVisible();
  await act(() => vi.advanceTimersByTimeAsync(3000));
  const reward = screen.getByRole("status");
  expect(reward).toHaveTextContent("+112 games and 1,340 trophies now shape your profile.");
  expect(screen.getByRole("link", { name: "See what changed" })).toHaveAttribute(
    "href",
    "#dna-card",
  );
  expect(completions).toEqual([
    {
      accountIncarnation: "account-a",
      epoch: 1,
      platform: "playstation",
      games: 112,
      unlocks: 1340,
    },
  ]);
  window.removeEventListener("hyperion:connector-completed", completed);
});
