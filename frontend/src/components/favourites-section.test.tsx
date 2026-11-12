import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { FavouritesSection } from "./favourites-section";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import { PROMPTS } from "@/lib/favourites";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 93 };
const other = { accountIncarnation: "00000000-0000-4000-8000-0000000000b2", epoch: 94 };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const jrpg = { kind: "facet", key: "jrpg", label: "jrpg", facet_id: "jrpg" };
const entry = (id: number, name: string, extra: Record<string, unknown> = {}) => ({
  app_id: id,
  name,
  cover_url: "",
  prompt_keys: ["top_five"],
  shapes: true,
  reason: null,
  property: jrpg,
  ...extra,
});
const guess = (id: number, name: string) => ({
  app_id: id,
  name,
  cover_url: "",
  hours_total: 120,
  basis: ["hours"],
});
const shaping = {
  shapes: true,
  property: jrpg,
  catalog_count: 38,
  library_count: 12,
  already: false,
  still_elsewhere: false,
  reason: null,
};

let seen: string[];
let routes: Record<string, () => Response | Promise<Response>>;
// How often each of the four free lists has been read so far.
const count = (key: string) => seen.filter((item) => item === key).length;
const reads = () => ({
  favourites: count("GET /favourites"),
  guesses: count("GET /favourites/guesses"),
  shelves: count("GET /favourites/shelves"),
  duels: count("GET /favourites/duels"),
});
const KEY = `hyperion.favourites.collapsed.${scope.accountIncarnation}`;

beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  window.localStorage.clear();
  seen = [];
  routes = {
    "GET /favourites": () => json({ favourites: [] }),
    "GET /favourites/guesses": () => json({ guesses: [], has_history: false }),
    "GET /favourites/shelves": () => json({ answered: [], skipped: [], dose: [] }),
    "GET /favourites/duels": () => json({ pairs: [], nominations: [] }),
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    if (url.pathname === "/api/csrf") return json({ token: "a" });
    const key = `${init?.method ?? "GET"} ${url.pathname}${url.search}`;
    seen.push(key);
    if (!(key in routes)) throw new Error(`Unexpected request ${key}`);
    return routes[key]();
  });
});

it("renders the heading and says favourites are the owner's own words", async () => {
  render(<FavouritesSection scope={scope} />);
  expect(screen.getByRole("heading", { name: "Favourites" })).toBeVisible();
  expect(
    screen.getByText("Favourites are your own words. They don't change your play history."),
  ).toBeVisible();
  await waitFor(() => expect(seen).toContain("GET /favourites/guesses"));
  expect(screen.queryByText("Your next Decision Report uses these.")).toBeNull();
});

it("lists each favourite with what it shapes, and says the next report uses them", async () => {
  routes["GET /favourites"] = () =>
    json({
      favourites: [
        entry(1, "Persona 5"),
        entry(-2, "Native Game", { shapes: false, property: null, reason: "no_anchor" }),
        entry(3, "Tetris", { property: { kind: "similar", key: "", label: "", facet_id: null } }),
        entry(4, "Hated", { shapes: false, property: null, reason: "not_for_me" }),
      ],
    });
  render(<FavouritesSection scope={scope} />);
  expect(await screen.findByText("Persona 5")).toBeVisible();
  expect(screen.getByText("Shapes suggestions through JRPGs")).toBeVisible();
  expect(
    screen.getByText("Saved. No tags or description yet, so it can't shape suggestions"),
  ).toBeVisible();
  expect(screen.getByText("Shapes suggestions through games similar to it")).toBeVisible();
  expect(screen.getByText("Not shaping suggestions: you marked it Not for me")).toBeVisible();
  expect(screen.getByText("Your next Decision Report uses these.")).toBeVisible();
});

it("shows the opener, then the refreshed list, after a favourite is declared", async () => {
  routes["GET /favourites/guesses"] = () =>
    json({ guesses: [guess(1, "Persona 5")], has_history: true });
  routes["PUT /favourites/declared/top_five/1"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
    routes["GET /favourites/guesses"] = () => json({ guesses: [], has_history: true });
    return json({ changed: true, consequence: shaping });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Yes, a favourite: Persona 5" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Persona 5 now shapes your suggestions through JRPGs.",
  );
  // The list came back from the server; nothing was added locally.
  expect(await screen.findByText("Shapes suggestions through JRPGs")).toBeVisible();
  expect(screen.getByText("Your next Decision Report uses these.")).toBeVisible();
  // A top-five favourite can change every list, so every list is read again, once.
  expect(reads()).toEqual({ favourites: 2, guesses: 2, shelves: 2, duels: 2 });
});

it("a pass reads the guesses, shelves and duels again, but not the favourites", async () => {
  routes["GET /favourites/guesses"] = () =>
    json({ guesses: [guess(1, "Persona 5")], has_history: true });
  routes["PUT /favourites/passes/1"] = () => {
    routes["GET /favourites/guesses"] = () => json({ guesses: [], has_history: true });
    return json({ changed: true, consequence: null });
  };
  routes["DELETE /favourites/passes/1"] = () => {
    routes["GET /favourites/guesses"] = () =>
      json({ guesses: [guess(1, "Persona 5")], has_history: true });
    return json({ changed: true, consequence: null });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Not one of mine: Persona 5" }));
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(await screen.findByRole("button", { name: "Yes, a favourite: Persona 5" })).toBeVisible();
  // The favourites list ignores passes; the guesses, the shelves' chips and the pairs do not.
  expect(reads()).toEqual({ favourites: 1, guesses: 3, shelves: 3, duels: 3 });
  for (const key of seen) expect(key, key).toMatch(/^(GET|PUT|DELETE) \/favourites(\/|$)/);
});

it("removes a favourite and says what changed", async () => {
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  routes["DELETE /favourites/declared/top_five/1"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [] });
    return json({
      changed: true,
      consequence: { ...shaping, shapes: false, property: null, catalog_count: null },
    });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Remove Persona 5" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Persona 5 no longer shapes your suggestions.",
  );
  await waitFor(() => expect(screen.queryByText("Shapes suggestions through JRPGs")).toBeNull());
});

const openShelves = (extra: Record<string, unknown> = {}) => ({
  answered: [],
  skipped: [],
  dose: [
    {
      prompt_key: "made_me_a_gamer",
      suggestions: [{ ...guess(2, "Hades"), nominated: false }],
    },
  ],
  ...extra,
});

it("keeps the hall of fame away until a favourite exists", async () => {
  routes["GET /favourites/shelves"] = () => json(openShelves());
  render(<FavouritesSection scope={scope} />);
  await waitFor(() => expect(seen).toContain("GET /favourites/guesses"));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("heading", { name: "Hall of fame" })).toBeNull();
  expect(screen.queryByRole("group", { name: "The one that made you a gamer" })).toBeNull();
});

it("shows the hall of fame once the first favourite is declared", async () => {
  routes["GET /favourites/guesses"] = () =>
    json({ guesses: [guess(1, "Persona 5")], has_history: true });
  routes["GET /favourites/shelves"] = () => json(openShelves());
  routes["PUT /favourites/declared/top_five/1"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
    return json({ changed: true, consequence: shaping });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Yes, a favourite: Persona 5" }));
  expect(await screen.findByRole("heading", { name: "Hall of fame" })).toBeVisible();
  expect(screen.getByRole("group", { name: "The one that made you a gamer" })).toBeVisible();
});

it("answers a shelf from the hall, then reloads only the free reads", async () => {
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  routes["GET /favourites/shelves"] = () => json(openShelves());
  routes["PUT /favourites/declared/made_me_a_gamer/2"] = () => {
    routes["GET /favourites/shelves"] = () =>
      json(
        openShelves({
          answered: [{ prompt_key: "made_me_a_gamer", app_id: 2, name: "Hades" }],
          dose: [],
        }),
      );
    return json({ changed: true, consequence: shaping });
  };
  render(<FavouritesSection scope={scope} />);
  const shelf = await screen.findByRole("group", { name: "The one that made you a gamer" });
  await userEvent.click(within(shelf).getByRole("button", { name: "Hades" }));
  expect(await screen.findByText("The one that made you a gamer: Hades")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("Hades now shapes your suggestions");
  // A shelf answer can change the list, the shelves and the nominations; the guesses are drawn
  // from the top five and the person's history, which it never touches.
  expect(reads()).toEqual({ favourites: 2, guesses: 1, shelves: 2, duels: 2 });
  for (const key of seen) expect(key, key).toMatch(/^(GET|PUT|DELETE) \/favourites(\/|$)/);
});

const twoShelves = () =>
  openShelves({
    dose: [
      { prompt_key: "made_me_a_gamer", suggestions: [{ ...guess(2, "Hades"), nominated: false }] },
      {
        prompt_key: "first_time_again",
        suggestions: [{ ...guess(3, "Celeste"), nominated: false }],
      },
    ],
  });
const shelfGroup = (key: keyof typeof PROMPTS) => screen.getByRole("group", { name: PROMPTS[key] });

it("skipping a shelf, and asking again, read only the shelves", async () => {
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  routes["GET /favourites/shelves"] = () => json(twoShelves());
  routes["PUT /favourites/shelf-skips/first_time_again"] = () => {
    routes["GET /favourites/shelves"] = () =>
      json({ ...twoShelves(), skipped: ["first_time_again"], dose: twoShelves().dose.slice(0, 1) });
    return json({ changed: true, consequence: null });
  };
  routes["DELETE /favourites/shelf-skips/first_time_again"] = () => {
    routes["GET /favourites/shelves"] = () => json(twoShelves());
    return json({ changed: true, consequence: null });
  };
  render(<FavouritesSection scope={scope} />);
  await screen.findByRole("group", { name: PROMPTS.first_time_again });
  await userEvent.click(
    within(shelfGroup("first_time_again")).getByRole("button", { name: "Skip this one" }),
  );
  await userEvent.click(await screen.findByRole("button", { name: "Show skipped shelves" }));
  expect(reads()).toEqual({ favourites: 1, guesses: 1, shelves: 2, duels: 1 });
  await userEvent.click(
    await screen.findByRole("button", { name: `Ask again: ${PROMPTS.first_time_again}` }),
  );
  await waitFor(() => expect(reads().shelves).toBe(3));
  expect(reads()).toEqual({ favourites: 1, guesses: 1, shelves: 3, duels: 1 });
  expect(await screen.findByRole("group", { name: PROMPTS.first_time_again })).toBeVisible();
});

it("reads every list when another read is still on its way", async () => {
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  routes["GET /favourites/shelves"] = () => json(twoShelves());
  routes["PUT /favourites/shelf-skips/first_time_again"] = () =>
    json({ changed: true, consequence: null });
  let release: () => void = () => {};
  routes["PUT /favourites/declared/made_me_a_gamer/2"] = () => {
    // The pairs read after this answer stays open until the test lets it go.
    routes["GET /favourites/duels"] = () => {
      routes["GET /favourites/duels"] = () => json({ pairs: [], nominations: [] });
      return new Promise<Response>((resolve) => {
        release = () => resolve(json({ pairs: [], nominations: [] }));
      });
    };
    return json({ changed: true, consequence: shaping });
  };
  render(<FavouritesSection scope={scope} />);
  await screen.findByRole("group", { name: PROMPTS.first_time_again });
  await userEvent.click(
    within(shelfGroup("made_me_a_gamer")).getByRole("button", { name: "Hades" }),
  );
  await waitFor(() => expect(reads().duels).toBe(2));
  // The skip starts while that read is open, and it overtakes it: it must not leave the
  // lists the first answer changed unread.
  await userEvent.click(
    within(shelfGroup("first_time_again")).getByRole("button", { name: "Skip this one" }),
  );
  await waitFor(() => expect(reads().duels).toBe(3));
  expect(reads()).toEqual({ favourites: 3, guesses: 2, shelves: 3, duels: 3 });
  release();
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(reads()).toEqual({ favourites: 3, guesses: 2, shelves: 3, duels: 3 });
});

it("reads every list when a write follows a read that failed", async () => {
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  routes["GET /favourites/shelves"] = () => json(twoShelves());
  routes["PUT /favourites/shelf-skips/first_time_again"] = () =>
    json({ changed: true, consequence: null });
  routes["PUT /favourites/declared/made_me_a_gamer/2"] = () => {
    routes["GET /favourites"] = () => {
      routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
      return json({ detail: { code: "boom", message: "no" } }, 500);
    };
    return json({ changed: true, consequence: shaping });
  };
  render(<FavouritesSection scope={scope} />);
  await screen.findByRole("group", { name: PROMPTS.first_time_again });
  await userEvent.click(
    within(shelfGroup("made_me_a_gamer")).getByRole("button", { name: "Hades" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("Favourites could not be loaded.");
  expect(reads()).toEqual({ favourites: 2, guesses: 1, shelves: 2, duels: 2 });
  await userEvent.click(
    within(shelfGroup("first_time_again")).getByRole("button", { name: "Skip this one" }),
  );
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(reads()).toEqual({ favourites: 3, guesses: 2, shelves: 3, duels: 3 });
});

const pairOf = (low: number, high: number) => ({
  low,
  high,
  low_name: `Game ${low}`,
  high_name: `Game ${high}`,
});
const nominationOf = (id: number, over: number[]) => ({
  app_id: id,
  name: `Game ${id}`,
  over: over.map((n) => ({ app_id: n, name: `Game ${n}` })),
});
const duelsRead = (extra: Record<string, unknown> = {}) => ({
  pairs: [pairOf(1, 2), pairOf(1, 3), pairOf(2, 3)],
  nominations: [],
  ...extra,
});
const three = () => [entry(1, "Game 1"), entry(2, "Game 2"), entry(3, "Game 3")];
const KEPT = "Kept. Hyperion won't ask about this pair again.";
const pairGroup = (a: number, b: number) =>
  screen.getByRole("group", { name: `Game ${a} or Game ${b}` });
const listItem = (name: string) =>
  screen.getByRole("button", { name: `Remove ${name}` }).closest("li");

it("asks which meant more after the hall of fame, once a favourite exists", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["GET /favourites/shelves"] = () => json(openShelves());
  routes["GET /favourites/duels"] = () => json(duelsRead());
  render(<FavouritesSection scope={scope} />);
  const heading = await screen.findByRole("heading", { name: "Which meant more to you?" });
  expect(pairGroup(1, 2)).toBeVisible();
  const hall = screen.getByRole("heading", { name: "Hall of fame" });
  expect(hall.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

it("keeps this or that away with no favourite, and with no pair to ask", async () => {
  routes["GET /favourites/duels"] = () => json(duelsRead());
  const first = render(<FavouritesSection scope={scope} />);
  await waitFor(() => expect(seen).toContain("GET /favourites/duels"));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("heading", { name: "Which meant more to you?" })).toBeNull();
  first.unmount();
  seen.length = 0;
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["GET /favourites/duels"] = () => json({ pairs: [], nominations: [] });
  render(<FavouritesSection scope={scope} />);
  await screen.findByText("Game 1");
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("heading", { name: "Which meant more to you?" })).toBeNull();
});

it("reorders the list on an answer, marks the favourite that moved up, then reloads only the free reads", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["GET /favourites/duels"] = () => json(duelsRead());
  routes["PUT /favourites/duels/1/2"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [three()[1], three()[0], three()[2]] });
    routes["GET /favourites/duels"] = () =>
      json(duelsRead({ pairs: [pairOf(1, 3), pairOf(2, 3)] }));
    return json({ changed: true, consequence: null });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(
    within(await screen.findByRole("group", { name: "Game 1 or Game 2" })).getByRole("button", {
      name: "Game 2",
    }),
  );
  await waitFor(() => expect(listItem("Game 2")).toHaveAttribute("data-moved", "true"));
  expect(listItem("Game 1")).not.toHaveAttribute("data-moved");
  const order = screen
    .getAllByRole("button", { name: /^Remove / })
    .map((b) => b.getAttribute("aria-label"));
  expect(order).toEqual(["Remove Game 2", "Remove Game 1", "Remove Game 3"]);
  // The move is said to a screen reader in words, with no number and no pair outcome.
  expect(screen.getByRole("status")).toHaveTextContent("Game 2 moved up.");
  expect(screen.queryByText(KEPT)).toBeNull();
  expect(screen.queryByRole("group", { name: "Game 1 or Game 2" })).toBeNull();
  // The nominations did not change, so the shelves are not read again; the guesses never are.
  expect(reads()).toEqual({ favourites: 2, guesses: 1, shelves: 1, duels: 2 });
  for (const key of seen) expect(key, key).toMatch(/^(GET|PUT|DELETE) \/favourites(\/|$)/);
  // The highlight is brief.
  await waitFor(() => expect(listItem("Game 2")).not.toHaveAttribute("data-moved"), {
    timeout: 4000,
  });
  expect(screen.queryByRole("status")).toBeNull();
});

it("says the pair was kept when the answer changes neither the list nor the nominations", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["GET /favourites/duels"] = () => json(duelsRead());
  routes["PUT /favourites/duels/1/2"] = () => {
    routes["GET /favourites/duels"] = () =>
      json(duelsRead({ pairs: [pairOf(1, 3), pairOf(2, 3)] }));
    return json({ changed: true, consequence: null });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(
    within(await screen.findByRole("group", { name: "Game 1 or Game 2" })).getByRole("button", {
      name: "Can't choose",
    }),
  );
  expect(await screen.findByRole("status")).toHaveTextContent(KEPT);
  for (const name of ["Game 1", "Game 2", "Game 3"])
    expect(listItem(name)).not.toHaveAttribute("data-moved");
  expect(reads()).toEqual({ favourites: 2, guesses: 1, shelves: 1, duels: 2 });
});

it("nominates a game, puts it on a shelf, and reloads the free reads again", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["GET /favourites/shelves"] = () => json(openShelves());
  routes["GET /favourites/duels"] = () => json(duelsRead());
  routes["PUT /favourites/duels/1/2"] = () => {
    routes["GET /favourites/duels"] = () =>
      json(duelsRead({ pairs: [pairOf(1, 3)], nominations: [nominationOf(7, [8, 9])] }));
    return json({ changed: true, consequence: null });
  };
  routes["PUT /favourites/declared/made_me_a_gamer/7"] = () => {
    routes["GET /favourites/duels"] = () => json(duelsRead({ pairs: [pairOf(1, 3)] }));
    return json({ changed: true, consequence: shaping });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(
    within(await screen.findByRole("group", { name: "Game 1 or Game 2" })).getByRole("button", {
      name: "Game 1",
    }),
  );
  const line = "You chose Game 7 over Game 8 and Game 9. Put it on a shelf?";
  const card = within(await screen.findByRole("group", { name: line }));
  // A nomination is the card's news; the pair is not also called kept.
  expect(screen.queryByText(KEPT)).toBeNull();
  // The nominations changed, and the shelves' chips follow them: the shelves are read again.
  expect(reads()).toEqual({ favourites: 2, guesses: 1, shelves: 2, duels: 2 });
  await userEvent.click(card.getByRole("button", { name: "Choose a shelf" }));
  await userEvent.click(card.getByRole("button", { name: "The one that made you a gamer" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Game 7 now shapes your suggestions through JRPGs.",
  );
  await waitFor(() => expect(screen.queryByText(line)).toBeNull());
  expect(reads()).toEqual({ favourites: 3, guesses: 1, shelves: 3, duels: 3 });
  for (const key of seen) expect(key, key).toMatch(/^(GET|PUT|DELETE) \/favourites(\/|$)/);
});

it("says the favourites could not be read when the refresh after an answer fails, and does not call the pair kept", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["GET /favourites/duels"] = () => json(duelsRead());
  routes["PUT /favourites/duels/1/2"] = () => {
    routes["GET /favourites/duels"] = () => json({ detail: { code: "boom", message: "no" } }, 500);
    return json({ changed: true, consequence: null });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(
    within(await screen.findByRole("group", { name: "Game 1 or Game 2" })).getByRole("button", {
      name: "Game 1",
    }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("Favourites could not be loaded.");
  expect(screen.queryByText(KEPT)).toBeNull();
  expect(screen.queryByRole("status")).toBeNull();
});

it("Not now collapses it, stops reading, and the choice survives a remount", async () => {
  const first = render(<FavouritesSection scope={scope} />);
  await waitFor(() => expect(seen).toContain("GET /favourites"));
  await userEvent.click(screen.getByRole("button", { name: "Not now" }));
  expect(screen.getByRole("button", { name: "Open favourites" })).toBeVisible();
  expect(window.localStorage.getItem(KEY)).toBe("1");
  first.unmount();
  seen.length = 0;
  render(<FavouritesSection scope={scope} />);
  expect(screen.getByRole("button", { name: "Open favourites" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Not now" })).toBeNull();
  expect(seen).toEqual([]);
  await userEvent.click(screen.getByRole("button", { name: "Open favourites" }));
  await waitFor(() => expect(seen).toContain("GET /favourites"));
  expect(window.localStorage.getItem(KEY)).toBeNull();
});

it("remembers the choice per account incarnation", async () => {
  window.localStorage.setItem(KEY, "1");
  setAccountSession({ ...other, checking: false });
  render(<FavouritesSection scope={other} />);
  expect(screen.getByRole("button", { name: "Not now" })).toBeVisible();
  await waitFor(() => expect(seen).toContain("GET /favourites"));
});

it("still renders when storage throws", async () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("blocked");
  });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("blocked");
  });
  render(<FavouritesSection scope={scope} />);
  expect(screen.getByRole("heading", { name: "Favourites" })).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Not now" }));
  expect(screen.getByRole("button", { name: "Open favourites" })).toBeVisible();
});

it("never calls a recommendation or run endpoint", async () => {
  routes["GET /favourites/guesses"] = () =>
    json({ guesses: [guess(1, "Persona 5")], has_history: true });
  routes["PUT /favourites/declared/top_five/1"] = () =>
    json({ changed: true, consequence: shaping });
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Yes, a favourite: Persona 5" }));
  await screen.findByRole("status");
  expect(seen.length).toBeGreaterThan(3);
  for (const key of seen) expect(key, key).toMatch(/^(GET|PUT|DELETE) \/favourites(\/|$)/);
});

it("says so, with a retry, when the favourites cannot be read", async () => {
  routes["GET /favourites"] = () => json({ detail: { code: "boom", message: "no" } }, 500);
  render(<FavouritesSection scope={scope} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Favourites could not be loaded.");
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Persona 5")).toBeVisible();
});

it("drops a response from a previous incarnation", async () => {
  let release: (value: Response) => void = () => {};
  routes["GET /favourites"] = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  const view = render(<FavouritesSection scope={scope} />);
  await waitFor(() => expect(seen).toContain("GET /favourites"));
  // The session moves to another account before the first one's list arrives.
  setAccountSession({ ...other, checking: false });
  routes["GET /favourites"] = () => json({ favourites: [entry(7, "Other Account Game")] });
  view.rerender(<FavouritesSection scope={other} />);
  expect(await screen.findByText("Other Account Game")).toBeVisible();
  release(json({ favourites: [entry(1, "Previous Account Game")] }));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByText("Previous Account Game")).toBeNull();
  expect(screen.getByText("Other Account Game")).toBeVisible();
});

it("drops the answer to a declare made by a previous incarnation", async () => {
  let release: (value: Response) => void = () => {};
  routes["GET /favourites/guesses"] = () =>
    json({ guesses: [guess(1, "Persona 5")], has_history: true });
  routes["PUT /favourites/declared/top_five/1"] = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  const view = render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Yes, a favourite: Persona 5" }));
  await waitFor(() => expect(seen).toContain("PUT /favourites/declared/top_five/1"));
  setAccountSession({ ...other, checking: false });
  routes["GET /favourites/guesses"] = () => json({ guesses: [], has_history: false });
  view.rerender(<FavouritesSection scope={other} />);
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: /Yes, a favourite/ })).toBeNull(),
  );
  release(json({ changed: true, consequence: shaping }));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.queryByText(/now shapes your suggestions/)).toBeNull();
});

const unshaped = { ...shaping, shapes: false, property: null, catalog_count: null };
const removeButton = (name: string) => screen.getByRole("button", { name: `Remove ${name}` });

it("hands focus to the next favourite's Remove button when one is removed", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["DELETE /favourites/declared/top_five/1"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [three()[1], three()[2]] });
    return json({ changed: true, consequence: unshaped });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Remove Game 1" }));
  await waitFor(() => expect(removeButton("Game 2")).toHaveFocus());
  expect(screen.queryByRole("button", { name: "Remove Game 1" })).toBeNull();
});

it("hands focus to the favourite before it when the last one is removed", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["DELETE /favourites/declared/top_five/3"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [three()[0], three()[1]] });
    return json({ changed: true, consequence: unshaped });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Remove Game 3" }));
  await waitFor(() => expect(removeButton("Game 2")).toHaveFocus());
});

it("hands focus to the section heading when the only favourite is removed", async () => {
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  routes["DELETE /favourites/declared/top_five/1"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [] });
    return json({ changed: true, consequence: unshaped });
  };
  render(<FavouritesSection scope={scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "Remove Persona 5" }));
  const heading = screen.getByRole("heading", { name: "Favourites" });
  await waitFor(() => expect(heading).toHaveFocus());
  expect(heading).toHaveAttribute("tabindex", "-1");
});

it("leaves focus alone when a favourite is removed and focus was elsewhere", async () => {
  routes["GET /favourites"] = () => json({ favourites: three() });
  routes["DELETE /favourites/declared/top_five/1"] = () => {
    routes["GET /favourites"] = () => json({ favourites: [three()[1], three()[2]] });
    return json({ changed: true, consequence: unshaped });
  };
  render(<FavouritesSection scope={scope} />);
  const remove = await screen.findByRole("button", { name: "Remove Game 1" });
  // A click from the pointer inside the page but outside the section: focus never entered it.
  const outside = document.createElement("button");
  document.body.appendChild(outside);
  outside.focus();
  remove.click();
  await waitFor(() => expect(screen.queryByRole("button", { name: "Remove Game 1" })).toBeNull());
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(outside).toHaveFocus();
  outside.remove();
});

it("hands focus to the Change button of a shelf answered through the section", async () => {
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  routes["GET /favourites/shelves"] = () => json(openShelves());
  routes["PUT /favourites/declared/made_me_a_gamer/2"] = () => {
    routes["GET /favourites/shelves"] = () =>
      json(
        openShelves({
          answered: [{ prompt_key: "made_me_a_gamer", app_id: 2, name: "Hades" }],
          dose: [],
        }),
      );
    return json({ changed: true, consequence: shaping });
  };
  render(<FavouritesSection scope={scope} />);
  const shelf = await screen.findByRole("group", { name: "The one that made you a gamer" });
  await userEvent.click(within(shelf).getByRole("button", { name: "Hades" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Change your answer: The one that made you a gamer" }),
    ).toHaveFocus(),
  );
});

it("moves no focus when the lists are read again without an answer", async () => {
  routes["GET /favourites"] = () => json({ detail: { code: "boom", message: "no" } }, 500);
  render(<FavouritesSection scope={scope} />);
  await screen.findByRole("alert");
  routes["GET /favourites"] = () => json({ favourites: [entry(1, "Persona 5")] });
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Persona 5")).toBeVisible();
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(document.body).toHaveFocus();
});
