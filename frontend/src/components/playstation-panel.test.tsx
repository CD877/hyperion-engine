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

it("clears private input and history when the account changes", async () => {
  const view = render(<PlaystationPanel />);
  const token = await screen.findByLabelText("PlayStation session token");
  fireEvent.change(token, { target: { value: "a".repeat(64) } });
  mocks.account = { accountIncarnation: "account-b", epoch: 2, checking: false };
  view.rerender(<PlaystationPanel />);
  await waitFor(() => expect(screen.getByLabelText("PlayStation session token")).toHaveValue(""));
});
