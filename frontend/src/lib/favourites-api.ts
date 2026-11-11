import { jsonRequest, type AccountRequestScope } from "./api";

// Declared favourites: the owner's own words about what shaped them. Every response is
// checked here, strictly, so a malformed body never reaches the page as a claim.

export const TOP_FIVE = "top_five";
export const TOP_FIVE_LIMIT = 5;
export const SHELF_KEYS = [
  "made_me_a_gamer",
  "first_time_again",
  "comfort",
  "story",
  "world",
  "hidden_gem",
  "took_over",
  "proudest",
  "soundtrack",
  "changed_games",
] as const;
export type ShelfKey = (typeof SHELF_KEYS)[number];
export type PromptKey = typeof TOP_FIVE | ShelfKey;
const PROMPT_KEYS: readonly string[] = [TOP_FIVE, ...SHELF_KEYS];

export const GUESS_BASES = ["enjoyed", "reported_completed", "completion_record", "hours"] as const;
export type GuessBasis = (typeof GUESS_BASES)[number];

export type FavouriteReason = "no_anchor" | "not_for_me";
export interface FavouriteProperty {
  kind: "facet" | "tag" | "similar";
  key: string;
  label: string;
  facet_id: string | null;
}
export interface Consequence {
  shapes: boolean;
  property: FavouriteProperty | null;
  catalog_count: number | null;
  library_count: number | null;
  already: boolean;
  still_elsewhere: boolean;
  reason: FavouriteReason | null;
}
export interface FavouriteEntry {
  app_id: number;
  name: string;
  cover_url: string;
  prompt_keys: PromptKey[];
  shapes: boolean;
  reason: FavouriteReason | null;
  property: FavouriteProperty | null;
}
export interface GuessEntry {
  app_id: number;
  name: string;
  cover_url: string;
  hours_total: number | null;
  basis: GuessBasis[];
}
export interface Guesses {
  guesses: GuessEntry[];
  has_history: boolean;
}
export interface SearchHit {
  app_id: number;
  name: string;
  cover_url: string;
}
export interface Written {
  changed: boolean;
  consequence: Consequence | null;
}
/** A finished shelf: its prompt and the one game that answers it. */
export interface ShelfAnswer {
  prompt_key: ShelfKey;
  app_id: number;
  name: string;
}
/** A chip on an open shelf: a guess, plus whether a duel nominated it (ticket 3). */
export interface ShelfSuggestion extends GuessEntry {
  nominated: boolean;
}
export interface ShelfDose {
  prompt_key: ShelfKey;
  suggestions: ShelfSuggestion[];
}
export interface Shelves {
  answered: ShelfAnswer[];
  skipped: ShelfKey[];
  /** The next open shelves, at most three. There is deliberately no count of the rest. */
  dose: ShelfDose[];
}

/** Two of the person's own favourites to weigh against each other, always `low < high`. */
export interface DuelPair {
  low: number;
  high: number;
  low_name: string;
  high_name: string;
}
export interface DuelGame {
  app_id: number;
  name: string;
}
/** A game the person chose over at least two others: offered a place on a shelf. */
export interface DuelNomination extends DuelGame {
  over: DuelGame[];
}
export interface Duels {
  pairs: DuelPair[];
  nominations: DuelNomination[];
}
export const DUEL_CHOICES = ["low", "high", "neither"] as const;
export type DuelChoice = (typeof DUEL_CHOICES)[number];

const MAX_ID = 2147483647;
const MAX_QUERY = 100;
const MIN_QUERY = 2;
const MALFORMED = "The favourites answer was not in the expected form.";

const bad = (): never => {
  throw new Error(MALFORMED);
};
const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : bad();
const validId = (value: unknown): value is number =>
  typeof value === "number" &&
  Number.isSafeInteger(value) &&
  value !== 0 &&
  Math.abs(value) <= MAX_ID;
const count = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
const text = (value: unknown): string => (typeof value === "string" ? value : bad());
const flag = (value: unknown): boolean => (typeof value === "boolean" ? value : bad());
const list = (value: unknown): unknown[] => (Array.isArray(value) ? value : bad());
const reason = (value: unknown): FavouriteReason | null =>
  value === null || value === "no_anchor" || value === "not_for_me" ? value : bad();

function property(value: unknown): FavouriteProperty | null {
  if (value === null) return null;
  const p = record(value);
  if (p.kind !== "facet" && p.kind !== "tag" && p.kind !== "similar") bad();
  if (p.facet_id !== null && typeof p.facet_id !== "string") bad();
  return {
    kind: p.kind as FavouriteProperty["kind"],
    key: text(p.key),
    label: text(p.label),
    facet_id: p.facet_id as string | null,
  };
}

function consequence(value: unknown): Consequence | null {
  if (value === null) return null;
  const c = record(value);
  const optionalCount = (n: unknown) => (n === null ? null : count(n) ? n : bad());
  return {
    shapes: flag(c.shapes),
    property: property(c.property),
    catalog_count: optionalCount(c.catalog_count),
    library_count: optionalCount(c.library_count),
    already: flag(c.already),
    still_elsewhere: flag(c.still_elsewhere),
    reason: reason(c.reason),
  };
}

function written(value: unknown): Written {
  const w = record(value);
  return { changed: flag(w.changed), consequence: consequence(w.consequence) };
}

function entry(value: unknown): FavouriteEntry {
  const e = record(value);
  if (!validId(e.app_id)) bad();
  const keys = list(e.prompt_keys);
  if (!keys.every((key) => typeof key === "string" && PROMPT_KEYS.includes(key))) bad();
  return {
    app_id: e.app_id as number,
    name: text(e.name),
    cover_url: text(e.cover_url),
    prompt_keys: keys as PromptKey[],
    shapes: flag(e.shapes),
    reason: reason(e.reason),
    property: property(e.property),
  };
}

function guess(value: unknown): GuessEntry {
  const g = record(value);
  if (!validId(g.app_id)) bad();
  if (g.hours_total !== null && !(typeof g.hours_total === "number" && g.hours_total >= 0)) bad();
  const basis = list(g.basis);
  if (!basis.every((b) => (GUESS_BASES as readonly unknown[]).includes(b))) bad();
  return {
    app_id: g.app_id as number,
    name: text(g.name),
    cover_url: text(g.cover_url),
    hours_total: g.hours_total as number | null,
    basis: basis as GuessBasis[],
  };
}

const SHELF_LIST: readonly string[] = SHELF_KEYS;
// The top five is never a shelf, so a response that names it as one is malformed.
const shelfOf = (value: unknown): ShelfKey =>
  typeof value === "string" && SHELF_LIST.includes(value) ? (value as ShelfKey) : bad();

function suggestion(value: unknown): ShelfSuggestion {
  const s = record(value);
  return { ...guess(s), nominated: flag(s.nominated) };
}

function shelves(value: unknown): Shelves {
  const body = record(value);
  return {
    answered: list(body.answered).map((item) => {
      const a = record(item);
      if (!validId(a.app_id)) bad();
      return { prompt_key: shelfOf(a.prompt_key), app_id: a.app_id as number, name: text(a.name) };
    }),
    skipped: list(body.skipped).map(shelfOf),
    dose: list(body.dose).map((item) => {
      const d = record(item);
      return {
        prompt_key: shelfOf(d.prompt_key),
        suggestions: list(d.suggestions).map(suggestion),
      };
    }),
  };
}

function duelGame(value: unknown): DuelGame {
  const g = record(value);
  if (!validId(g.app_id)) bad();
  return { app_id: g.app_id as number, name: text(g.name) };
}

function duelPair(value: unknown): DuelPair {
  const p = record(value);
  if (!validId(p.low) || !validId(p.high) || p.low >= p.high) bad();
  return {
    low: p.low as number,
    high: p.high as number,
    low_name: text(p.low_name),
    high_name: text(p.high_name),
  };
}

function duelNomination(value: unknown): DuelNomination {
  const n = record(value);
  return { ...duelGame(n), over: list(n.over).map(duelGame) };
}

function duels(value: unknown): Duels {
  const body = record(value);
  return {
    pairs: list(body.pairs).map(duelPair),
    nominations: list(body.nominations).map(duelNomination),
  };
}

function hit(value: unknown): SearchHit {
  const h = record(value);
  if (!validId(h.app_id)) bad();
  return { app_id: h.app_id as number, name: text(h.name), cover_url: text(h.cover_url) };
}

function gameId(appId: unknown): number {
  if (!validId(appId)) throw new Error("Invalid game ID");
  return appId;
}
function promptKey(key: unknown): PromptKey {
  if (typeof key !== "string" || !PROMPT_KEYS.includes(key)) throw new Error("Unknown prompt");
  return key as PromptKey;
}
function shelfKey(key: unknown): ShelfKey {
  if (typeof key !== "string" || !SHELF_LIST.includes(key)) throw new Error("Unknown shelf");
  return key as ShelfKey;
}

export async function getFavourites(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<FavouriteEntry[]> {
  const body = record(await jsonRequest<unknown>("/favourites", { signal }, scope));
  return list(body.favourites).map(entry);
}

export async function getGuesses(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Guesses> {
  const body = record(await jsonRequest<unknown>("/favourites/guesses", { signal }, scope));
  return { guesses: list(body.guesses).map(guess), has_history: flag(body.has_history) };
}

export async function getShelves(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Shelves> {
  return shelves(await jsonRequest<unknown>("/favourites/shelves", { signal }, scope));
}

export async function getDuels(scope: AccountRequestScope, signal?: AbortSignal): Promise<Duels> {
  return duels(await jsonRequest<unknown>("/favourites/duels", { signal }, scope));
}

export async function searchCatalog(
  query: string,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<SearchHit[]> {
  const q = typeof query === "string" ? query.trim() : "";
  if (q.length < MIN_QUERY || q.length > MAX_QUERY) throw new Error("Type at least two letters.");
  const search = new URLSearchParams({ q });
  const body = record(
    await jsonRequest<unknown>(`/favourites/search?${search.toString()}`, { signal }, scope),
  );
  return list(body.hits).map(hit);
}

async function write(
  method: "PUT" | "DELETE",
  path: string,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  return written(await jsonRequest<unknown>(path, { method, signal }, scope));
}

export async function declareFavourite(
  key: PromptKey,
  appId: number,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  return write("PUT", `/favourites/declared/${promptKey(key)}/${gameId(appId)}`, scope, signal);
}

export async function removeFavourite(
  key: PromptKey,
  appId: number,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  return write("DELETE", `/favourites/declared/${promptKey(key)}/${gameId(appId)}`, scope, signal);
}

/** Hide a shelf. Only the ten shelves can be skipped, never the top five. */
export async function skipShelf(
  key: ShelfKey,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  return write("PUT", `/favourites/shelf-skips/${shelfKey(key)}`, scope, signal);
}

export async function unskipShelf(
  key: ShelfKey,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  return write("DELETE", `/favourites/shelf-skips/${shelfKey(key)}`, scope, signal);
}

/**
 * Say which of two favourites meant more: the lower ID, the higher ID, or neither. The pair is
 * always sent in ascending order, as the server stores it. A duel is the person's own word; it
 * reorders their list and nominates games for shelves and never reaches a suggestion.
 */
export async function answerDuel(
  low: number,
  high: number,
  choice: DuelChoice,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  const lower = gameId(low);
  const higher = gameId(high);
  if (lower >= higher) throw new Error("A pair is sent in ascending order");
  if (!(DUEL_CHOICES as readonly unknown[]).includes(choice)) throw new Error("Unknown choice");
  return written(
    await jsonRequest<unknown>(
      `/favourites/duels/${lower}/${higher}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ choice }),
        signal,
      },
      scope,
    ),
  );
}

export async function passGuess(
  appId: number,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  return write("PUT", `/favourites/passes/${gameId(appId)}`, scope, signal);
}

export async function unpassGuess(
  appId: number,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Written> {
  return write("DELETE", `/favourites/passes/${gameId(appId)}`, scope, signal);
}
