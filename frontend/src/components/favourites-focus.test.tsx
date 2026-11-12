import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FavouritesOpener } from "./favourites-opener";
import { FavouritesShelves } from "./favourites-shelves";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import type { GuessEntry, ShelfKey, ShelfSuggestion, Shelves } from "@/lib/favourites-api";
import { PROMPTS } from "@/lib/favourites";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

// Keyboard focus after an answer. The control that was pressed usually leaves the page (its
// shelf is answered, its guess is settled), and a browser then drops focus to the page itself.
// These tests pin where focus goes instead, and when it must not move at all.

const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 96 };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const shaping = {
  shapes: true,
  property: { kind: "facet", key: "jrpg", label: "jrpg", facet_id: "jrpg" },
  catalog_count: 38,
  library_count: 12,
  already: false,
  still_elsewhere: false,
  reason: null,
};

let routes: Record<string, () => Response | Promise<Response>>;
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  routes = {};
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    if (url.pathname === "/api/csrf") return json({ token: "a" });
    const key = `${init?.method ?? "GET"} ${url.pathname}${url.search}`;
    if (!(key in routes)) throw new Error(`Unexpected request ${key}`);
    return routes[key]();
  });
});

function outsideButton() {
  const outside = document.createElement("button");
  outside.textContent = "Somewhere else";
  document.body.appendChild(outside);
  return outside;
}

describe("the hall of fame", () => {
  const suggestion = (n: number): ShelfSuggestion => ({
    app_id: n,
    name: `Game ${n}`,
    cover_url: "",
    hours_total: 120,
    basis: ["hours"],
    nominated: false,
  });
  const open = (key: ShelfKey, ids: number[] = []) => ({
    prompt_key: key,
    suggestions: ids.map(suggestion),
  });
  const before = (): Shelves => ({
    answered: [],
    skipped: [],
    dose: [open("made_me_a_gamer", [1]), open("first_time_again", [4]), open("comfort")],
  });
  const group = (key: ShelfKey) => screen.getByRole("group", { name: PROMPTS[key] });

  function hall(read: Shelves = before()) {
    const onWritten = vi.fn();
    const view = render(<FavouritesShelves scope={scope} shelves={read} onWritten={onWritten} />);
    // The section reads the lists again and hands the component the new ones.
    const reread = (next: Shelves) =>
      view.rerender(<FavouritesShelves scope={scope} shelves={next} onWritten={onWritten} />);
    return { onWritten, reread };
  }
  // The write has finished and the buttons are live again; only the new lists are missing.
  async function settled(onWritten: ReturnType<typeof vi.fn>) {
    await waitFor(() => expect(onWritten).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(
        screen.getAllByRole("button", {
          name: /^(Skip this one|Change your answer|Show skipped)/,
        })[0],
      ).toBeEnabled(),
    );
  }

  it("a chip answer puts focus on that shelf's Change button", async () => {
    routes["PUT /favourites/declared/first_time_again/4"] = () =>
      json({ changed: true, consequence: shaping });
    const { onWritten, reread } = hall();
    await userEvent.click(
      within(group("first_time_again")).getByRole("button", { name: "Game 4" }),
    );
    await settled(onWritten);
    reread({
      answered: [{ prompt_key: "first_time_again", app_id: 4, name: "Game 4" }],
      skipped: [],
      dose: [open("made_me_a_gamer", [1]), open("comfort"), open("story")],
    });
    expect(
      screen.getByRole("button", { name: `Change your answer: ${PROMPTS.first_time_again}` }),
    ).toHaveFocus();
  });

  it("Skip this one puts focus on the first control of the shelf that takes its place", async () => {
    routes["PUT /favourites/shelf-skips/made_me_a_gamer"] = () =>
      json({ changed: true, consequence: null });
    const { onWritten, reread } = hall();
    await userEvent.click(
      within(group("made_me_a_gamer")).getByRole("button", { name: "Skip this one" }),
    );
    await settled(onWritten);
    reread({
      answered: [],
      skipped: ["made_me_a_gamer"],
      dose: [open("first_time_again", [4]), open("comfort"), open("story")],
    });
    expect(within(group("first_time_again")).getByRole("button", { name: "Game 4" })).toHaveFocus();
  });

  it("when that shelf has no suggestions its search box takes the focus", async () => {
    routes["PUT /favourites/shelf-skips/first_time_again"] = () =>
      json({ changed: true, consequence: null });
    const { onWritten, reread } = hall();
    await userEvent.click(
      within(group("first_time_again")).getByRole("button", { name: "Skip this one" }),
    );
    await settled(onWritten);
    reread({
      answered: [],
      skipped: ["first_time_again"],
      dose: [open("made_me_a_gamer", [1]), open("comfort"), open("story")],
    });
    expect(
      within(group("comfort")).getByRole("searchbox", {
        name: `Search the catalog for: ${PROMPTS.comfort}`,
      }),
    ).toHaveFocus();
  });

  it("skipping the last open shelf puts focus on the Show skipped shelves button", async () => {
    routes["PUT /favourites/shelf-skips/comfort"] = () =>
      json({ changed: true, consequence: null });
    const { onWritten, reread } = hall({ answered: [], skipped: [], dose: [open("comfort")] });
    await userEvent.click(within(group("comfort")).getByRole("button", { name: "Skip this one" }));
    await settled(onWritten);
    reread({ answered: [], skipped: ["comfort"], dose: [] });
    expect(screen.getByRole("button", { name: "Show skipped shelves" })).toHaveFocus();
  });

  it("Remove on an answered shelf puts focus on that shelf's search box", async () => {
    routes["DELETE /favourites/declared/story/7"] = () =>
      json({ changed: true, consequence: null });
    const { onWritten, reread } = hall({
      answered: [{ prompt_key: "story", app_id: 7, name: "Game 7" }],
      skipped: [],
      dose: [open("made_me_a_gamer", [1])],
    });
    await userEvent.click(
      screen.getByRole("button", { name: `Remove your answer: ${PROMPTS.story}` }),
    );
    await settled(onWritten);
    reread({
      answered: [],
      skipped: [],
      dose: [open("made_me_a_gamer", [1]), open("story")],
    });
    expect(
      within(group("story")).getByRole("searchbox", {
        name: `Search the catalog for: ${PROMPTS.story}`,
      }),
    ).toHaveFocus();
  });

  it("Remove puts focus on the next answered shelf's Change button when the shelf is not on offer", async () => {
    routes["DELETE /favourites/declared/story/7"] = () =>
      json({ changed: true, consequence: null });
    const { onWritten, reread } = hall({
      answered: [
        { prompt_key: "story", app_id: 7, name: "Game 7" },
        { prompt_key: "world", app_id: 8, name: "Game 8" },
      ],
      skipped: [],
      dose: [],
    });
    await userEvent.click(
      screen.getByRole("button", { name: `Remove your answer: ${PROMPTS.story}` }),
    );
    await settled(onWritten);
    // Three other shelves are open, so the removed one waits its turn.
    reread({
      answered: [{ prompt_key: "world", app_id: 8, name: "Game 8" }],
      skipped: [],
      dose: [open("made_me_a_gamer"), open("first_time_again"), open("comfort")],
    });
    expect(
      screen.getByRole("button", { name: `Change your answer: ${PROMPTS.world}` }),
    ).toHaveFocus();
  });

  it("Ask again puts focus on that shelf's first control", async () => {
    routes["DELETE /favourites/shelf-skips/story"] = () =>
      json({ changed: true, consequence: null });
    const { onWritten, reread } = hall({
      answered: [],
      skipped: ["story"],
      dose: [open("made_me_a_gamer", [1])],
    });
    await userEvent.click(screen.getByRole("button", { name: "Show skipped shelves" }));
    await userEvent.click(screen.getByRole("button", { name: `Ask again: ${PROMPTS.story}` }));
    await waitFor(() => expect(onWritten).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Hide skipped shelves" })).toBeEnabled(),
    );
    reread({
      answered: [],
      skipped: [],
      dose: [open("made_me_a_gamer", [1]), open("story", [9])],
    });
    expect(within(group("story")).getByRole("button", { name: "Game 9" })).toHaveFocus();
  });

  it("does not move focus when it was somewhere else when the answer was pressed", async () => {
    routes["PUT /favourites/declared/first_time_again/4"] = () =>
      json({ changed: true, consequence: shaping });
    const { onWritten, reread } = hall();
    const outside = outsideButton();
    outside.focus();
    // A click that does not take focus: the person is still on the other control.
    fireEvent.click(within(group("first_time_again")).getByRole("button", { name: "Game 4" }));
    await settled(onWritten);
    reread({
      answered: [{ prompt_key: "first_time_again", app_id: 4, name: "Game 4" }],
      skipped: [],
      dose: [open("made_me_a_gamer", [1]), open("comfort"), open("story")],
    });
    expect(outside).toHaveFocus();
    outside.remove();
  });

  it("does not take focus back when the person has moved it while the answer was saving", async () => {
    routes["PUT /favourites/declared/first_time_again/4"] = () =>
      json({ changed: true, consequence: shaping });
    const { onWritten, reread } = hall();
    await userEvent.click(
      within(group("first_time_again")).getByRole("button", { name: "Game 4" }),
    );
    await settled(onWritten);
    const outside = outsideButton();
    outside.focus();
    reread({
      answered: [{ prompt_key: "first_time_again", app_id: 4, name: "Game 4" }],
      skipped: [],
      dose: [open("made_me_a_gamer", [1]), open("comfort"), open("story")],
    });
    expect(outside).toHaveFocus();
    outside.remove();
  });

  it("a plain read of new lists moves no focus", () => {
    const { reread } = hall();
    expect(document.body).toHaveFocus();
    reread({
      answered: [{ prompt_key: "story", app_id: 7, name: "Game 7" }],
      skipped: [],
      dose: [open("made_me_a_gamer", [1])],
    });
    expect(document.body).toHaveFocus();
  });
});

describe("the opener", () => {
  const guess = (n: number): GuessEntry => ({
    app_id: n,
    name: `Game ${n}`,
    cover_url: "",
    hours_total: 120,
    basis: ["hours"],
  });
  const yes = (n: number) => screen.getByRole("button", { name: `Yes, a favourite: Game ${n}` });

  function opener(ids: number[]) {
    const onWritten = vi.fn();
    const props = { scope, hasHistory: true, favouriteCount: 0, onWritten };
    const view = render(<FavouritesOpener {...props} guesses={ids.map(guess)} />);
    const reread = (next: number[]) =>
      view.rerender(<FavouritesOpener {...props} guesses={next.map(guess)} />);
    return { onWritten, reread };
  }
  async function settled(onWritten: ReturnType<typeof vi.fn>, calls = 1) {
    await waitFor(() => expect(onWritten).toHaveBeenCalledTimes(calls));
    await waitFor(() => expect(screen.getAllByRole("button")[0]).toBeEnabled());
  }

  it("Yes puts focus on the Yes button of the guess that follows", async () => {
    routes["PUT /favourites/declared/top_five/1"] = () =>
      json({ changed: true, consequence: shaping });
    const { onWritten, reread } = opener([1, 2, 3]);
    await userEvent.click(yes(1));
    await settled(onWritten);
    reread([2, 3]);
    expect(yes(2)).toHaveFocus();
  });

  it("Not one of mine does the same, and the last guess falls back to the one before it", async () => {
    routes["PUT /favourites/passes/3"] = () => json({ changed: true, consequence: null });
    const { onWritten, reread } = opener([1, 2, 3]);
    await userEvent.click(screen.getByRole("button", { name: "Not one of mine: Game 3" }));
    await settled(onWritten);
    reread([1, 2]);
    expect(yes(2)).toHaveFocus();
  });

  it("answering the only guess puts focus on the search box", async () => {
    routes["PUT /favourites/declared/top_five/1"] = () =>
      json({ changed: true, consequence: shaping });
    const { onWritten, reread } = opener([1]);
    await userEvent.click(yes(1));
    await settled(onWritten);
    reread([]);
    expect(screen.getByRole("searchbox", { name: "Search the catalog" })).toHaveFocus();
  });

  it("Undo puts focus on the Yes button of the guess that came back", async () => {
    routes["PUT /favourites/passes/2"] = () => json({ changed: true, consequence: null });
    routes["DELETE /favourites/passes/2"] = () => json({ changed: true, consequence: null });
    const { onWritten, reread } = opener([1, 2]);
    await userEvent.click(screen.getByRole("button", { name: "Not one of mine: Game 2" }));
    await settled(onWritten);
    reread([1]);
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await settled(onWritten, 2);
    reread([1, 2]);
    expect(yes(2)).toHaveFocus();
  });

  it("a swap puts focus on the Yes button of the guess that follows the swapped one", async () => {
    routes["GET /favourites/search?q=persona"] = () =>
      json({ hits: [{ app_id: 8, name: "Persona 5", cover_url: "" }] });
    routes["PUT /favourites/declared/top_five/8"] = () =>
      json({ changed: true, consequence: shaping });
    routes["PUT /favourites/passes/1"] = () => json({ changed: true, consequence: null });
    const { onWritten, reread } = opener([1, 2]);
    await userEvent.click(screen.getByRole("button", { name: "Swap in another: Game 1" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "Search the catalog" }), "persona");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    await userEvent.click(await screen.findByRole("button", { name: "Choose Persona 5" }));
    await settled(onWritten);
    reread([2]);
    expect(yes(2)).toHaveFocus();
  });

  it("does not move focus when it was somewhere else when the answer was pressed", async () => {
    routes["PUT /favourites/declared/top_five/1"] = () =>
      json({ changed: true, consequence: shaping });
    const { onWritten, reread } = opener([1, 2]);
    const outside = outsideButton();
    outside.focus();
    fireEvent.click(yes(1));
    await settled(onWritten);
    reread([2]);
    expect(outside).toHaveFocus();
    outside.remove();
  });

  it("a plain read of new guesses moves no focus", () => {
    const { reread } = opener([1, 2]);
    reread([2, 3]);
    expect(document.body).toHaveFocus();
  });
});
