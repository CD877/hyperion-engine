"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  TOP_FIVE,
  TOP_FIVE_LIMIT,
  declareFavourite,
  passGuess,
  searchCatalog,
  unpassGuess,
  type GuessEntry,
  type SearchHit,
} from "@/lib/favourites-api";
import {
  CANCEL_SEARCH_LABEL,
  GUESS_HEADING,
  NOT_FOR_ME_ERROR,
  NOT_MINE_LABEL,
  NO_HISTORY_LINE,
  NO_RESULTS_LINE,
  PASS_LINE,
  SEARCH_ERROR,
  SEARCH_HINT,
  SEARCH_INPUT_LABEL,
  SEARCH_LABEL,
  SWAP_LABEL,
  TOP_FIVE_FULL_ERROR,
  UNDO_LABEL,
  WRITE_ERROR,
  YES_LABEL,
  basisLines,
  chooseName,
  consequenceText,
  notMineName,
  savedText,
  swapName,
  yesName,
} from "@/lib/favourites";
import type { WriteKind } from "@/lib/favourites-reads";
import { focusKey, useFocusHandoff } from "@/lib/use-focus-handoff";
import { buttonClass } from "@/components/ui/button";

const button = buttonClass({ variant: "secondary" });
const quiet = buttonClass({ variant: "quiet" });
const MAX_GUESSES = 5;
const MIN_QUERY = 2;

interface Answer {
  text: string;
  undo: number | null;
}

// Guess-and-correct: Hyperion offers a few games from the owner's own history, and every
// answer is a plain write that says what it changed. Nothing here calls a recommendation
// endpoint; the section refreshes the lists through `onWritten`.
export function FavouritesOpener({
  scope,
  guesses,
  hasHistory,
  favouriteCount,
  onWritten,
}: {
  scope: AccountRequestScope;
  guesses: readonly GuessEntry[];
  hasHistory: boolean;
  favouriteCount: number;
  onWritten: (kind: WriteKind) => void;
}) {
  const { accountIncarnation, epoch } = scope;
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [swapping, setSwapping] = useState<GuessEntry | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<readonly SearchHit[] | null>(null);
  const [searchFailed, setSearchFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const alive = useRef(true);
  const lastSearch = useRef(0);
  const root = useRef<HTMLDivElement>(null);
  const onWrittenRef = useRef(onWritten);
  onWrittenRef.current = onWritten;
  // The guess that was answered leaves the list; focus goes to the nearest control that stays,
  // once the guesses have been read again.
  const focus = useFocusHandoff(root, guesses, !busy);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  // Another account must never inherit this account's answer or search.
  useEffect(() => {
    setAnswer(null);
    setSwapping(null);
    setQuery("");
    setHits(null);
    setSearchFailed(false);
    lastSearch.current += 1;
  }, [accountIncarnation, epoch]);

  const full = favouriteCount >= TOP_FIVE_LIMIT;
  const shown = guesses.slice(0, MAX_GUESSES);
  const searching = swapping !== null || shown.length === 0;
  const trimmed = query.trim();

  // Runs one write under the scope it started in. The answer to a write made for another
  // account is ignored without a word.
  async function run(write: (originating: AccountRequestScope) => Promise<void>) {
    if (locked.current) return;
    const originating = Object.freeze({ accountIncarnation, epoch });
    locked.current = true;
    setBusy(true);
    try {
      await write(originating);
    } catch (e) {
      try {
        assertAccountScope(originating);
        if (!alive.current) return;
        const code = e instanceof ApiError ? e.code : undefined;
        if (code === "account_context_changed") return;
        if (code === "top_five_full") {
          setAnswer({ text: TOP_FIVE_FULL_ERROR, undo: null });
          onWrittenRef.current("favourite"); // The list on screen was stale.
        } else if (code === "favourite_not_for_me") {
          setAnswer({ text: NOT_FOR_ME_ERROR, undo: null });
        } else setAnswer({ text: WRITE_ERROR, undo: null });
      } catch {}
    } finally {
      locked.current = false;
      if (alive.current) setBusy(false);
    }
  }

  // Where focus goes when `game` leaves the list: the Yes button of the guess after it, else the
  // one before it, else the search box.
  function around(game: GuessEntry | undefined): string[] {
    const at = game ? shown.findIndex((item) => item.app_id === game.app_id) : -1;
    const after = at >= 0 ? shown[at + 1] : undefined;
    const beforeIt = at > 0 ? shown[at - 1] : undefined;
    return [
      ...(after ? [`yes:${after.app_id}`] : []),
      ...(beforeIt ? [`yes:${beforeIt.app_id}`] : []),
      "search",
    ];
  }

  function declare(target: { app_id: number; name: string }, passing: GuessEntry | null) {
    const held = focus.begin();
    const keys = around(passing ?? shown.find((item) => item.app_id === target.app_id));
    void run(async (originating) => {
      const result = await declareFavourite(TOP_FIVE, target.app_id, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      // The favourite is saved first, so a failed save never silences the guess.
      if (passing) {
        try {
          await passGuess(passing.app_id, originating);
        } catch {}
        assertAccountScope(originating);
        if (!alive.current) return;
      }
      setAnswer({
        text: result.consequence
          ? consequenceText(result.consequence, target.name)
          : savedText(target.name),
        undo: null,
      });
      setSwapping(null);
      setQuery("");
      setHits(null);
      focus.arm(held, keys);
      onWrittenRef.current("favourite");
    });
  }

  function pass(game: GuessEntry) {
    const held = focus.begin();
    const keys = around(game);
    void run(async (originating) => {
      await passGuess(game.app_id, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      setAnswer({ text: PASS_LINE, undo: game.app_id });
      focus.arm(held, keys);
      onWrittenRef.current("pass");
    });
  }

  // The guess that comes back takes its place in the list, so focus goes to its Yes button.
  function undo(appId: number) {
    const held = focus.begin();
    void run(async (originating) => {
      await unpassGuess(appId, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      setAnswer(null);
      focus.arm(held, [`yes:${appId}`, "search"]);
      onWrittenRef.current("pass");
    });
  }

  async function search(event: FormEvent) {
    event.preventDefault();
    if (trimmed.length < MIN_QUERY) return;
    const originating = Object.freeze({ accountIncarnation, epoch });
    const ticket = ++lastSearch.current;
    setSearchFailed(false);
    try {
      const found = await searchCatalog(trimmed, originating);
      assertAccountScope(originating);
      if (!alive.current || ticket !== lastSearch.current) return;
      setHits(found);
    } catch {
      try {
        assertAccountScope(originating);
        if (!alive.current || ticket !== lastSearch.current) return;
        setHits(null);
        setSearchFailed(true);
      } catch {}
    }
  }

  const status = answer && (
    <div
      role="status"
      className="flex flex-wrap items-center gap-3 rounded-lg bg-slate-800/60 px-3 py-2 text-sm text-slate-100"
    >
      <span>{answer.text}</span>
      {answer.undo !== null && (
        <button
          type="button"
          className={button}
          disabled={busy}
          onClick={() => undo(answer.undo as number)}
        >
          {UNDO_LABEL}
        </button>
      )}
    </div>
  );
  if (full) return status || null;

  return (
    <div ref={root} className="space-y-4">
      {status}
      {shown.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-medium text-slate-100">{GUESS_HEADING}</h3>
          <ul className="space-y-3">
            {shown.map((game) => {
              const lines = basisLines(game);
              return (
                <li
                  key={game.app_id}
                  className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-lg bg-slate-900/60 p-3"
                >
                  <div className="min-w-0 space-y-1">
                    <p className="text-sm font-medium text-slate-100">{game.name}</p>
                    {lines.length > 0 && (
                      <ul className="text-xs text-slate-400">
                        {lines.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-1">
                    <button
                      type="button"
                      className={button}
                      disabled={busy}
                      aria-label={yesName(game.name)}
                      {...focusKey(`yes:${game.app_id}`)}
                      onClick={() => declare(game, null)}
                    >
                      {YES_LABEL}
                    </button>
                    <button
                      type="button"
                      className={quiet}
                      disabled={busy}
                      aria-label={notMineName(game.name)}
                      onClick={() => pass(game)}
                    >
                      {NOT_MINE_LABEL}
                    </button>
                    <button
                      type="button"
                      className={quiet}
                      disabled={busy}
                      aria-label={swapName(game.name)}
                      onClick={() => {
                        setSwapping(game);
                        setHits(null);
                        setSearchFailed(false);
                      }}
                    >
                      {SWAP_LABEL}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {shown.length === 0 && !hasHistory && (
        <p className="text-sm text-slate-300">{NO_HISTORY_LINE}</p>
      )}
      {searching && (
        <div className="space-y-3">
          <form onSubmit={(event) => void search(event)} className="flex flex-wrap gap-2">
            <input
              type="search"
              value={query}
              maxLength={100}
              aria-label={SEARCH_INPUT_LABEL}
              {...focusKey("search")}
              aria-describedby="favourites-search-hint"
              onChange={(event) => setQuery(event.target.value)}
              className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
            />
            <button type="submit" className={button} disabled={busy || trimmed.length < MIN_QUERY}>
              {SEARCH_LABEL}
            </button>
            {swapping && (
              <button type="button" className={button} onClick={() => setSwapping(null)}>
                {CANCEL_SEARCH_LABEL}
              </button>
            )}
          </form>
          <p id="favourites-search-hint" className="text-xs text-slate-400">
            {SEARCH_HINT}
          </p>
          {searchFailed && (
            <p role="alert" className="text-sm text-amber-200">
              {SEARCH_ERROR}
            </p>
          )}
          {hits !== null && hits.length === 0 && (
            <p className="text-sm text-slate-300">{NO_RESULTS_LINE}</p>
          )}
          {hits !== null && hits.length > 0 && (
            <ul className="space-y-2">
              {hits.map((hit) => (
                <li key={hit.app_id}>
                  <button
                    type="button"
                    className={button}
                    disabled={busy}
                    aria-label={chooseName(hit.name)}
                    onClick={() => declare(hit, swapping)}
                  >
                    {hit.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
