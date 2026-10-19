import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
afterEach(cleanup);

it("shows matching coverage and separates apps from games", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example",
    streams: [],
    games: [],
    counts: {
      game: 5,
      game_history: 4,
      matched_games: 2,
      matched_game_records: 3,
      excluded_game_records: 1,
      earned: 8,
    },
  });
  render(<PlaystationPanel />);
  expect(
    await screen.findByText(/2 catalog games matched from 3 of 4 PlayStation game records/),
  ).toBeVisible();
  expect(screen.getByText(/1 media or unclassified records excluded/)).toBeVisible();
  expect(screen.queryByText(/scoring still uses the existing profile/)).not.toBeInTheDocument();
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

it("shows unmatched history even outside the recent games preview", async () => {
  mocks.request.mockResolvedValue({
    connected: true,
    configured: true,
    online_id: "Example",
    streams: [],
    counts: {},
    games: [{ source_key: "new", name: "Recent game", catalog_app_id: 10 }],
    unmatched_games: [{ source_key: "old", name: "Older console exclusive" }],
  });
  render(<PlaystationPanel />);
  expect(await screen.findByText("Matched to recommendations")).toBeVisible();
  fireEvent.click(screen.getByText("Games without a catalog match"));
  expect(screen.getByText("Older console exclusive")).toBeVisible();
});

it("clears private input and history when the account changes", async () => {
  const view = render(<PlaystationPanel />);
  const token = await screen.findByLabelText("PlayStation session token");
  fireEvent.change(token, { target: { value: "a".repeat(64) } });
  mocks.account = { accountIncarnation: "account-b", epoch: 2, checking: false };
  view.rerender(<PlaystationPanel />);
  await waitFor(() => expect(screen.getByLabelText("PlayStation session token")).toHaveValue(""));
});
