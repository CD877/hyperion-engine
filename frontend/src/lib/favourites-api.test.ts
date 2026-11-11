import { beforeEach, expect, it, vi } from "vitest";
import { invalidateClientSession, setAccountSession } from "./api";
import {
  answerDuel,
  declareFavourite,
  getDuels,
  getFavourites,
  getGuesses,
  getShelves,
  passGuess,
  removeFavourite,
  searchCatalog,
  skipShelf,
  unpassGuess,
  unskipShelf,
} from "./favourites-api";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 96 };
const response = (x: unknown, status = 200) => new Response(JSON.stringify(x), { status });
const consequence = {
  shapes: true,
  property: { kind: "facet", key: "jrpg", label: "jrpg", facet_id: "jrpg" },
  catalog_count: 3,
  library_count: null,
  already: false,
  still_elsewhere: false,
  reason: null,
};
const entry = {
  app_id: 8,
  name: "Persona 5",
  cover_url: "https://cdn.example/8.jpg",
  prompt_keys: ["top_five", "story"],
  shapes: true,
  reason: null,
  property: consequence.property,
};

beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
});

function serve(routes: Record<string, unknown>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    if (url.pathname === "/api/csrf") return response({ token: "t" });
    const key = `${init?.method ?? "GET"} ${url.pathname}${url.search}`;
    if (!(key in routes)) throw new Error(`Unexpected request ${key}`);
    return response(routes[key]);
  });
}

it("reads the list, the guesses and a search with the incarnation header", async () => {
  const fetcher = serve({
    "GET /favourites": {
      favourites: [
        entry,
        { ...entry, app_id: -7, property: null, shapes: false, reason: "no_anchor" },
      ],
    },
    "GET /favourites/guesses": {
      guesses: [
        { app_id: 1, name: "A", cover_url: "", hours_total: 12.5, basis: ["enjoyed", "hours"] },
        { app_id: 2, name: "B", cover_url: "", hours_total: null, basis: ["completion_record"] },
      ],
      has_history: true,
    },
    "GET /favourites/search?q=final+fantasy%3A+%26": {
      hits: [{ app_id: 3, name: "Final Fantasy: &", cover_url: "" }],
    },
  });
  expect((await getFavourites(scope)).map((f) => f.app_id)).toEqual([8, -7]);
  expect((await getGuesses(scope)).guesses.map((g) => g.app_id)).toEqual([1, 2]);
  expect((await searchCatalog("final fantasy: &", scope)).map((h) => h.app_id)).toEqual([3]);
  for (const call of fetcher.mock.calls.filter((c) => !String(c[0]).endsWith("/api/csrf")))
    expect(new Headers(call[1]?.headers).get("X-Account-Incarnation")).toBe(
      scope.accountIncarnation,
    );
});

it("sends CSRF and the incarnation on every write and returns the consequence", async () => {
  const fetcher = serve({
    "PUT /favourites/declared/top_five/8": { changed: true, consequence },
    "DELETE /favourites/declared/top_five/8": { changed: true, consequence: null },
    "PUT /favourites/declared/story/-7": { changed: false, consequence },
    "PUT /favourites/passes/8": { changed: true, consequence: null },
    "DELETE /favourites/passes/8": { changed: false, consequence: null },
  });
  expect(await declareFavourite("top_five", 8, scope)).toEqual({ changed: true, consequence });
  expect(await removeFavourite("top_five", 8, scope)).toEqual({ changed: true, consequence: null });
  expect((await declareFavourite("story", -7, scope)).changed).toBe(false);
  expect((await passGuess(8, scope)).consequence).toBeNull();
  expect((await unpassGuess(8, scope)).changed).toBe(false);
  const writes = fetcher.mock.calls.filter((c) => !["GET", undefined].includes(c[1]?.method));
  expect(writes).toHaveLength(5);
  for (const call of writes) {
    const headers = new Headers(call[1]?.headers);
    expect(headers.get("X-CSRF-Token")).toBe("t");
    expect(headers.get("X-Account-Incarnation")).toBe(scope.accountIncarnation);
  }
});

it("refuses an unknown prompt key or a malformed app id before any request", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  await expect(declareFavourite("../x" as never, 8, scope)).rejects.toThrow();
  await expect(removeFavourite("not_a_prompt" as never, 8, scope)).rejects.toThrow();
  for (const bad of [0, 1.5, Number.NaN, 2147483648, -2147483648, "8" as never])
    await expect(declareFavourite("top_five", bad, scope)).rejects.toThrow();
  await expect(passGuess(0, scope)).rejects.toThrow();
  await expect(unpassGuess(1.5, scope)).rejects.toThrow();
  expect(fetcher).not.toHaveBeenCalled();
});

it("refuses a query that is too short to search", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  await expect(searchCatalog(" a ", scope)).rejects.toThrow();
  expect(fetcher).not.toHaveBeenCalled();
});

it("rejects a malformed response", async () => {
  serve({
    "GET /favourites": { favourites: [{ ...entry, app_id: 0 }] },
    "GET /favourites/guesses": { guesses: [], has_history: "yes" },
    "PUT /favourites/declared/top_five/8": {
      changed: true,
      consequence: { ...consequence, reason: "because" },
    },
    "PUT /favourites/passes/8": { changed: "yes", consequence: null },
    "GET /favourites/search?q=abc": { hits: [{ app_id: 1.5, name: "x", cover_url: "" }] },
  });
  await expect(getFavourites(scope)).rejects.toThrow();
  await expect(getGuesses(scope)).rejects.toThrow();
  await expect(declareFavourite("top_five", 8, scope)).rejects.toThrow();
  await expect(passGuess(8, scope)).rejects.toThrow();
  await expect(searchCatalog("abc", scope)).rejects.toThrow();
});

it("rejects a list entry with an unknown prompt key, kind or basis", async () => {
  serve({
    "GET /favourites": { favourites: [{ ...entry, prompt_keys: ["top_five", "nope"] }] },
    "GET /favourites/guesses": {
      guesses: [{ app_id: 1, name: "A", cover_url: "", hours_total: null, basis: ["hunch"] }],
      has_history: true,
    },
  });
  await expect(getFavourites(scope)).rejects.toThrow();
  await expect(getGuesses(scope)).rejects.toThrow();
});

it("refuses a request from a replaced account before sending it", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  setAccountSession({ ...scope, epoch: 97, checking: false });
  await expect(getFavourites(scope)).rejects.toMatchObject({ code: "account_context_changed" });
  await expect(declareFavourite("top_five", 8, scope)).rejects.toMatchObject({
    code: "account_context_changed",
  });
  expect(fetcher).not.toHaveBeenCalled();
});

const suggestion = {
  app_id: 4,
  name: "Hades",
  cover_url: "",
  hours_total: 31.5,
  basis: ["enjoyed", "hours"],
  nominated: false,
};
const shelves = {
  answered: [{ prompt_key: "story", app_id: 8, name: "Persona 5" }],
  skipped: ["comfort"],
  dose: [
    { prompt_key: "made_me_a_gamer", suggestions: [suggestion, { ...suggestion, app_id: -5 }] },
    { prompt_key: "first_time_again", suggestions: [] },
  ],
};

it("reads the shelves with the incarnation header", async () => {
  const fetcher = serve({ "GET /favourites/shelves": shelves });
  const read = await getShelves(scope);
  expect(read.answered).toEqual([{ prompt_key: "story", app_id: 8, name: "Persona 5" }]);
  expect(read.skipped).toEqual(["comfort"]);
  expect(read.dose.map((d) => d.prompt_key)).toEqual(["made_me_a_gamer", "first_time_again"]);
  expect(read.dose[0].suggestions.map((s) => s.app_id)).toEqual([4, -5]);
  expect(read.dose[0].suggestions[0]).toMatchObject({ hours_total: 31.5, nominated: false });
  const calls = fetcher.mock.calls.filter((c) => !String(c[0]).endsWith("/api/csrf"));
  expect(calls).toHaveLength(1);
  expect(new Headers(calls[0][1]?.headers).get("X-Account-Incarnation")).toBe(
    scope.accountIncarnation,
  );
});

it("sends CSRF and the incarnation on a shelf skip and its undo", async () => {
  const fetcher = serve({
    "PUT /favourites/shelf-skips/story": { changed: true, consequence: null },
    "DELETE /favourites/shelf-skips/story": { changed: false, consequence: null },
  });
  expect(await skipShelf("story", scope)).toEqual({ changed: true, consequence: null });
  expect((await unskipShelf("story", scope)).changed).toBe(false);
  const writes = fetcher.mock.calls.filter((c) => !["GET", undefined].includes(c[1]?.method));
  expect(writes).toHaveLength(2);
  for (const call of writes) {
    const headers = new Headers(call[1]?.headers);
    expect(headers.get("X-CSRF-Token")).toBe("t");
    expect(headers.get("X-Account-Incarnation")).toBe(scope.accountIncarnation);
  }
});

it("never skips the top five or an unknown key", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  for (const key of ["top_five", "not_a_shelf", "../x", ""]) {
    await expect(skipShelf(key as never, scope)).rejects.toThrow();
    await expect(unskipShelf(key as never, scope)).rejects.toThrow();
  }
  expect(fetcher).not.toHaveBeenCalled();
});

it("rejects a malformed shelves response", async () => {
  const bad = (patch: Record<string, unknown>) => ({ ...shelves, ...patch });
  const cases: Record<string, unknown>[] = [
    bad({ answered: [{ prompt_key: "top_five", app_id: 8, name: "P" }] }),
    bad({ answered: [{ prompt_key: "story", app_id: 0, name: "P" }] }),
    bad({ answered: [{ prompt_key: "story", app_id: 8 }] }),
    bad({ skipped: ["top_five"] }),
    bad({ skipped: "comfort" }),
    bad({ dose: [{ prompt_key: "nope", suggestions: [] }] }),
    bad({ dose: [{ prompt_key: "story", suggestions: [{ ...suggestion, basis: ["hunch"] }] }] }),
    bad({ dose: [{ prompt_key: "story", suggestions: [{ ...suggestion, nominated: "yes" }] }] }),
    bad({ dose: [{ prompt_key: "story", suggestions: [{ ...suggestion, hours_total: -1 }] }] }),
    bad({ dose: [{ prompt_key: "story" }] }),
    { skipped: [], dose: [] },
  ];
  for (const body of cases) {
    serve({ "GET /favourites/shelves": body });
    await expect(getShelves(scope), JSON.stringify(body)).rejects.toThrow();
    vi.restoreAllMocks();
  }
});

it("refuses to read the shelves for a replaced account before sending", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  setAccountSession({ ...scope, epoch: 97, checking: false });
  await expect(getShelves(scope)).rejects.toMatchObject({ code: "account_context_changed" });
  await expect(skipShelf("story", scope)).rejects.toMatchObject({
    code: "account_context_changed",
  });
  expect(fetcher).not.toHaveBeenCalled();
});

const duels = {
  pairs: [
    { low: 1, high: 2, low_name: "A", high_name: "B" },
    { low: -5, high: 3, low_name: "E", high_name: "C" },
  ],
  nominations: [
    {
      app_id: 3,
      name: "C",
      over: [
        { app_id: 1, name: "A" },
        { app_id: 2, name: "B" },
      ],
    },
  ],
};

it("reads the this-or-that pairs and nominations with the incarnation header", async () => {
  const fetcher = serve({ "GET /favourites/duels": duels });
  const read = await getDuels(scope);
  expect(read.pairs).toEqual(duels.pairs);
  expect(read.nominations).toEqual(duels.nominations);
  const calls = fetcher.mock.calls.filter((c) => !String(c[0]).endsWith("/api/csrf"));
  expect(calls).toHaveLength(1);
  expect(new Headers(calls[0][1]?.headers).get("X-Account-Incarnation")).toBe(
    scope.accountIncarnation,
  );
});

it("sends a duel answer as JSON with CSRF and the incarnation", async () => {
  const fetcher = serve({
    "PUT /favourites/duels/1/2": { changed: true, consequence: null },
    "PUT /favourites/duels/-5/3": { changed: false, consequence: null },
  });
  expect(await answerDuel(1, 2, "high", scope)).toEqual({ changed: true, consequence: null });
  expect((await answerDuel(-5, 3, "neither", scope)).changed).toBe(false);
  const writes = fetcher.mock.calls.filter((c) => c[1]?.method === "PUT");
  expect(writes.map((c) => c[1]?.body)).toEqual([
    JSON.stringify({ choice: "high" }),
    JSON.stringify({ choice: "neither" }),
  ]);
  for (const call of writes) {
    const headers = new Headers(call[1]?.headers);
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("X-CSRF-Token")).toBe("t");
    expect(headers.get("X-Account-Incarnation")).toBe(scope.accountIncarnation);
  }
});

it("never sends a pair that is out of order, has a bad ID or names no choice", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  const calls: [unknown, unknown, unknown][] = [
    [2, 1, "low"],
    [2, 2, "low"],
    [0, 1, "low"],
    [1, 2.5, "low"],
    [1, 2147483648, "low"],
    ["1", 2, "low"],
    [1, 2, "both"],
    [1, 2, ""],
    [1, 2, undefined],
  ];
  for (const [low, high, choice] of calls) {
    await expect(
      answerDuel(low as never, high as never, choice as never, scope),
      JSON.stringify([low, high, choice]),
    ).rejects.toThrow();
  }
  expect(fetcher).not.toHaveBeenCalled();
});

it("rejects a malformed duels response", async () => {
  const pair = duels.pairs[0];
  const nomination = duels.nominations[0];
  const bad = (patch: Record<string, unknown>) => ({ ...duels, ...patch });
  const cases: Record<string, unknown>[] = [
    bad({ pairs: [{ ...pair, low: 0 }] }),
    bad({ pairs: [{ ...pair, high: "2" }] }),
    bad({ pairs: [{ ...pair, low: 2, high: 1 }] }),
    bad({ pairs: [{ ...pair, high: pair.low }] }),
    bad({ pairs: [{ ...pair, low_name: 4 }] }),
    bad({ pairs: [{ low: 1, high: 2, low_name: "A" }] }),
    bad({ pairs: "none" }),
    bad({ nominations: [{ ...nomination, app_id: 0 }] }),
    bad({ nominations: [{ ...nomination, name: null }] }),
    bad({ nominations: [{ ...nomination, over: [{ app_id: 1 }] }] }),
    bad({ nominations: [{ ...nomination, over: [{ app_id: 0, name: "A" }] }] }),
    bad({ nominations: [{ ...nomination, over: "A" }] }),
    { pairs: [] },
    { nominations: [] },
  ];
  for (const body of cases) {
    serve({ "GET /favourites/duels": body });
    await expect(getDuels(scope), JSON.stringify(body)).rejects.toThrow();
    vi.restoreAllMocks();
  }
});

it("refuses to read or answer duels for a replaced account before sending", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  setAccountSession({ ...scope, epoch: 98, checking: false });
  await expect(getDuels(scope)).rejects.toMatchObject({ code: "account_context_changed" });
  await expect(answerDuel(1, 2, "low", scope)).rejects.toMatchObject({
    code: "account_context_changed",
  });
  expect(fetcher).not.toHaveBeenCalled();
});
