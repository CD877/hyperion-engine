import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { GogPanel } from "./gog-panel";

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
  ApiError: class extends Error {
    constructor(
      public status: number,
      message: string,
      public code?: string,
    ) {
      super(message);
    }
  },
}));
const disconnected = {
  connected: false,
  configured: true,
  online_id: null,
  streams: [],
  counts: {},
  games: [],
  recent_achievements: [],
};
beforeEach(() => {
  mocks.account = { accountIncarnation: "account-a", epoch: 1, checking: false };
  mocks.request.mockReset().mockResolvedValue(disconnected);
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it("submits only the username, as plain text, and clears the form afterwards", async () => {
  render(<GogPanel />);
  const username = await screen.findByLabelText("GOG username");
  expect(username).toHaveAttribute("type", "text");
  fireEvent.change(username, { target: { value: " example_player " } });
  fireEvent.click(screen.getByRole("button", { name: "Connect GOG" }));
  await waitFor(() => expect(username).toHaveValue(""));
  expect(mocks.request).toHaveBeenCalledWith(
    "/connections/gog",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ username: "example_player" }),
    }),
    expect.objectContaining({ accountIncarnation: "account-a" }),
  );
  expect(screen.queryByRole("alert")).toBeNull();
});

it("keeps the connect button disabled until the username could be a profile slug", async () => {
  render(<GogPanel />);
  const username = await screen.findByLabelText("GOG username");
  const connect = screen.getByRole("button", { name: "Connect GOG" });
  expect(connect).toBeDisabled();
  fireEvent.change(username, { target: { value: "a b" } });
  expect(connect).toBeDisabled();
  fireEvent.change(username, { target: { value: "example_player" } });
  expect(connect).toBeEnabled();
});

it("explains a private profile with the fixed server code and keeps the form", async () => {
  const { ApiError } = await import("@/lib/api");
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) => {
    if (init.method === "POST") throw new ApiError(400, "private", "private_profile");
    return disconnected;
  });
  render(<GogPanel />);
  fireEvent.change(await screen.findByLabelText("GOG username"), {
    target: { value: "example_player" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Connect GOG" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/public/i);
  expect(screen.getByLabelText("GOG username")).toBeVisible();
});

it("keeps history collapsed, never invents playtime, and flags quarantined unlock times", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example_Player",
    streams: [],
    counts: { game: 2, unlocked: 3, achievement: 7, quarantined_unlocks: 1 },
    games: [
      {
        source_key: "1207658930",
        game_id: "1207658930",
        title: "The Witcher 3: Wild Hunt",
        playtime_minutes: 6150,
        last_session: "2026-09-28T19:14:05+00:00",
        last_session_quarantine: null,
      },
      {
        source_key: "1207664643",
        game_id: "1207664643",
        title: "Baldur's Gate II: Enhanced Edition",
        playtime_minutes: null,
        last_session: null,
        last_session_quarantine: "missing",
      },
    ],
    recent_achievements: [
      {
        source_key: "1207658930:LIVING_LEGEND",
        name: "Living Legend",
        game_title: "The Witcher 3: Wild Hunt",
        rarity_percent: 12.3,
        unlock_time: "2024-09-28T19:14:05+00:00",
        unlock_time_quarantine: null,
      },
      {
        source_key: "1207658930:CLOCK_SKEW",
        name: "Time Traveller",
        game_title: "The Witcher 3: Wild Hunt",
        rarity_percent: 0.4,
        unlock_time: null,
        unlock_time_quarantine: "future",
      },
    ],
  });
  render(<GogPanel />);
  expect(await screen.findByText("2 games on your GOG profile")).toBeVisible();
  expect(screen.getByText("3 achievements unlocked")).toBeVisible();
  expect(screen.getByText("Example_Player")).toBeVisible();
  expect(screen.getByRole("cell", { name: /Witcher 3/ })).not.toBeVisible();
  fireEvent.click(screen.getByText(/Recently played games/));
  expect(screen.getByRole("cell", { name: /Witcher 3/ })).toBeVisible();
  expect(screen.getByText("102.5 h")).toBeVisible();
  expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
  expect(screen.queryByText("0 h")).toBeNull();
  fireEvent.click(screen.getByText(/Latest achievements/));
  expect(screen.getByText("Time Traveller")).toBeVisible();
  expect(screen.getByText(/Unlock time withheld/)).toBeVisible();
  expect(screen.getByText("12.3% of players")).toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText(/1 unlock time was withheld/)).toBeVisible();
  expect(screen.getByText(/7 achievement records imported across 2 games/)).toBeVisible();
});

it("keeps update failures actionable outside advanced details", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example_Player",
    counts: {},
    games: [],
    recent_achievements: [],
    streams: [
      {
        kind: "achievements",
        status: "blocked",
        error_code: "private_profile",
        last_success_at: null,
      },
    ],
  });
  render(<GogPanel />);
  expect(await screen.findByText(/profile is no longer public/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Sync now" })).toBeEnabled();
});

it("retries a failed status read without reloading the page", async () => {
  mocks.request.mockRejectedValueOnce(new Error("offline")).mockResolvedValue(disconnected);
  render(<GogPanel />);
  expect(await screen.findByRole("alert")).toHaveTextContent(/Could not load GOG status/);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("button", { name: "Connect GOG" })).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("disconnects from the manage section and clears imported history", async () => {
  const connected = {
    connected: true,
    configured: true,
    online_id: "Example_Player",
    counts: {},
    streams: [],
    games: [
      { source_key: "1", game_id: "1", title: "The Witcher 3: Wild Hunt", playtime_minutes: 10 },
    ],
    recent_achievements: [],
  };
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) => {
    if (init.method === "DELETE") return undefined;
    return connected;
  });
  render(<GogPanel />);
  expect(await screen.findByText("Example_Player")).toBeVisible();
  expect(screen.queryByLabelText("GOG username")).toBeNull();
  fireEvent.click(screen.getByText("Manage connection"));
  fireEvent.click(screen.getByRole("button", { name: /Disconnect & remove/ }));
  await waitFor(() =>
    expect(mocks.request).toHaveBeenCalledWith(
      "/connections/gog",
      expect.objectContaining({ method: "DELETE" }),
      expect.anything(),
    ),
  );
});

const importing = {
  connected: true,
  configured: true,
  online_id: "Example_Player",
  counts: { game: 0, unlocked: 0 },
  games: [],
  recent_achievements: [],
  streams: [
    { kind: "achievements", status: "queued", error_code: null, last_success_at: null },
    { kind: "games", status: "running", error_code: null, last_success_at: null },
  ],
};
const settled = {
  ...importing,
  counts: { game: 112, unlocked: 1340 },
  streams: importing.streams.map((s) => ({
    ...s,
    status: "succeeded",
    last_success_at: "2026-10-19T14:05:00Z",
  })),
};

it("rewards a completed import once with the real delta, then stays quiet", async () => {
  vi.useFakeTimers();
  const completions: unknown[] = [];
  const completed = (event: Event) => completions.push((event as CustomEvent).detail);
  window.addEventListener("hyperion:connector-completed", completed);
  mocks.request.mockResolvedValueOnce(importing).mockResolvedValue(settled);
  render(<GogPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByText("Importing")).toBeVisible();
  expect(screen.queryByRole("status")).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(screen.getByRole("status")).toHaveTextContent(
    "+112 games and 1,340 achievements imported from GOG.",
  );
  expect(screen.getByText(/^Up to date · /)).toBeVisible();
  await act(() => vi.advanceTimersByTimeAsync(30000));
  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(completions).toEqual([
    { accountIncarnation: "account-a", epoch: 1, platform: "gog", games: 112, unlocks: 1340 },
  ]);
  window.removeEventListener("hyperion:connector-completed", completed);
});

it("shows the quiet steady state on a fresh load, with no reward to re-announce", async () => {
  mocks.request.mockResolvedValue(settled);
  render(<GogPanel />);
  expect(await screen.findByText(/^Up to date · /)).toBeVisible();
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByRole("button", { name: "Sync now" })).toBeEnabled();
});

it("uses the shared frame: region named by the platform, pill, one primary action", async () => {
  render(<GogPanel />);
  const region = await screen.findByRole("region", { name: "GOG" });
  expect(region).toHaveAttribute("id", "gog");
  expect(screen.getByText("Not connected")).toBeVisible();
  expect(screen.getAllByRole("button")).toHaveLength(1);
});
