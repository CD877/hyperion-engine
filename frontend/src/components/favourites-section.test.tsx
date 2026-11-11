import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { FavouritesSection } from "./favourites-section";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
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
  // Only the two reads were repeated after the write.
  expect(seen.filter((key) => key === "GET /favourites")).toHaveLength(2);
  expect(seen.filter((key) => key === "GET /favourites/guesses")).toHaveLength(2);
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
  expect(seen.filter((key) => key === "GET /favourites")).toHaveLength(2);
  expect(seen.filter((key) => key === "GET /favourites/guesses")).toHaveLength(2);
  expect(seen.filter((key) => key === "GET /favourites/shelves")).toHaveLength(2);
  expect(seen.filter((key) => key === "GET /favourites/duels")).toHaveLength(2);
  for (const key of seen) expect(key, key).toMatch(/^(GET|PUT|DELETE) \/favourites(\/|$)/);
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
  expect(seen.filter((key) => key === "GET /favourites")).toHaveLength(2);
  expect(seen.filter((key) => key === "GET /favourites/duels")).toHaveLength(2);
  expect(seen.filter((key) => key === "GET /favourites/shelves")).toHaveLength(2);
  expect(seen.filter((key) => key === "GET /favourites/guesses")).toHaveLength(1);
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
  await userEvent.click(card.getByRole("button", { name: "Choose a shelf" }));
  await userEvent.click(card.getByRole("button", { name: "The one that made you a gamer" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Game 7 now shapes your suggestions through JRPGs.",
  );
  await waitFor(() => expect(screen.queryByText(line)).toBeNull());
  expect(seen.filter((key) => key === "GET /favourites/duels")).toHaveLength(3);
  expect(seen.filter((key) => key === "GET /favourites")).toHaveLength(3);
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
