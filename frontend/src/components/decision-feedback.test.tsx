import type { RunItem } from "@/lib/decision-api";
import { runFixture } from "@/test-fixtures/private-api";
import { DecisionCard } from "./decision-card";
import { beforeEach, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DecisionFeedback } from "./decision-feedback";
import { setAccountSession, invalidateClientSession } from "@/lib/api";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 73 };
const props = {
  runId: wire.run.run.run_id,
  impressionId: wire.run.run.lead.impression_id,
  appId: 10,
  ownership: "owned" as const,
  scope,
};
let sent: Record<string, unknown>[];
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  sent = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    if (String(url).endsWith("/api/csrf")) return new Response(JSON.stringify({ token: "a" }));
    const body = JSON.parse(String(init?.body));
    sent.push(body);
    return new Response(
      JSON.stringify({
        ...wire.event_receipt,
        event_id: body.event_id,
        expires_at: body.scope === "until_tomorrow" ? "2026-10-16T00:00:00Z" : null,
      }),
    );
  });
});
it("records play intent only, permits independent started/enjoyed reports and labels internal wishlist honestly", async () => {
  render(<DecisionFeedback {...props} />);
  await userEvent.click(screen.getByRole("button", { name: "Playing tonight" }));
  expect(sent.map((x) => x.kind)).toEqual(["intended_play"]);
  expect(await screen.findByText(/Plan saved.*tell us after/i)).toBeVisible();
  await userEvent.click(screen.getByText("More options"));
  await userEvent.click(screen.getByRole("button", { name: "I started it" }));
  await userEvent.click(screen.getByRole("button", { name: "I enjoyed it" }));
  expect(sent.map((x) => x.kind)).toEqual([
    "intended_play",
    "started_reported",
    "enjoyed_reported",
  ]);
  await userEvent.click(screen.getByRole("button", { name: "Save for later" }));
  expect(await screen.findByText(/Your store wishlists have not changed/)).toBeVisible();
  expect(
    sent.every((x) => !("reason" in x) && !("scope" in x) && !("rank" in x) && !("score" in x)),
  ).toBe(true);
});
it("does not claim known absence or purchase intent for unknown ownership", () => {
  render(<DecisionFeedback {...props} ownership="unknown" />);
  expect(screen.queryByRole("button", { name: "Plan to buy" })).not.toBeInTheDocument();
  expect(screen.getByText(/can't tell whether you own this/i)).toBeVisible();
});
it("dismisses only after receipt with explicit scope, without a negative enjoyment report", async () => {
  const dismissed = vi.fn();
  render(<DecisionFeedback {...props} onDismiss={dismissed} />);
  await userEvent.selectOptions(screen.getByLabelText("Hide for"), "until_tomorrow");
  await userEvent.click(screen.getByRole("button", { name: "Skip this pick" }));
  expect(sent[0]).toMatchObject({ kind: "dismissed", scope: "until_tomorrow" });
  expect(dismissed).toHaveBeenCalledWith(props.impressionId, "until_tomorrow", expect.any(Object));
  expect(sent).toHaveLength(1);
});

it("allows a new temporary dismissal after the server expiry without reusing the expired event", async () => {
  const original = {
    ...wire.event_receipt,
    event_id: "00000000-0000-0000-0000-000000000077",
    expires_at: "2000-01-01T00:00:00Z",
    run_id: props.runId,
    impression_id: props.impressionId,
    app_id: 10,
    kind: "dismissed" as const,
    source: "client_interaction" as const,
    note: null,
    reason: null,
    scope: "until_tomorrow" as const,
  };
  render(<DecisionFeedback {...props} events={[original]} />);
  await userEvent.click(screen.getByText("More options"));
  const button = screen.getByRole("button", { name: "Skip this pick" });
  expect(button).toBeEnabled();
  await userEvent.click(button);
  expect(sent[0].event_id).not.toBe(original.event_id);
});

it("saves a native card through its issued impression and retains correction controls", async () => {
  const item = {
    ...(runFixture().run.items[0] as RunItem),
    app_id: -101,
    catalog_id: "playstation:bloodborne",
    name: "Bloodborne",
    steam_app_id: null,
    platforms: ["PS4"],
    store_links: [],
    cover_url: null,
  };
  render(<DecisionCard item={item} runId={props.runId} scope={scope} />);
  await userEvent.click(screen.getByRole("button", { name: "Save for later" }));
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({ impression_id: item.impression_id, kind: "intended_wishlist" });
  expect(await screen.findByText(/Saved in Hyperion/)).toBeVisible();
  await userEvent.click(screen.getByText("More options"));
  expect(screen.getByText("Correct this game or exclude it")).toBeVisible();
});
