import { beforeEach, expect, it, vi } from "vitest";
import { invalidateClientSession, setAccountSession } from "./api";
import {
  declareFavourite,
  getFavourites,
  getGuesses,
  passGuess,
  removeFavourite,
  searchCatalog,
  unpassGuess,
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
