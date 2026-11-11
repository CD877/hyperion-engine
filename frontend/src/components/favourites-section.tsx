"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActionableError } from "@/components/actionable-error";
import { FavouritesOpener } from "@/components/favourites-opener";
import { FavouritesShelves } from "@/components/favourites-shelves";
import { assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  TOP_FIVE,
  getFavourites,
  getGuesses,
  getShelves,
  removeFavourite,
  type FavouriteEntry,
  type GuessEntry,
  type Shelves,
} from "@/lib/favourites-api";
import {
  LOAD_ERROR,
  NEXT_REPORT_LINE,
  NOT_NOW_LABEL,
  OPEN_LABEL,
  OWN_WORDS_LINE,
  SECTION_HEADING,
  WRITE_ERROR,
  consequenceText,
  removeName,
  removedText,
  shortConsequence,
} from "@/lib/favourites";

const button =
  "rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";

interface Loaded {
  key: string;
  favourites: FavouriteEntry[];
  guesses: GuessEntry[];
  hasHistory: boolean;
  shelves: Shelves;
}

const storageKey = (accountIncarnation: string) =>
  `hyperion.favourites.collapsed.${accountIncarnation}`;

function readCollapsed(accountIncarnation: string): boolean {
  try {
    return window.localStorage.getItem(storageKey(accountIncarnation)) === "1";
  } catch {
    return false;
  }
}

function writeCollapsed(accountIncarnation: string, collapsed: boolean) {
  try {
    if (collapsed) window.localStorage.setItem(storageKey(accountIncarnation), "1");
    else window.localStorage.removeItem(storageKey(accountIncarnation));
  } catch {}
}

// The owner's declared favourites: what they say shaped them, what each one changes about
// the suggestions, and a few guesses from their own history to confirm or correct. The page
// only reads and writes through /favourites; the next Decision Report picks the changes up.
export function FavouritesSection({ scope }: { scope: AccountRequestScope }) {
  const { accountIncarnation, epoch } = scope;
  const scopeKey = `${accountIncarnation}:${epoch}`;
  const [pref, setPref] = useState(() => ({
    id: accountIncarnation,
    collapsed: readCollapsed(accountIncarnation),
  }));
  if (pref.id !== accountIncarnation)
    setPref({ id: accountIncarnation, collapsed: readCollapsed(accountIncarnation) });
  const collapsed = pref.collapsed;
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [failedKey, setFailedKey] = useState<string | null>(null);
  const [note, setNote] = useState<{ key: string; text: string } | null>(null);
  const [removals, setRemovals] = useState(0);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const alive = useRef(true);
  const ticket = useRef(0);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  // One read of each list. A response for another account, or one overtaken by a newer
  // read, is ignored.
  const load = useCallback(async () => {
    const originating = Object.freeze({ accountIncarnation, epoch });
    const mine = ++ticket.current;
    try {
      const [favourites, guesses, shelves] = await Promise.all([
        getFavourites(originating),
        getGuesses(originating),
        getShelves(originating),
      ]);
      assertAccountScope(originating);
      if (!alive.current || mine !== ticket.current) return;
      setLoaded({
        key: `${accountIncarnation}:${epoch}`,
        favourites,
        guesses: guesses.guesses,
        hasHistory: guesses.has_history,
        shelves,
      });
      setFailedKey(null);
    } catch {
      try {
        assertAccountScope(originating);
        if (!alive.current || mine !== ticket.current) return;
        setFailedKey(`${accountIncarnation}:${epoch}`);
      } catch {}
    }
  }, [accountIncarnation, epoch]);

  useEffect(() => {
    if (!collapsed) void load();
    else ticket.current += 1;
  }, [collapsed, load]);

  function toggle() {
    const next = !collapsed;
    writeCollapsed(accountIncarnation, next);
    setPref({ id: accountIncarnation, collapsed: next });
  }

  async function remove(entry: FavouriteEntry) {
    if (locked.current) return;
    const originating = Object.freeze({ accountIncarnation, epoch });
    locked.current = true;
    setBusy(true);
    try {
      const result = await removeFavourite(TOP_FIVE, entry.app_id, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      setNote({
        key: scopeKey,
        text: result.consequence
          ? consequenceText(result.consequence, entry.name)
          : removedText(entry.name),
      });
      setRemovals((n) => n + 1); // The opener starts clean so only one answer shows.
      void load();
    } catch {
      try {
        assertAccountScope(originating);
        if (!alive.current) return;
        setNote({ key: scopeKey, text: WRITE_ERROR });
      } catch {}
    } finally {
      locked.current = false;
      if (alive.current) setBusy(false);
    }
  }

  function written() {
    setNote(null);
    void load();
  }

  const current = loaded && loaded.key === scopeKey ? loaded : null;
  const failed = failedKey === scopeKey;
  const topFive = current ? current.favourites.filter((f) => f.prompt_keys.includes(TOP_FIVE)) : [];
  const shownNote = note && note.key === scopeKey ? note.text : null;

  return (
    <section
      aria-labelledby="favourites-heading"
      className="space-y-4 rounded-2xl bg-slate-900/70 p-4 text-sm text-slate-200 ring-1 ring-slate-800"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="favourites-heading" className="text-base font-semibold text-slate-100">
          {SECTION_HEADING}
        </h2>
        <button type="button" className={button} onClick={toggle}>
          {collapsed ? OPEN_LABEL : NOT_NOW_LABEL}
        </button>
      </div>
      {!collapsed && (
        <>
          <p className="text-slate-300">{OWN_WORDS_LINE}</p>
          {failed && <ActionableError message={LOAD_ERROR} onRetry={() => void load()} />}
          {topFive.length > 0 && (
            <div className="space-y-3">
              <ul className="space-y-2">
                {topFive.map((entry) => (
                  <li
                    key={entry.app_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-900/60 p-3"
                  >
                    <div>
                      <p className="font-medium text-slate-100">{entry.name}</p>
                      <p className="text-xs text-slate-400">{shortConsequence(entry)}</p>
                    </div>
                    <button
                      type="button"
                      className={button}
                      disabled={busy}
                      aria-label={removeName(entry.name)}
                      onClick={() => void remove(entry)}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
              <p className="text-slate-300">{NEXT_REPORT_LINE}</p>
            </div>
          )}
          {shownNote && (
            <div role="status" className="rounded-lg bg-slate-800/60 px-3 py-2 text-slate-100">
              {shownNote}
            </div>
          )}
          {current && (
            <FavouritesOpener
              key={`${scopeKey}:${removals}`}
              scope={scope}
              guesses={current.guesses}
              hasHistory={current.hasHistory}
              favouriteCount={topFive.length}
              onWritten={written}
            />
          )}
          {current && current.favourites.length > 0 && (
            <FavouritesShelves
              key={scopeKey}
              scope={scope}
              shelves={current.shelves}
              onWritten={written}
            />
          )}
        </>
      )}
    </section>
  );
}
