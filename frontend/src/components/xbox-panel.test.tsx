import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { XboxPanel } from "./xbox-panel";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
  navigate: vi.fn(),
  account: { accountIncarnation: "account-a", epoch: 1, checking: false },
}));
vi.mock("./account-shell", () => ({ useAccountScope: () => mocks.account }));
vi.mock("@/lib/navigation", () => ({ navigateTo: mocks.navigate }));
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
  titles: [],
  recent_achievements: [],
};
beforeEach(() => {
  mocks.account = { accountIncarnation: "account-a", epoch: 1, checking: false };
  mocks.navigate.mockReset();
  mocks.request.mockReset().mockResolvedValue(disconnected);
  window.history.replaceState({}, "", "/dna");
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it("refreshes the profile once, quietly, when an import settles rather than on every poll", async () => {
  vi.useFakeTimers();
  const importing = (n: number) => ({
    ...disconnected,
    connected: true,
    online_id: "Gamer",
    counts: { titles: n, achievements: n * 10, unlocked: n * 5 },
    streams: [{ kind: "achievements", status: "running", error_code: null, last_success_at: null }],
  });
  const settled = {
    ...importing(4),
    streams: [
      {
        kind: "achievements",
        status: "succeeded",
        error_code: null,
        last_success_at: "2026-10-20T01:00:00Z",
      },
    ],
  };
  const changes: unknown[] = [];
  const changed = (event: Event) => changes.push((event as CustomEvent).detail);
  window.addEventListener("hyperion:connected-history-changed", changed);
  mocks.request
    .mockResolvedValueOnce(importing(1))
    .mockResolvedValueOnce(importing(2))
    .mockResolvedValueOnce(importing(3))
    .mockResolvedValue(settled);
  render(<XboxPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  await act(() => vi.advanceTimersByTimeAsync(3000));
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(changes).toHaveLength(0);
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(changes).toEqual([{ accountIncarnation: "account-a", epoch: 1, quiet: true }]);
  await act(() => vi.advanceTimersByTimeAsync(30000));
  expect(changes).toHaveLength(1);
  window.removeEventListener("hyperion:connected-history-changed", changed);
});

it("starts Microsoft sign-in only from the server-issued Microsoft URL", async () => {
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) =>
    init.method === "POST"
      ? { authorize_url: "https://login.live.com/oauth20_authorize.srf?state=signed" }
      : disconnected,
  );
  render(<XboxPanel />);
  fireEvent.click(await screen.findByRole("button", { name: "Connect Xbox" }));
  await waitFor(() =>
    expect(mocks.navigate).toHaveBeenCalledWith(
      "https://login.live.com/oauth20_authorize.srf?state=signed",
    ),
  );
  expect(mocks.request).toHaveBeenCalledWith(
    "/connections/xbox",
    expect.objectContaining({ method: "POST" }),
    expect.objectContaining({ accountIncarnation: "account-a" }),
  );
  expect(screen.queryByRole("alert")).toBeNull();
});

it("refuses to navigate anywhere but Microsoft even if the server says so", async () => {
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) =>
    init.method === "POST" ? { authorize_url: "https://evil.example/login" } : disconnected,
  );
  render(<XboxPanel />);
  fireEvent.click(await screen.findByRole("button", { name: "Connect Xbox" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/Could not start Xbox sign-in/);
  expect(mocks.navigate).not.toHaveBeenCalled();
});

it("shows the sign-in outcome carried back in the URL once and then clears it", async () => {
  window.history.replaceState({}, "", "/dna?xbox_error=xbox_adult_account_required&other=1");
  render(<XboxPanel />);
  expect(await screen.findByRole("alert")).toHaveTextContent(/adult/i);
  expect(window.location.search).toBe("?other=1");
});

it("explains that linking is unavailable until the server is configured", async () => {
  mocks.request.mockResolvedValue({ ...disconnected, configured: false });
  render(<XboxPanel />);
  expect(await screen.findByText(/needs its Microsoft app registration/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Connect Xbox" })).toBeNull();
});

it("keeps history collapsed, never invents playtime, and flags quarantined unlock times", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Gamer",
    streams: [],
    counts: { title: 2, unlocked: 3, quarantined_unlocks: 1 },
    titles: [
      {
        source_key: "1",
        title_id: "1",
        name: "Halo Infinite",
        platform: "XboxOne",
        minutes_played: 754,
        last_unlock: "2026-10-01T10:00:00+00:00",
      },
      {
        source_key: "2",
        title_id: "2",
        name: "Old 360 Game",
        platform: "Xbox360",
        minutes_played: null,
        last_unlock: null,
      },
    ],
    recent_achievements: [
      {
        source_key: "1:a",
        name: "First Blood",
        title_name: "Halo Infinite",
        gamerscore: 10,
        time_unlocked: "2026-10-01T10:00:00+00:00",
        time_unlocked_quarantine: null,
      },
      {
        source_key: "1:b",
        name: "Corrupt Clock",
        title_name: "Halo Infinite",
        gamerscore: 20,
        time_unlocked: null,
        time_unlocked_quarantine: "future",
      },
    ],
  });
  render(<XboxPanel />);
  expect(await screen.findByText("2 games in your Xbox history")).toBeVisible();
  expect(screen.getByText("3 achievements unlocked")).toBeVisible();
  expect(screen.getByText("Gamer")).toBeVisible();
  expect(screen.getByRole("cell", { name: /Halo Infinite/ })).not.toBeVisible();
  fireEvent.click(screen.getByText(/Recently played games/));
  expect(screen.getByRole("cell", { name: /Halo Infinite/ })).toBeVisible();
  expect(screen.getByText("12.6 h")).toBeVisible();
  expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
  expect(screen.queryByText("0 h")).toBeNull();
  fireEvent.click(screen.getByText(/Latest achievements/));
  expect(screen.getByText("Corrupt Clock")).toBeVisible();
  expect(screen.getByText(/Unlock time withheld/)).toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText(/1 unlock time was withheld/)).toBeVisible();
});

it("keeps update failures actionable outside advanced details", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Gamer",
    counts: {},
    titles: [],
    recent_achievements: [],
    streams: [
      {
        kind: "achievements",
        status: "blocked",
        error_code: "private_or_unavailable",
        last_success_at: null,
      },
    ],
  });
  render(<XboxPanel />);
  expect(await screen.findByText(/Check your Xbox privacy settings/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Sync now" })).toBeEnabled();
});

it("retries a failed status read without reloading the page", async () => {
  mocks.request.mockRejectedValueOnce(new Error("offline")).mockResolvedValue(disconnected);
  render(<XboxPanel />);
  expect(await screen.findByRole("alert")).toHaveTextContent(/Could not load Xbox status/);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("button", { name: "Connect Xbox" })).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("disconnects from the manage section and clears imported history", async () => {
  const connected = {
    connected: true,
    configured: true,
    online_id: "Gamer",
    counts: {},
    streams: [],
    titles: [{ source_key: "1", title_id: "1", name: "Halo Infinite", minutes_played: 10 }],
    recent_achievements: [],
  };
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) => {
    if (init.method === "DELETE") return undefined;
    return connected;
  });
  render(<XboxPanel />);
  expect(await screen.findByText("Gamer")).toBeVisible();
  fireEvent.click(screen.getByText("Manage connection"));
  fireEvent.click(screen.getByRole("button", { name: /Disconnect & remove/ }));
  await waitFor(() =>
    expect(mocks.request).toHaveBeenCalledWith(
      "/connections/xbox",
      expect.objectContaining({ method: "DELETE" }),
      expect.anything(),
    ),
  );
});

const importing = {
  connected: true,
  configured: true,
  online_id: "Gamer",
  counts: { title: 0, unlocked: 0 },
  titles: [],
  recent_achievements: [],
  streams: [
    { kind: "achievements", status: "queued", error_code: null, last_success_at: null },
    { kind: "titles", status: "running", error_code: null, last_success_at: null },
  ],
};
const settled = {
  ...importing,
  counts: { title: 112, unlocked: 1340 },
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
  render(<XboxPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByText("Importing")).toBeVisible();
  expect(screen.queryByRole("status")).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(screen.getByRole("status")).toHaveTextContent(
    "+112 games and 1,340 achievements imported from Xbox.",
  );
  expect(screen.getByText(/^Up to date · /)).toBeVisible();
  await act(() => vi.advanceTimersByTimeAsync(30000));
  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(completions).toEqual([
    { accountIncarnation: "account-a", epoch: 1, platform: "xbox", games: 112, unlocks: 1340 },
  ]);
  window.removeEventListener("hyperion:connector-completed", completed);
});

it("shows the quiet steady state on a fresh load, with no reward to re-announce", async () => {
  mocks.request.mockResolvedValue(settled);
  render(<XboxPanel />);
  expect(await screen.findByText(/^Up to date · /)).toBeVisible();
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByRole("button", { name: "Sync now" })).toBeEnabled();
});

it("uses the shared frame: region named by the platform, pill, one primary action", async () => {
  render(<XboxPanel />);
  const region = await screen.findByRole("region", { name: "Xbox" });
  expect(region).toHaveAttribute("id", "xbox");
  expect(screen.getByText("Not connected")).toBeVisible();
  expect(screen.getAllByRole("button")).toHaveLength(1);
});

const withReader = {
  ...disconnected,
  link_mode: null,
  reader: { available: true, online_id: "HyperionReader", operator: false },
};

it("lists every linked identity, keeps adding a gamertag open, and removes one on its own", async () => {
  const feed = (connection_id: string, online_id: string) => ({
    kind: "titles",
    status: "succeeded",
    error_code: null,
    last_success_at: "2026-10-22T09:00:00Z",
    connection_id,
    online_id,
  });
  const two = {
    ...withReader,
    connected: true,
    online_id: "Gamer",
    link_mode: "signed_in",
    counts: { title: 120, unlocked: 2000 },
    streams: [feed("a", "Gamer"), feed("b", "OldTag")],
    connections: [
      {
        id: "a",
        online_id: "Gamer",
        link_mode: "signed_in",
        counts: { title: 100, unlocked: 1500 },
        streams: [feed("a", "Gamer")],
      },
      {
        id: "b",
        online_id: "OldTag",
        link_mode: "gamertag",
        counts: { title: 20, unlocked: 500 },
        streams: [feed("b", "OldTag")],
      },
    ],
  };
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) =>
    init.method === "DELETE" ? undefined : two,
  );
  render(<XboxPanel />);
  expect(await screen.findByText("Gamer · OldTag")).toBeVisible();
  expect(screen.getByText(/2 Xbox accounts/)).toBeVisible();
  expect(screen.getByText(/add another gamertag/i)).toBeVisible();
  fireEvent.click(screen.getByText("Manage connection"));
  expect(screen.getByText("OldTag", { selector: "span" })).toBeVisible();
  expect(screen.getByText(/Public gamertag history · 20 games/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Remove OldTag" }));
  await waitFor(() =>
    expect(mocks.request).toHaveBeenCalledWith(
      "/connections/xbox/b",
      expect.objectContaining({ method: "DELETE" }),
      expect.anything(),
    ),
  );
  expect(screen.getByRole("button", { name: /Add another Xbox account/ })).toBeVisible();
});

it("offers a gamertag link, with its warning, only when Hyperion's reader is available", async () => {
  mocks.request.mockResolvedValue({
    ...disconnected,
    reader: { available: false, online_id: null, operator: false },
  });
  render(<XboxPanel />);
  await screen.findByRole("button", { name: "Connect Xbox" });
  expect(screen.queryByText(/sync a gamertag/i)).toBeNull();
  cleanup();
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) =>
    init.method === "POST" ? { accepted: true } : withReader,
  );
  render(<XboxPanel />);
  const summary = await screen.findByText(/sync a gamertag/i);
  expect(screen.getByText(/Others can see your game and app history/)).not.toBeVisible();
  fireEvent.click(summary);
  expect(screen.getByText(/Others can see your game and app history/)).toBeVisible();
  expect(screen.getByText(/does not prove the account is yours/i)).toBeVisible();
  const input = screen.getByLabelText("Gamertag");
  fireEvent.change(input, { target: { value: "Major Nelson" } });
  fireEvent.click(screen.getByRole("button", { name: "Sync gamertag" }));
  await waitFor(() =>
    expect(mocks.request).toHaveBeenCalledWith(
      "/connections/xbox/gamertag",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ gamertag: "Major Nelson" }),
      }),
      expect.objectContaining({ accountIncarnation: "account-a" }),
    ),
  );
  expect(mocks.navigate).not.toHaveBeenCalled();
});

it("explains a gamertag link honestly and offers signing in instead", async () => {
  mocks.request.mockResolvedValue({
    ...withReader,
    connected: true,
    online_id: "Gamer",
    link_mode: "gamertag",
    counts: { title: 2, unlocked: 3 },
    streams: [
      {
        kind: "titles",
        status: "blocked",
        error_code: "private_or_unavailable",
        last_success_at: null,
      },
    ],
  });
  render(<XboxPanel />);
  expect(await screen.findByText("Gamer")).toBeVisible();
  expect(screen.getByText(/read with Hyperion’s own Xbox account/)).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent(
    /set .*Others can see your game and app history.* to Everybody/,
  );
  expect(screen.getByRole("button", { name: "Sign in instead" })).toBeVisible();
  fireEvent.click(screen.getByText("Manage connection"));
  expect(screen.queryByRole("button", { name: "Renew connection" })).toBeNull();
  expect(screen.getByRole("button", { name: /Disconnect & remove/ })).toBeVisible();
});

it("shows the reader account controls to the operator only", async () => {
  mocks.request.mockResolvedValue(withReader);
  render(<XboxPanel />);
  await screen.findByRole("button", { name: "Connect Xbox" });
  expect(screen.queryByText(/Hyperion reader account/)).toBeNull();
  cleanup();
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) =>
    init.method === "POST"
      ? { authorize_url: "https://login.live.com/oauth20_authorize.srf?state=reader" }
      : { ...withReader, reader: { available: false, online_id: null, operator: true } },
  );
  render(<XboxPanel />);
  fireEvent.click(await screen.findByText(/Hyperion reader account/));
  expect(screen.getByText(/Not signed in/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Sign in reader account" }));
  await waitFor(() =>
    expect(mocks.request).toHaveBeenCalledWith(
      "/connections/xbox/reader",
      expect.objectContaining({ method: "POST" }),
      expect.anything(),
    ),
  );
  await waitFor(() =>
    expect(mocks.navigate).toHaveBeenCalledWith(
      "https://login.live.com/oauth20_authorize.srf?state=reader",
    ),
  );
});

it("lets the operator remove the reader and reports a reader sign-in outcome from the URL", async () => {
  window.history.replaceState({}, "", "/dna?xbox_reader_error=operator_required");
  mocks.request.mockImplementation(async (_url: string, init: RequestInit) =>
    init.method === "DELETE"
      ? undefined
      : { ...withReader, reader: { available: true, online_id: "HyperionReader", operator: true } },
  );
  render(<XboxPanel />);
  expect(await screen.findByRole("alert")).toHaveTextContent(/reader account/i);
  expect(window.location.search).toBe("");
  fireEvent.click(screen.getByText(/Hyperion reader account/));
  expect(screen.getByText(/Signed in as HyperionReader/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Remove reader account" }));
  await waitFor(() =>
    expect(mocks.request).toHaveBeenCalledWith(
      "/connections/xbox/reader",
      expect.objectContaining({ method: "DELETE" }),
      expect.anything(),
    ),
  );
});
