import { readFileSync } from "node:fs";
import { beforeEach, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QuickCheckCard } from "./quick-check-card";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import { NOT_FOR_ME_CONFIRMATION, QUICK_CHECK_ANSWERS, playedFor } from "@/lib/quick-check";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 91 };
const chrono = { app_id: 10, name: "Chrono Trigger", hours: 2 / 3 };
const doom = { app_id: 20, name: "Doom", hours: 1.5 };
const none = new Set<number>();
let sent: { appId: number; body: Record<string, unknown> }[];
let reply: (appId: number) => Response;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const saved = (appId: number) => json({ ...wire.game_state, app_id: appId, revision: 1 });
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  sent = [];
  reply = saved;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    if (String(url).endsWith("/api/csrf")) return json({ token: "a" });
    const appId = Number(/games\/(-?\d+)\/state/.exec(String(url))![1]);
    sent.push({ appId, body: JSON.parse(String(init!.body)) });
    return reply(appId);
  });
});
const card = (items = [chrono], picked: ReadonlySet<number> = none, onClosed = vi.fn()) => (
  <QuickCheckCard items={items} picked={picked} scope={scope} onClosed={onClosed} />
);
const click = (label: string, game = "Chrono Trigger") =>
  userEvent.click(screen.getByRole("button", { name: `${label}: ${game}` }));

const EXPECTED = {
  want_to_play: {
    status: "unknown",
    excluded: false,
    enjoyment: null,
    note: "Quick check: want to play",
  },
  skip: { status: "unknown", excluded: false, enjoyment: null, note: "Quick check: skipped" },
  played_elsewhere: { status: "played_elsewhere", excluded: false, enjoyment: null, note: null },
  finished: { status: "completed", excluded: false, enjoyment: null, note: null },
  not_a_game: { status: "unknown", excluded: true, enjoyment: null, note: null },
  not_for_me: { status: "unknown", excluded: false, enjoyment: "not_for_me", note: null },
} as const;

it("asks the settled question under the Quick check heading with the six answers, Not for me last", () => {
  render(card());
  expect(screen.getByRole("heading", { name: "Quick check" })).toBeVisible();
  expect(
    screen.getByText(
      "You've played Chrono Trigger for about 40 minutes. How would you describe it?",
    ),
  ).toBeVisible();
  const labels = screen.getAllByRole("button").map((b) => b.textContent);
  expect(labels).toEqual([
    "Still want to play it",
    "Skip",
    "Played it somewhere else",
    "Finished it",
    "Not really a game",
    "Not for me",
  ]);
});

it.each(QUICK_CHECK_ANSWERS)("$label stores exactly its game state at revision 0", async (a) => {
  render(card());
  await click(a.label);
  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0].appId).toBe(10);
  expect(sent[0].body).toEqual({
    expected_revision: 0,
    platform: null,
    ...EXPECTED[a.id],
  });
  await waitFor(() => expect(screen.queryByText(/You've played Chrono/)).toBeNull());
});

it("only Not for me confirms; every other answer just removes the question", async () => {
  render(card([chrono, doom]));
  await click("Skip");
  await waitFor(() => expect(screen.queryByText(/You've played Chrono/)).toBeNull());
  expect(screen.queryByText(NOT_FOR_ME_CONFIRMATION)).toBeNull();
  expect(screen.getByText(/You've played Doom/)).toBeVisible();
  await click("Not for me", "Doom");
  expect(await screen.findByText(NOT_FOR_ME_CONFIRMATION)).toBeVisible();
  expect(NOT_FOR_ME_CONFIRMATION).toBe(
    "Got it. We won't suggest this game or count it towards your taste.",
  );
});

it("says the Not for me confirmation once, however many games were answered that way", async () => {
  render(card([chrono, doom]));
  await click("Not for me");
  await click("Not for me", "Doom");
  await waitFor(() => expect(screen.queryByText(/You've played/)).toBeNull());
  expect(screen.getAllByText(NOT_FOR_ME_CONFIRMATION)).toHaveLength(1);
});

it("refreshes the report once, after the last question closes", async () => {
  const onClosed = vi.fn();
  const { rerender } = render(card([chrono, doom], none, onClosed));
  await click("Skip");
  await waitFor(() => expect(screen.queryByText(/You've played Chrono/)).toBeNull());
  expect(onClosed).not.toHaveBeenCalled();
  await click("Finished it", "Doom");
  await waitFor(() => expect(onClosed).toHaveBeenCalledTimes(1));
  rerender(card([chrono, doom], none, onClosed));
  rerender(card([], none, onClosed));
  expect(onClosed).toHaveBeenCalledTimes(1);
});

it("keeps this visit's questions when the refreshed report brings another set", async () => {
  const onClosed = vi.fn();
  const { rerender } = render(card([chrono], none, onClosed));
  await click("Skip");
  await waitFor(() => expect(onClosed).toHaveBeenCalledTimes(1));
  rerender(card([doom], none, onClosed));
  expect(screen.queryByText(/Doom/)).toBeNull();
  expect(screen.queryByRole("heading", { name: "Quick check" })).toBeNull();
});

it("hides a question once its game is one of the report's picks", () => {
  const { rerender } = render(card([chrono, doom]));
  rerender(card([chrono, doom], new Set([10])));
  expect(screen.queryByText(/You've played Chrono/)).toBeNull();
  expect(screen.getByText(/You've played Doom/)).toBeVisible();
});

it("renders nothing when there is nothing to ask", () => {
  render(card([]));
  expect(screen.queryByRole("heading", { name: "Quick check" })).toBeNull();
});

it("keeps the question and offers a retry when saving fails", async () => {
  reply = () => json({ detail: { code: "boom" } }, 500);
  render(card());
  await click("Skip");
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not save that answer");
  expect(screen.getByText(/You've played Chrono/)).toBeVisible();
  reply = saved;
  await click("Skip");
  await waitFor(() => expect(screen.queryByText(/You've played Chrono/)).toBeNull());
});

it("treats a saved row from another tab as already answered and overwrites nothing", async () => {
  reply = () => json({ detail: wire.errors.revision_conflict }, 409);
  const onClosed = vi.fn();
  render(card([chrono], none, onClosed));
  await click("Not for me");
  await waitFor(() => expect(screen.queryByText(/You've played Chrono/)).toBeNull());
  expect(sent).toHaveLength(1);
  expect(screen.queryByText(NOT_FOR_ME_CONFIRMATION)).toBeNull();
  expect(onClosed).toHaveBeenCalledTimes(1);
});

it("writes only to the card's own account, never a replacement", async () => {
  render(card());
  setAccountSession({
    accountIncarnation: "00000000-0000-0000-0000-0000000000ff",
    epoch: 92,
    checking: false,
  });
  await click("Skip");
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Skip: Chrono Trigger" })).toBeEnabled(),
  );
  expect(sent).toHaveLength(0);
  expect(screen.getByText(/You've played Chrono/)).toBeVisible();
});

it.each([
  [0.02, "about 1 minute"],
  [0.08, "about 5 minutes"],
  [0.15, "about 9 minutes"],
  [0.17, "about 10 minutes"],
  [0.5, "about 30 minutes"],
  [0.66, "about 40 minutes"],
  [0.95, "about 55 minutes"],
  [0.99, "about 1 hour"],
  [1.3, "about 1.5 hours"],
  [2, "about 2 hours"],
])("writes %s hours as %s", (hours, text) => {
  expect(playedFor(hours)).toBe(text);
});

const FORBIDDEN = /dropped|bounced|abandon|gave up|give up|barely.?started/i;
it("never says dropped, bounced, abandoned, gave up or barely started", () => {
  render(card([chrono, doom]));
  expect(document.body.textContent).not.toMatch(FORBIDDEN);
  for (const a of QUICK_CHECK_ANSWERS)
    expect(`${a.label} ${a.state.note ?? ""}`).not.toMatch(FORBIDDEN);
  for (const file of ["quick-check-card.tsx", "../lib/quick-check.ts"])
    expect(readFileSync(new URL(file, import.meta.url), "utf8")).not.toMatch(FORBIDDEN);
});
