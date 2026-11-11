import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { FavouritesDuels, type DuelAnswerInfo, type DuelEffect } from "./favourites-duels";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import type { DuelNomination, DuelPair, Duels, ShelfKey } from "@/lib/favourites-api";
import { PROMPTS, WRITE_ERROR } from "@/lib/favourites";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 97 };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const jrpg = { kind: "facet", key: "jrpg", label: "jrpg", facet_id: "jrpg" };
const shaping = {
  shapes: true,
  property: jrpg,
  catalog_count: 38,
  library_count: 12,
  already: false,
  still_elsewhere: false,
  reason: null,
};

const pair = (low: number, high: number): DuelPair => ({
  low,
  high,
  low_name: `Game ${low}`,
  high_name: `Game ${high}`,
});
const nomination = (id: number, over: number[]): DuelNomination => ({
  app_id: id,
  name: `Game ${id}`,
  over: over.map((n) => ({ app_id: n, name: `Game ${n}` })),
});
const duels = (extra: Partial<Duels> = {}): Duels => ({
  pairs: [pair(1, 2), pair(3, 4), pair(5, 6), pair(7, 8), pair(9, 10)],
  nominations: [],
  ...extra,
});
const effect = (extra: Partial<DuelEffect> = {}): DuelEffect => ({
  reordered: false,
  nominations: [],
  ...extra,
});
const pairGroup = (a: number, b: number) =>
  screen.getByRole("group", { name: `Game ${a} or Game ${b}` });
const skip = (a: number, b: number) =>
  userEvent.click(within(pairGroup(a, b)).getByRole("button", { name: "Skip for now" }));
const KEPT = "Kept. Hyperion won't ask about this pair again.";

let sent: string[];
let bodies: string[];
let routes: Record<string, () => Response | Promise<Response>>;
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  sent = [];
  bodies = [];
  routes = {};
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    if (url.pathname === "/api/csrf") return json({ token: "a" });
    const key = `${init?.method ?? "GET"} ${url.pathname}${url.search}`;
    sent.push(key);
    bodies.push(String(init?.body ?? ""));
    if (!(key in routes)) throw new Error(`Unexpected request ${key}`);
    return routes[key]();
  });
});

function ask(
  read: Duels = duels(),
  options: { open?: ShelfKey[]; effect?: DuelEffect | null } = {},
) {
  const onAnswered = vi.fn(async (_answer: DuelAnswerInfo) =>
    options.effect === undefined ? effect() : options.effect,
  );
  const onWritten = vi.fn();
  const view = render(
    <FavouritesDuels
      scope={scope}
      duels={read}
      openShelves={options.open ?? ["story", "world", "comfort"]}
      onAnswered={onAnswered}
      onWritten={onWritten}
    />,
  );
  return { onAnswered, onWritten, view };
}

it("asks which meant more, three pairs at a time, each with its own choices", () => {
  ask();
  expect(screen.getByRole("heading", { name: "Which meant more to you?" })).toBeVisible();
  expect(screen.getAllByRole("group")).toHaveLength(3);
  for (const [a, b] of [
    [1, 2],
    [3, 4],
    [5, 6],
  ]) {
    const buttons = within(pairGroup(a, b))
      .getAllByRole("button")
      .map((button) => button.textContent);
    expect(buttons).toEqual([`Game ${a}`, `Game ${b}`, "Can't choose", "Skip for now"]);
  }
  expect(screen.queryByRole("group", { name: "Game 7 or Game 8" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Three more" })).toBeNull();
});

it("stores the game chosen, either game or neither, for the pair in ascending order", async () => {
  routes["PUT /favourites/duels/1/2"] = () => json({ changed: true, consequence: null });
  routes["PUT /favourites/duels/3/4"] = () => json({ changed: true, consequence: null });
  routes["PUT /favourites/duels/5/6"] = () => json({ changed: true, consequence: null });
  const { onAnswered } = ask();
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 1" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1));
  await userEvent.click(within(pairGroup(3, 4)).getByRole("button", { name: "Game 4" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(2));
  await userEvent.click(within(pairGroup(5, 6)).getByRole("button", { name: "Can't choose" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(3));
  expect(sent).toEqual([
    "PUT /favourites/duels/1/2",
    "PUT /favourites/duels/3/4",
    "PUT /favourites/duels/5/6",
  ]);
  expect(bodies.map((body) => JSON.parse(body))).toEqual([
    { choice: "low" },
    { choice: "high" },
    { choice: "neither" },
  ]);
  expect(onAnswered.mock.calls.map(([answer]) => answer)).toEqual([
    { low: 1, high: 2, choice: "low" },
    { low: 3, high: 4, choice: "high" },
    { low: 5, high: 6, choice: "neither" },
  ]);
});

it("Skip for now sends nothing, takes the pair off this visit and announces nothing", async () => {
  const { onAnswered } = ask();
  await skip(1, 2);
  expect(sent).toEqual([]);
  expect(onAnswered).not.toHaveBeenCalled();
  expect(screen.queryByRole("group", { name: "Game 1 or Game 2" })).toBeNull();
  expect(screen.getAllByRole("group")).toHaveLength(2);
  expect(screen.queryByRole("status")).toBeNull();
});

it("offers three more only once the three are answered or skipped, and only when more exist", async () => {
  const { view } = ask();
  await skip(1, 2);
  await skip(3, 4);
  expect(screen.queryByRole("button", { name: "Three more" })).toBeNull();
  await skip(5, 6);
  await userEvent.click(screen.getByRole("button", { name: "Three more" }));
  // The next dose is the pairs not shown yet; a skipped pair waits for another visit.
  expect(screen.getAllByRole("group")).toHaveLength(2);
  expect(pairGroup(7, 8)).toBeVisible();
  expect(pairGroup(9, 10)).toBeVisible();
  expect(screen.queryByRole("group", { name: "Game 1 or Game 2" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Three more" })).toBeNull();
  await skip(7, 8);
  await skip(9, 10);
  // Nothing is left to ask: no button for more and no empty heading.
  expect(screen.queryByRole("button", { name: "Three more" })).toBeNull();
  expect(view.container).toBeEmptyDOMElement();
});

it("shows nothing at all when there is no pair and nothing nominated", () => {
  const { view } = ask(duels({ pairs: [] }));
  expect(view.container).toBeEmptyDOMElement();
});

it("offers the first three pairs that arrive after it was shown empty", () => {
  const { view, onAnswered, onWritten } = ask(duels({ pairs: [] }));
  expect(view.container).toBeEmptyDOMElement();
  view.rerender(
    <FavouritesDuels
      scope={scope}
      duels={duels()}
      openShelves={["story"]}
      onAnswered={onAnswered}
      onWritten={onWritten}
    />,
  );
  expect(screen.getAllByRole("group")).toHaveLength(3);
  expect(pairGroup(1, 2)).toBeVisible();
  expect(screen.queryByRole("group", { name: "Game 7 or Game 8" })).toBeNull();
});

it("keeps the pairs on show steady when the read changes under them", async () => {
  const { view, onAnswered, onWritten } = ask();
  await skip(1, 2);
  // A fresh read drops a pair that is no longer eligible and reorders nothing else.
  view.rerender(
    <FavouritesDuels
      scope={scope}
      duels={duels({ pairs: [pair(1, 2), pair(5, 6), pair(7, 8), pair(9, 10)] })}
      openShelves={["story"]}
      onAnswered={onAnswered}
      onWritten={onWritten}
    />,
  );
  expect(screen.queryByRole("group", { name: "Game 1 or Game 2" })).toBeNull();
  expect(screen.queryByRole("group", { name: "Game 3 or Game 4" })).toBeNull();
  expect(pairGroup(5, 6)).toBeVisible();
  // Pair 7-8 was never shown, so it stays out until the three are done.
  expect(screen.queryByRole("group", { name: "Game 7 or Game 8" })).toBeNull();
});

function again(
  view: ReturnType<typeof ask>["view"],
  read: Duels,
  handlers: {
    onAnswered: (answer: DuelAnswerInfo) => Promise<DuelEffect | null>;
    onWritten: () => void;
  },
) {
  view.rerender(
    <FavouritesDuels
      scope={scope}
      duels={read}
      openShelves={["story"]}
      onAnswered={handlers.onAnswered}
      onWritten={handlers.onWritten}
    />,
  );
}

it("moves on to the next pairs when every pair on show has left the read", () => {
  const handlers = ask();
  // Removing a favourite takes every pair that involved it out of the read.
  again(handlers.view, duels({ pairs: [pair(7, 8), pair(9, 10)] }), handlers);
  expect(screen.getByRole("heading", { name: "Which meant more to you?" })).toBeVisible();
  expect(screen.getAllByRole("group")).toHaveLength(2);
  expect(pairGroup(7, 8)).toBeVisible();
  expect(pairGroup(9, 10)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Three more" })).toBeNull();
});

it("moves on after some pairs were skipped and the rest left the read", async () => {
  const handlers = ask();
  await skip(1, 2);
  again(handlers.view, duels({ pairs: [pair(1, 2), pair(7, 8)] }), handlers);
  // 1-2 was skipped this visit and stays out; 3-4 and 5-6 left the read; 7-8 is the next dose.
  expect(screen.getAllByRole("group")).toHaveLength(1);
  expect(pairGroup(7, 8)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Three more" })).toBeNull();
});

it("shows neither the heading nor a lone Three more when the pairs on show left and nothing is next", () => {
  const handlers = ask(duels({ pairs: [pair(1, 2), pair(3, 4), pair(5, 6)] }));
  again(handlers.view, duels({ pairs: [] }), handlers);
  expect(screen.queryByRole("heading", { name: "Which meant more to you?" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Three more" })).toBeNull();
  expect(handlers.view.container).toBeEmptyDOMElement();
});

it("still offers Three more when the person settled the whole dose, even if the read dropped them", async () => {
  const handlers = ask();
  await skip(1, 2);
  await skip(3, 4);
  await skip(5, 6);
  // The read no longer lists the settled pairs (an answer would remove them); that is not a vanished dose.
  again(handlers.view, duels({ pairs: [pair(7, 8), pair(9, 10)] }), handlers);
  expect(screen.getByRole("heading", { name: "Which meant more to you?" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Three more" })).toBeVisible();
  expect(screen.queryByRole("group", { name: "Game 7 or Game 8" })).toBeNull();
});

it("lays the two games on a row of their own with 'or' between, the escapes on a row below", () => {
  ask();
  const group = pairGroup(1, 2);
  const first = within(group).getByRole("button", { name: "Game 1" });
  const second = within(group).getByRole("button", { name: "Game 2" });
  const cant = within(group).getByRole("button", { name: "Can't choose" });
  const later = within(group).getByRole("button", { name: "Skip for now" });
  const games = first.parentElement as HTMLElement;
  const escapes = cant.parentElement as HTMLElement;
  expect(second.parentElement).toBe(games);
  expect(later.parentElement).toBe(escapes);
  expect(games).not.toBe(escapes);
  expect(games.parentElement).toBe(group);
  expect(escapes.parentElement).toBe(group);
  expect(games.compareDocumentPosition(escapes) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  // The word between the games is for the eye: the group's name already reads "Game 1 or Game 2".
  expect(Array.from(games.children).map((child) => child.textContent)).toEqual([
    "Game 1",
    "or",
    "Game 2",
  ]);
  expect(games.children[1].getAttribute("aria-hidden")).toBe("true");
  expect(
    within(group)
      .getAllByRole("button")
      .map((b) => b.textContent),
  ).toEqual(["Game 1", "Game 2", "Can't choose", "Skip for now"]);
});

it("gives both game buttons the same width and the escapes a quieter look", () => {
  ask();
  const group = pairGroup(1, 2);
  const first = within(group).getByRole("button", { name: "Game 1" });
  const second = within(group).getByRole("button", { name: "Game 2" });
  const cant = within(group).getByRole("button", { name: "Can't choose" });
  expect(first.className).toBe(second.className);
  expect(first.className).toMatch(/\bw-full\b/);
  expect(first.className).not.toBe(cant.className);
  // Two columns of equal share with the word between at desktop, one column at phone width.
  const games = first.parentElement as HTMLElement;
  expect(games.className).toMatch(/\bgrid\b/);
  expect(games.className).toMatch(/grid-cols-1/);
  expect(games.className).toMatch(/sm:grid-cols-\[minmax\(0,1fr\)_auto_minmax\(0,1fr\)\]/);
});

it("lets a very long or hostile title wrap inside its button instead of pushing the page wide", () => {
  const long = "A".repeat(180);
  const hostile = ('<img src=x onerror="alert(1)"> ' + "Ωmega ".repeat(20)).trim();
  ask(duels({ pairs: [{ low: 1, high: 2, low_name: long, high_name: hostile }] }));
  const group = screen.getByRole("group", { name: `${long} or ${hostile}` });
  const first = within(group).getByRole("button", { name: long });
  const second = within(group).getByRole("button", { name: hostile });
  expect(first.className).toMatch(/break-words|\[overflow-wrap:anywhere\]/);
  expect(second.className).toMatch(/break-words|\[overflow-wrap:anywhere\]/);
  expect(first.className).toMatch(/\bmin-w-0\b/);
  expect(group.querySelector("img")).toBeNull();
  expect(second.textContent).toBe(hostile);
});

it("says nothing when the answer reordered the list: the list shows it", async () => {
  routes["PUT /favourites/duels/1/2"] = () => json({ changed: true, consequence: null });
  const { onAnswered } = ask(duels(), { effect: effect({ reordered: true }) });
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 2" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1));
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.queryByText(KEPT)).toBeNull();
});

it("says the pair was kept when an answer changes neither the list nor the nominations", async () => {
  routes["PUT /favourites/duels/1/2"] = () => json({ changed: true, consequence: null });
  routes["PUT /favourites/duels/3/4"] = () => json({ changed: true, consequence: null });
  const old = nomination(9, [1, 2]);
  ask(duels({ nominations: [old] }), { effect: effect({ nominations: [old] }) });
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Can't choose" }));
  expect(await screen.findByRole("status")).toHaveTextContent(KEPT);
  // The next answer replaces the line rather than adding a second one.
  await userEvent.click(within(pairGroup(3, 4)).getByRole("button", { name: "Game 3" }));
  await waitFor(() => expect(sent).toHaveLength(2));
  expect(screen.getAllByRole("status")).toHaveLength(1);
});

it("says nothing about the pair when the answer nominated a game: the card shows it", async () => {
  routes["PUT /favourites/duels/1/2"] = () => json({ changed: true, consequence: null });
  const { onAnswered } = ask(duels(), { effect: effect({ nominations: [nomination(1, [2, 3])] }) });
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 1" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1));
  expect(screen.queryByText(KEPT)).toBeNull();
});

it("a growing nomination counts as a change, a repeated one does not", async () => {
  routes["PUT /favourites/duels/1/2"] = () => json({ changed: true, consequence: null });
  routes["PUT /favourites/duels/3/4"] = () => json({ changed: true, consequence: null });
  const was = nomination(9, [1, 2]);
  const grown = nomination(9, [1, 2, 3]);
  const read = duels({ nominations: [was] });
  const onAnswered = vi.fn(async (answer: DuelAnswerInfo) =>
    effect({ nominations: answer.low === 1 ? [grown] : [was] }),
  );
  render(
    <FavouritesDuels
      scope={scope}
      duels={read}
      openShelves={["story"]}
      onAnswered={onAnswered}
      onWritten={vi.fn()}
    />,
  );
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 1" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1));
  expect(screen.queryByText(KEPT)).toBeNull();
  await userEvent.click(within(pairGroup(3, 4)).getByRole("button", { name: "Game 3" }));
  expect(await screen.findByText(KEPT)).toBeVisible();
});

it("shows no pair outcome when the refresh failed, and does not call the answer unsaved", async () => {
  routes["PUT /favourites/duels/1/2"] = () => json({ changed: true, consequence: null });
  const { onAnswered } = ask(duels(), { effect: null });
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 1" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1));
  expect(screen.queryByRole("status")).toBeNull();
});

const card = (name: string) => screen.getByRole("group", { name });
const PUT_LINE = "You chose Game 5 over Game 1 and Game 2. Put it on a shelf?";

it("nominates a game chosen over two others and asks about a shelf", () => {
  ask(duels({ pairs: [], nominations: [nomination(5, [1, 2])] }));
  expect(screen.getByText(PUT_LINE)).toBeVisible();
  const own = within(card(PUT_LINE));
  expect(own.getByRole("button", { name: "Choose a shelf" })).toBeVisible();
  expect(own.getByRole("button", { name: "Not now" })).toBeVisible();
  // The shelves are not opened until asked.
  expect(own.queryByRole("button", { name: PROMPTS.story })).toBeNull();
});

it("names three or more games chosen over as a list", () => {
  ask(duels({ pairs: [], nominations: [nomination(5, [1, 2, 3])] }));
  expect(
    screen.getByText("You chose Game 5 over Game 1, Game 2 and Game 3. Put it on a shelf?"),
  ).toBeVisible();
});

it("opens the open shelves and puts the game on the one chosen, saying what it changed", async () => {
  routes["PUT /favourites/declared/world/5"] = () => json({ changed: true, consequence: shaping });
  const { onWritten } = ask(duels({ pairs: [], nominations: [nomination(5, [1, 2])] }), {
    open: ["story", "world"],
  });
  const own = within(card(PUT_LINE));
  await userEvent.click(own.getByRole("button", { name: "Choose a shelf" }));
  expect(own.getByRole("button", { name: PROMPTS.story })).toBeVisible();
  await userEvent.click(own.getByRole("button", { name: PROMPTS.world }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Game 5 now shapes your suggestions through JRPGs. The catalog has 38 others, 12 of them in your library.",
  );
  expect(onWritten).toHaveBeenCalledTimes(1);
  expect(sent).toEqual(["PUT /favourites/declared/world/5"]);
});

it("Not now hides the card for this visit, and a bigger nomination of the same game shows again", async () => {
  const read = duels({ pairs: [], nominations: [nomination(5, [1, 2])] });
  const { view } = ask(read);
  await userEvent.click(within(card(PUT_LINE)).getByRole("button", { name: "Not now" }));
  expect(screen.queryByText(PUT_LINE)).toBeNull();
  expect(sent).toEqual([]);
  // The same nomination read again stays hidden.
  view.rerender(
    <FavouritesDuels
      scope={scope}
      duels={{ ...read, nominations: [nomination(5, [1, 2])] }}
      openShelves={["story"]}
      onAnswered={vi.fn(async () => effect())}
      onWritten={vi.fn()}
    />,
  );
  expect(screen.queryByText(PUT_LINE)).toBeNull();
  // A third game chosen over is a new reason to ask.
  view.rerender(
    <FavouritesDuels
      scope={scope}
      duels={{ ...read, nominations: [nomination(5, [1, 2, 3])] }}
      openShelves={["story"]}
      onAnswered={vi.fn(async () => effect())}
      onWritten={vi.fn()}
    />,
  );
  expect(
    screen.getByText("You chose Game 5 over Game 1, Game 2 and Game 3. Put it on a shelf?"),
  ).toBeVisible();
});

it("shows no card when there is no open shelf to put the game on", () => {
  const { view } = ask(duels({ pairs: [], nominations: [nomination(5, [1, 2])] }), { open: [] });
  expect(view.container).toBeEmptyDOMElement();
});

it("drops the answer to a write made by a previous incarnation", async () => {
  let release: (value: Response) => void = () => {};
  routes["PUT /favourites/duels/1/2"] = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  const { onAnswered } = ask();
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 1" }));
  await waitFor(() => expect(sent).toContain("PUT /favourites/duels/1/2"));
  setAccountSession({ ...scope, epoch: scope.epoch + 1, checking: false });
  release(json({ changed: true, consequence: null }));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("status")).toBeNull();
  expect(onAnswered).not.toHaveBeenCalled();
});

it("says an answer could not be saved, and does not refresh", async () => {
  routes["PUT /favourites/duels/1/2"] = () =>
    json({ detail: { code: "boom", message: "no" } }, 500);
  const { onAnswered } = ask();
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 1" }));
  expect(await screen.findByRole("status")).toHaveTextContent(WRITE_ERROR);
  expect(onAnswered).not.toHaveBeenCalled();
});

it("holds every button while an answer is in flight, then frees them", async () => {
  let release: (value: Response) => void = () => {};
  routes["PUT /favourites/duels/1/2"] = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  ask();
  await userEvent.click(within(pairGroup(1, 2)).getByRole("button", { name: "Game 1" }));
  await waitFor(() => expect(sent).toHaveLength(1));
  for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
  release(json({ changed: true, consequence: null }));
  await screen.findByRole("status");
  await waitFor(() =>
    expect(within(pairGroup(3, 4)).getByRole("button", { name: "Game 3" })).toBeEnabled(),
  );
});

it("never shows a number or a count of what is left", () => {
  const { view } = ask(duels({ nominations: [nomination(5, [1, 2])] }));
  const text = view.container.textContent ?? "";
  expect(text).not.toMatch(/\bremain|\bleft\b|\d+ of \d+|%/i);
  expect(text.replace(/Game \d+/g, "")).not.toMatch(/\d/);
});
