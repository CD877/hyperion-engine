import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { FavouritesOpener } from "./favourites-opener";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import type { GuessEntry } from "@/lib/favourites-api";
import { GUESS_HEADING } from "@/lib/favourites";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 92 };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const guess = (n: number, extra: Partial<GuessEntry> = {}): GuessEntry => ({
  app_id: n,
  name: `Game ${n}`,
  cover_url: "",
  hours_total: 120,
  basis: ["hours"],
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

function opener(props: Partial<Parameters<typeof FavouritesOpener>[0]> = {}) {
  const onWritten = vi.fn();
  render(
    <FavouritesOpener
      scope={scope}
      guesses={[guess(1, { basis: ["enjoyed", "hours"] }), guess(2)]}
      hasHistory
      favouriteCount={0}
      onWritten={onWritten}
      {...props}
    />,
  );
  return onWritten;
}

it("shows what the history points at, at most five, each with its basis", () => {
  opener({
    guesses: [1, 2, 3, 4, 5, 6].map((n) =>
      guess(n, n === 1 ? { basis: ["enjoyed", "reported_completed", "hours"] } : {}),
    ),
  });
  expect(screen.getByRole("heading", { name: GUESS_HEADING })).toBeVisible();
  expect(screen.getAllByRole("button", { name: /^Yes, a favourite: / })).toHaveLength(5);
  expect(screen.queryByText("Game 6")).toBeNull();
  expect(screen.getByText("You marked it enjoyed")).toBeVisible();
  expect(screen.getByText("You marked it finished")).toBeVisible();
  expect(screen.getAllByText("Played for about 120 hours")).toHaveLength(5);
});

it("Yes, a favourite declares into the top five and says what it changed", async () => {
  routes["PUT /favourites/declared/top_five/1"] = () =>
    json({ changed: true, consequence: shaping });
  const onWritten = opener();
  await userEvent.click(screen.getByRole("button", { name: "Yes, a favourite: Game 1" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Game 1 now shapes your suggestions through JRPGs. The catalog has 38 others, 12 of them in your library.",
  );
  expect(sent).toEqual(["PUT /favourites/declared/top_five/1"]);
  expect(onWritten).toHaveBeenCalledTimes(1);
});

it("Not one of mine passes, says so, and Undo takes it back", async () => {
  routes["PUT /favourites/passes/2"] = () => json({ changed: true, consequence: null });
  routes["DELETE /favourites/passes/2"] = () => json({ changed: true, consequence: null });
  const onWritten = opener();
  await userEvent.click(screen.getByRole("button", { name: "Not one of mine: Game 2" }));
  expect(await screen.findByText("Hyperion won't guess it again.")).toBeVisible();
  expect(onWritten).toHaveBeenCalledTimes(1);
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  await waitFor(() => expect(screen.queryByText("Hyperion won't guess it again.")).toBeNull());
  expect(sent).toEqual(["PUT /favourites/passes/2", "DELETE /favourites/passes/2"]);
  expect(onWritten).toHaveBeenCalledTimes(2);
});

it("Swap in another searches, then declares the chosen game and passes the guess", async () => {
  routes["GET /favourites/search?q=persona"] = () =>
    json({ hits: [{ app_id: 8, name: "Persona 5", cover_url: "" }] });
  routes["PUT /favourites/declared/top_five/8"] = () =>
    json({ changed: true, consequence: shaping });
  routes["PUT /favourites/passes/1"] = () => json({ changed: true, consequence: null });
  const onWritten = opener();
  await userEvent.click(screen.getByRole("button", { name: "Swap in another: Game 1" }));
  await userEvent.type(screen.getByRole("searchbox", { name: "Search the catalog" }), "persona");
  await userEvent.click(screen.getByRole("button", { name: "Search" }));
  await userEvent.click(await screen.findByRole("button", { name: "Choose Persona 5" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Persona 5 now shapes your suggestions through JRPGs.",
  );
  // The chosen game is declared first, so a failed declare never silences the guess.
  expect(sent).toEqual([
    "GET /favourites/search?q=persona",
    "PUT /favourites/declared/top_five/8",
    "PUT /favourites/passes/1",
  ]);
  expect(onWritten).toHaveBeenCalled();
});

it("does not pass the guess when the swapped-in game cannot be declared", async () => {
  routes["GET /favourites/search?q=persona"] = () =>
    json({ hits: [{ app_id: 8, name: "Persona 5", cover_url: "" }] });
  routes["PUT /favourites/declared/top_five/8"] = () =>
    json({ detail: { code: "favourite_not_for_me", message: "no" } }, 409);
  opener();
  await userEvent.click(screen.getByRole("button", { name: "Swap in another: Game 1" }));
  await userEvent.type(screen.getByRole("searchbox", { name: "Search the catalog" }), "persona");
  await userEvent.click(screen.getByRole("button", { name: "Search" }));
  await userEvent.click(await screen.findByRole("button", { name: "Choose Persona 5" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "You marked that game Not for me, so it can't be a favourite.",
  );
  expect(sent).not.toContain("PUT /favourites/passes/1");
});

it("will not search for fewer than two characters", async () => {
  opener();
  await userEvent.click(screen.getByRole("button", { name: "Swap in another: Game 1" }));
  await userEvent.type(screen.getByRole("searchbox", { name: "Search the catalog" }), " a ");
  expect(screen.getByRole("button", { name: "Search" })).toBeDisabled();
  expect(sent).toEqual([]);
});

it("says plainly when a full top five blocks a favourite", async () => {
  routes["PUT /favourites/declared/top_five/1"] = () =>
    json({ detail: { code: "top_five_full", message: "full" } }, 409);
  const onWritten = opener();
  await userEvent.click(screen.getByRole("button", { name: "Yes, a favourite: Game 1" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Your top five is full. Remove one to add another.",
  );
  expect(onWritten).toHaveBeenCalledTimes(1); // The list on screen was stale; read it again.
});

it("with no play history offers search instead of a guess", async () => {
  routes["GET /favourites/search?q=hades"] = () =>
    json({ hits: [{ app_id: 9, name: "Hades", cover_url: "" }] });
  routes["PUT /favourites/declared/top_five/9"] = () =>
    json({ changed: true, consequence: { ...shaping, property: { ...jrpg, kind: "similar" } } });
  opener({ guesses: [], hasHistory: false });
  expect(
    screen.getByText("Hyperion has no play history to guess from yet. Search for a game instead."),
  ).toBeVisible();
  expect(screen.queryByRole("heading", { name: GUESS_HEADING })).toBeNull();
  await userEvent.type(screen.getByRole("searchbox", { name: "Search the catalog" }), "hades");
  await userEvent.click(screen.getByRole("button", { name: "Search" }));
  await userEvent.click(await screen.findByRole("button", { name: "Choose Hades" }));
  await screen.findByRole("status");
  // Nothing was guessed, so nothing is passed.
  expect(sent).toEqual(["GET /favourites/search?q=hades", "PUT /favourites/declared/top_five/9"]);
});

it("offers no guesses once five favourites are declared", () => {
  opener({ favouriteCount: 5 });
  expect(screen.queryByRole("heading", { name: GUESS_HEADING })).toBeNull();
  expect(screen.queryByRole("button", { name: /^Yes, a favourite/ })).toBeNull();
  expect(screen.queryByRole("searchbox")).toBeNull();
});

it("keeps the answer on screen after the guess has left the list and the top five fills", async () => {
  routes["PUT /favourites/declared/top_five/1"] = () =>
    json({
      changed: true,
      consequence: { ...shaping, shapes: false, property: null, reason: "no_anchor" },
    });
  const view = render(
    <FavouritesOpener
      scope={scope}
      guesses={[guess(1)]}
      hasHistory
      favouriteCount={4}
      onWritten={() => {}}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Yes, a favourite: Game 1" }));
  const saved =
    "Saved as a favourite. Hyperion has no tags or description for Game 1 yet, so it can't shape suggestions.";
  expect(await screen.findByRole("status")).toHaveTextContent(saved);
  view.rerender(
    <FavouritesOpener
      scope={scope}
      guesses={[]}
      hasHistory
      favouriteCount={5}
      onWritten={() => {}}
    />,
  );
  expect(screen.getByRole("status")).toHaveTextContent(saved);
  expect(screen.queryByRole("searchbox")).toBeNull();
});

it("drops the answer to a write made under a previous account", async () => {
  let release: (value: Response) => void = () => {};
  routes["PUT /favourites/declared/top_five/1"] = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  const onWritten = opener();
  await userEvent.click(screen.getByRole("button", { name: "Yes, a favourite: Game 1" }));
  await waitFor(() => expect(sent).toContain("PUT /favourites/declared/top_five/1"));
  setAccountSession({ ...scope, epoch: scope.epoch + 1, checking: false });
  release(json({ changed: true, consequence: shaping }));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("status")).toBeNull();
  expect(onWritten).not.toHaveBeenCalled();
});
