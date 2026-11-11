import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { FavouritesShelves } from "./favourites-shelves";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import type { ShelfKey, ShelfSuggestion, Shelves } from "@/lib/favourites-api";
import {
  NOT_FOR_ME_ERROR,
  NO_RESULTS_LINE,
  PROMPTS,
  SEARCH_ERROR,
  SHELVES_HEADING,
  WRITE_ERROR,
} from "@/lib/favourites";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 95 };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const suggestion = (n: number, extra: Partial<ShelfSuggestion> = {}): ShelfSuggestion => ({
  app_id: n,
  name: `Game ${n}`,
  cover_url: "",
  hours_total: 120,
  basis: ["hours"],
  nominated: false,
  ...extra,
});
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
const notShaping = { ...shaping, shapes: false, property: null, catalog_count: null };

const shelves = (extra: Partial<Shelves> = {}): Shelves => ({
  answered: [],
  skipped: [],
  dose: [
    {
      prompt_key: "made_me_a_gamer",
      suggestions: [suggestion(1, { basis: ["enjoyed", "hours"] }), suggestion(2), suggestion(3)],
    },
    { prompt_key: "first_time_again", suggestions: [suggestion(4)] },
    { prompt_key: "comfort", suggestions: [] },
  ],
  ...extra,
});
const group = (key: ShelfKey) => screen.getByRole("group", { name: PROMPTS[key] });

let sent: string[];
let routes: Record<string, () => Response | Promise<Response>>;
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  sent = [];
  routes = {};
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    if (url.pathname === "/api/csrf") return json({ token: "a" });
    const key = `${init?.method ?? "GET"} ${url.pathname}${url.search}`;
    sent.push(key);
    if (!(key in routes)) throw new Error(`Unexpected request ${key}`);
    return routes[key]();
  });
});

function hall(read: Shelves = shelves()) {
  const onWritten = vi.fn();
  const view = render(<FavouritesShelves scope={scope} shelves={read} onWritten={onWritten} />);
  return { onWritten, view };
}

it("shows the open shelves in the spec's words, each with chips and a search", () => {
  hall();
  expect(screen.getByRole("heading", { name: SHELVES_HEADING })).toBeVisible();
  expect(screen.getAllByRole("group")).toHaveLength(3);
  expect(screen.getByText("The one that made you a gamer")).toBeVisible();
  expect(
    screen.getByText("The one you'd forget so you could play it for the first time again"),
  ).toBeVisible();
  expect(screen.getByText("The one you go back to when you want something familiar")).toBeVisible();
  const first = within(group("made_me_a_gamer"));
  expect(first.getAllByRole("button", { name: /^Game \d$/ })).toHaveLength(3);
  expect(first.getByText("You marked it enjoyed")).toBeVisible();
  expect(first.getAllByText("Played for about 120 hours")).toHaveLength(3);
  for (const key of ["made_me_a_gamer", "first_time_again", "comfort"] as const) {
    const shelf = within(group(key));
    expect(
      shelf.getByRole("searchbox", { name: `Search the catalog for: ${PROMPTS[key]}` }),
    ).toBeVisible();
    expect(shelf.getByRole("button", { name: "Skip this one" })).toBeVisible();
  }
  // A shelf with nothing to suggest still has its search.
  expect(within(group("comfort")).queryAllByRole("button", { name: /^Game \d$/ })).toHaveLength(0);
});

it("each shelf search box says what it is for on screen, and keeps its full accessible name", () => {
  hall();
  for (const key of ["made_me_a_gamer", "first_time_again", "comfort"] as const) {
    const box = within(group(key)).getByRole("searchbox", {
      name: `Search the catalog for: ${PROMPTS[key]}`,
    });
    expect(box).toHaveAttribute("placeholder", "Search for a game");
  }
  expect(screen.getAllByPlaceholderText("Search for a game")).toHaveLength(3);
});

it("never says how many shelves remain", () => {
  const { view } = hall(
    shelves({
      skipped: ["story"],
      answered: [{ prompt_key: "world", app_id: 9, name: "Elden Ring" }],
    }),
  );
  expect(view.container.textContent ?? "").not.toMatch(/remain|\bleft\b|\bmore\b|\d+ of \d+/i);
});

it("a chip declares that game for that shelf and says what it changed", async () => {
  routes["PUT /favourites/declared/first_time_again/4"] = () =>
    json({ changed: true, consequence: shaping });
  const { onWritten } = hall();
  await userEvent.click(within(group("first_time_again")).getByRole("button", { name: "Game 4" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Game 4 now shapes your suggestions through JRPGs. The catalog has 38 others, 12 of them in your library.",
  );
  expect(onWritten).toHaveBeenCalledTimes(1);
  // The component only writes; the section reads again.
  expect(sent).toEqual(["PUT /favourites/declared/first_time_again/4"]);
});

it("a search result declares that game for the shelf it was searched on", async () => {
  routes["GET /favourites/search?q=persona"] = () =>
    json({ hits: [{ app_id: 8, name: "Persona 5", cover_url: "" }] });
  routes["PUT /favourites/declared/comfort/8"] = () =>
    json({ changed: true, consequence: shaping });
  const { onWritten } = hall();
  const shelf = within(group("comfort"));
  await userEvent.type(
    shelf.getByRole("searchbox", { name: `Search the catalog for: ${PROMPTS.comfort}` }),
    "persona",
  );
  await userEvent.click(shelf.getByRole("button", { name: "Search" }));
  await userEvent.click(await shelf.findByRole("button", { name: "Choose Persona 5" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Persona 5 now shapes your suggestions through JRPGs.",
  );
  expect(onWritten).toHaveBeenCalledTimes(1);
  expect(sent).toEqual(["GET /favourites/search?q=persona", "PUT /favourites/declared/comfort/8"]);
  // The result list belongs to the shelf that searched.
  expect(within(group("made_me_a_gamer")).queryByText("Persona 5")).toBeNull();
});

it("needs two characters to search, and says so when nothing is found or the search fails", async () => {
  routes["GET /favourites/search?q=zz"] = () => json({ hits: [] });
  routes["GET /favourites/search?q=boom"] = () =>
    json({ detail: { code: "x", message: "no" } }, 500);
  hall();
  const shelf = within(group("comfort"));
  const box = shelf.getByRole("searchbox", { name: `Search the catalog for: ${PROMPTS.comfort}` });
  await userEvent.type(box, "z");
  expect(shelf.getByRole("button", { name: "Search" })).toBeDisabled();
  await userEvent.type(box, "z");
  await userEvent.click(shelf.getByRole("button", { name: "Search" }));
  expect(await shelf.findByText(NO_RESULTS_LINE)).toBeVisible();
  await userEvent.clear(box);
  await userEvent.type(box, "boom");
  await userEvent.click(shelf.getByRole("button", { name: "Search" }));
  expect(await shelf.findByRole("alert")).toHaveTextContent(SEARCH_ERROR);
});

it("Skip this one stores a skip for that shelf and announces nothing", async () => {
  routes["PUT /favourites/shelf-skips/first_time_again"] = () =>
    json({ changed: true, consequence: null });
  const { onWritten } = hall();
  await userEvent.click(
    within(group("first_time_again")).getByRole("button", { name: "Skip this one" }),
  );
  await waitFor(() => expect(onWritten).toHaveBeenCalledTimes(1));
  expect(screen.queryByRole("status")).toBeNull();
  expect(sent).toEqual(["PUT /favourites/shelf-skips/first_time_again"]);
});

it("keeps skipped shelves hidden until opened, and Ask again takes the skip off", async () => {
  routes["DELETE /favourites/shelf-skips/story"] = () => json({ changed: true, consequence: null });
  const { onWritten } = hall(shelves({ skipped: ["story", "world"] }));
  expect(screen.queryByText(PROMPTS.story)).toBeNull();
  const toggle = screen.getByRole("button", { name: "Show skipped shelves" });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  await userEvent.click(toggle);
  expect(screen.getByRole("button", { name: "Hide skipped shelves" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  expect(group("story")).toBeVisible();
  expect(group("world")).toBeVisible();
  await userEvent.click(
    within(group("story")).getByRole("button", { name: `Ask again: ${PROMPTS.story}` }),
  );
  await waitFor(() => expect(onWritten).toHaveBeenCalledTimes(1));
  expect(sent).toEqual(["DELETE /favourites/shelf-skips/story"]);
  await userEvent.click(screen.getByRole("button", { name: "Hide skipped shelves" }));
  expect(screen.queryByText(PROMPTS.story)).toBeNull();
});

it("answering a skipped shelf from the opened list declares it", async () => {
  routes["GET /favourites/search?q=disco"] = () =>
    json({ hits: [{ app_id: 6, name: "Disco Elysium", cover_url: "" }] });
  routes["PUT /favourites/declared/story/6"] = () => json({ changed: true, consequence: shaping });
  const { onWritten } = hall(shelves({ skipped: ["story"] }));
  await userEvent.click(screen.getByRole("button", { name: "Show skipped shelves" }));
  const shelf = within(group("story"));
  await userEvent.type(
    shelf.getByRole("searchbox", { name: `Search the catalog for: ${PROMPTS.story}` }),
    "disco",
  );
  await userEvent.click(shelf.getByRole("button", { name: "Search" }));
  await userEvent.click(await shelf.findByRole("button", { name: "Choose Disco Elysium" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Disco Elysium now shapes");
  expect(onWritten).toHaveBeenCalledTimes(1);
});

it("offers no skipped list when nothing is skipped", () => {
  hall();
  expect(screen.queryByRole("button", { name: /skipped shelves/ })).toBeNull();
});

const answered: Shelves["answered"] = [
  { prompt_key: "story", app_id: 8, name: "Disco Elysium" },
  { prompt_key: "world", app_id: 9, name: "Elden Ring" },
];
const rowOf = (text: string) => screen.getByText(text).closest("li") as HTMLElement;

it("lists an answered shelf as the prompt, a colon and the game, with Change and Remove", () => {
  hall(shelves({ answered }));
  const row = within(rowOf("The story that stayed with you: Disco Elysium"));
  expect(screen.getByText("The world you'd move into: Elden Ring")).toBeVisible();
  expect(
    row.getByRole("button", { name: `Change your answer: ${PROMPTS.story}` }),
  ).toHaveTextContent(/^Change$/);
  expect(
    row.getByRole("button", { name: `Remove your answer: ${PROMPTS.story}` }),
  ).toHaveTextContent(/^Remove$/);
  // An answered shelf is not asked again.
  expect(screen.queryByRole("group", { name: PROMPTS.story })).toBeNull();
});

it("Remove takes the game off its shelf and says what changed", async () => {
  routes["DELETE /favourites/declared/story/8"] = () =>
    json({ changed: true, consequence: notShaping });
  const { onWritten } = hall(shelves({ answered }));
  await userEvent.click(
    screen.getByRole("button", { name: `Remove your answer: ${PROMPTS.story}` }),
  );
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Disco Elysium no longer shapes your suggestions.",
  );
  expect(onWritten).toHaveBeenCalledTimes(1);
  expect(sent).toEqual(["DELETE /favourites/declared/story/8"]);
});

it("Remove still says something when the answer carries no consequence", async () => {
  routes["DELETE /favourites/declared/world/9"] = () => json({ changed: false, consequence: null });
  hall(shelves({ answered }));
  await userEvent.click(
    screen.getByRole("button", { name: `Remove your answer: ${PROMPTS.world}` }),
  );
  expect(await screen.findByRole("status")).toHaveTextContent("Elden Ring is off that shelf.");
});

it("Change opens a search for that shelf and a new game replaces the answer", async () => {
  routes["GET /favourites/search?q=hades"] = () =>
    json({ hits: [{ app_id: 4, name: "Hades", cover_url: "" }] });
  routes["PUT /favourites/declared/story/4"] = () => json({ changed: true, consequence: shaping });
  const { onWritten } = hall(shelves({ answered, dose: [] }));
  await userEvent.click(
    screen.getByRole("button", { name: `Change your answer: ${PROMPTS.story}` }),
  );
  const box = screen.getByRole("searchbox", { name: `Search the catalog for: ${PROMPTS.story}` });
  await userEvent.type(box, "hades");
  await userEvent.click(screen.getByRole("button", { name: "Search" }));
  await userEvent.click(await screen.findByRole("button", { name: "Choose Hades" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Hades now shapes");
  expect(onWritten).toHaveBeenCalledTimes(1);
  // The search closes itself once the answer is saved.
  expect(screen.queryByRole("searchbox", { name: /Search the catalog for/ })).toBeNull();
});

it("Cancel closes the Change search without writing", async () => {
  const { onWritten } = hall(shelves({ answered, dose: [] }));
  await userEvent.click(
    screen.getByRole("button", { name: `Change your answer: ${PROMPTS.story}` }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("searchbox", { name: /Search the catalog for/ })).toBeNull();
  expect(sent).toEqual([]);
  expect(onWritten).not.toHaveBeenCalled();
});

it("shows no prompt and no announcement when every shelf is answered or skipped", () => {
  const settled = shelves({
    dose: [],
    answered: (["made_me_a_gamer", "first_time_again", "comfort", "story", "world"] as const).map(
      (key, index) => ({ prompt_key: key, app_id: index + 1, name: `Game ${index + 1}` }),
    ),
    skipped: ["hidden_gem", "took_over", "proudest", "soundtrack", "changed_games"],
  });
  const { view } = hall(settled);
  expect(screen.queryAllByRole("group")).toHaveLength(0);
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.queryByRole("button", { name: "Skip this one" })).toBeNull();
  expect(view.container.textContent ?? "").not.toMatch(
    /\b(all|every|done|complete|completed|finished)\b/i,
  );
});

it("drops the answer to a write made by a previous incarnation", async () => {
  let release: (value: Response) => void = () => {};
  routes["PUT /favourites/declared/first_time_again/4"] = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  const { onWritten } = hall();
  await userEvent.click(within(group("first_time_again")).getByRole("button", { name: "Game 4" }));
  await waitFor(() => expect(sent).toContain("PUT /favourites/declared/first_time_again/4"));
  setAccountSession({ ...scope, epoch: scope.epoch + 1, checking: false });
  release(json({ changed: true, consequence: shaping }));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("status")).toBeNull();
  expect(onWritten).not.toHaveBeenCalled();
});

it("says a Not for me game cannot be a favourite, and does not refresh", async () => {
  routes["PUT /favourites/declared/first_time_again/4"] = () =>
    json({ detail: { code: "favourite_not_for_me", message: "no" } }, 409);
  const { onWritten } = hall();
  await userEvent.click(within(group("first_time_again")).getByRole("button", { name: "Game 4" }));
  expect(await screen.findByRole("status")).toHaveTextContent(NOT_FOR_ME_ERROR);
  expect(onWritten).not.toHaveBeenCalled();
});

it("says a write could not be saved, for any other failure", async () => {
  routes["PUT /favourites/shelf-skips/comfort"] = () =>
    json({ detail: { code: "boom", message: "no" } }, 500);
  const { onWritten } = hall();
  await userEvent.click(within(group("comfort")).getByRole("button", { name: "Skip this one" }));
  expect(await screen.findByRole("status")).toHaveTextContent(WRITE_ERROR);
  expect(onWritten).not.toHaveBeenCalled();
});

it("holds every button while a write is in flight, then frees them", async () => {
  let release: (value: Response) => void = () => {};
  routes["PUT /favourites/declared/first_time_again/4"] = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  hall(shelves({ answered, skipped: ["soundtrack"] }));
  await userEvent.click(within(group("first_time_again")).getByRole("button", { name: "Game 4" }));
  await waitFor(() => expect(sent).toHaveLength(1));
  for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
  release(json({ changed: true, consequence: shaping }));
  await screen.findByRole("status");
  await waitFor(() =>
    expect(within(group("first_time_again")).getByRole("button", { name: "Game 4" })).toBeEnabled(),
  );
});
