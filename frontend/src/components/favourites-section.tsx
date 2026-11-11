"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActionableError } from "@/components/actionable-error";
import {
  FavouritesDuels,
  sameNominations,
  type DuelAnswerInfo,
  type DuelEffect,
} from "@/components/favourites-duels";
import { FavouritesOpener } from "@/components/favourites-opener";
import { FavouritesShelves } from "@/components/favourites-shelves";
import { assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  TOP_FIVE,
  getDuels,
  getFavourites,
  getGuesses,
  getShelves,
  removeFavourite,
  type Duels,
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
  movedUpText,
  removeName,
  removedText,
  shortConsequence,
} from "@/lib/favourites";
import {
  AFTER_PAIR_ANSWER,
  ALL_LISTS,
  CHANGES,
  type ListName,
  type WriteKind,
} from "@/lib/favourites-reads";
import { SECTION_HEADING_ID, focusKey, useFocusHandoff } from "@/lib/use-focus-handoff";

const button =
  "rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";
// How long a favourite that moved up stays marked.
const MOVED_MS = 2500;

interface Lists {
  favourites: FavouriteEntry[];
  guesses: GuessEntry[];
  hasHistory: boolean;
  shelves: Shelves;
  duels: Duels;
}

interface Loaded extends Lists {
  key: string;
}

/** Reads the named lists, and only those: every read counts against the same per-minute allowance. */
async function readLists(
  names: readonly ListName[],
  originating: AccountRequestScope,
): Promise<Partial<Lists>> {
  const want = (name: ListName) => names.includes(name);
  const [favourites, guesses, shelves, duels] = await Promise.all([
    want("favourites") ? getFavourites(originating) : undefined,
    want("guesses") ? getGuesses(originating) : undefined,
    want("shelves") ? getShelves(originating) : undefined,
    want("duels") ? getDuels(originating) : undefined,
  ]);
  return {
    ...(favourites && { favourites }),
    ...(guesses && { guesses: guesses.guesses, hasHistory: guesses.has_history }),
    ...(shelves && { shelves }),
    ...(duels && { duels }),
  };
}

/** What is on screen after a read: the lists read, laid over the ones kept when some were left out. */
function assemble(kept: Loaded | null, read: Partial<Lists>, key: string): Loaded {
  // Without a kept set every list was read, so none is missing.
  return kept ? { ...kept, ...read } : ({ ...read, key } as Loaded);
}

/** The top-five favourite that rose furthest between two reads of the list, if the order changed. */
function movedUp(before: FavouriteEntry[], after: FavouriteEntry[]): number | null {
  const ids = (list: FavouriteEntry[]) =>
    list.filter((f) => f.prompt_keys.includes(TOP_FIVE)).map((f) => f.app_id);
  const nowIds = ids(after);
  const oldIds = ids(before).filter((id) => nowIds.includes(id));
  const newIds = nowIds.filter((id) => oldIds.includes(id));
  let best: number | null = null;
  let bestRise = 0;
  newIds.forEach((id, index) => {
    const rise = oldIds.indexOf(id) - index;
    if (rise > bestRise) {
      best = id;
      bestRise = rise;
    }
  });
  return best;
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
  const [moved, setMoved] = useState<{ key: string; appId: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const alive = useRef(true);
  const ticket = useRef(0);
  // Reads on their way, and whether the last one failed: a partial read is only safe when the lists
  // on screen are known to be current, so with either of these in play every list is read again.
  const pending = useRef(0);
  const failedRef = useRef(false);
  const loadedRef = useRef<Loaded | null>(null);
  loadedRef.current = loaded;
  const sectionRef = useRef<HTMLElement>(null);
  // A removed favourite leaves the list; focus goes to the next one's Remove button, else the
  // heading, once the lists have been read again.
  const focus = useFocusHandoff(sectionRef, loaded?.favourites, !busy);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  // A favourite that moved up is marked for a moment, then left alone.
  useEffect(() => {
    if (!moved) return;
    const timer = window.setTimeout(() => setMoved(null), MOVED_MS);
    return () => window.clearTimeout(timer);
  }, [moved]);

  // The lists on screen when a read may leave some of them out: they belong to this account, no
  // other read is on its way (its result would be discarded, and so would what it changed) and
  // the last read did not fail. Otherwise null, and every list is read.
  const settled = useCallback((): Loaded | null => {
    const shown = loadedRef.current;
    return shown && shown.key === scopeKey && pending.current === 0 && !failedRef.current
      ? shown
      : null;
  }, [scopeKey]);

  // One read of the lists a saved answer can have changed (all four when no kind is given, when
  // another read is still on its way or after a failed read). A response for another account, or
  // one overtaken by a newer read, is ignored.
  const load = useCallback(
    async (kind?: WriteKind) => {
      const originating = Object.freeze({ accountIncarnation, epoch });
      const mine = ++ticket.current;
      const kept = kind ? settled() : null;
      pending.current += 1;
      try {
        const read = await readLists(kept && kind ? CHANGES[kind] : ALL_LISTS, originating);
        assertAccountScope(originating);
        if (!alive.current || mine !== ticket.current) return;
        const next = assemble(kept, read, scopeKey);
        loadedRef.current = next;
        setLoaded(next);
        failedRef.current = false;
        setFailedKey(null);
      } catch {
        try {
          assertAccountScope(originating);
          if (!alive.current || mine !== ticket.current) return;
          failedRef.current = true;
          setFailedKey(scopeKey);
        } catch {}
      } finally {
        pending.current -= 1;
      }
    },
    [accountIncarnation, epoch, scopeKey, settled],
  );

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
    const held = focus.begin();
    const at = topFive.findIndex((item) => item.app_id === entry.app_id);
    const after = at >= 0 ? topFive[at + 1] : undefined;
    const beforeIt = at > 0 ? topFive[at - 1] : undefined;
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
      focus.arm(held, [after && `remove:${after.app_id}`, beforeIt && `remove:${beforeIt.app_id}`]);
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

  function written(kind: WriteKind) {
    setNote(null);
    void load(kind);
  }

  // After a saved duel answer: read the person's list (its order) and the pairs with their
  // nominations, then the shelves only when the nominations changed, since a shelf's chips follow
  // them and nothing else an answer touches. Then say whether the list moved. No run starts and
  // no quota is spent. A failed read claims nothing.
  async function answered(_answer: DuelAnswerInfo): Promise<DuelEffect | null> {
    const originating = Object.freeze({ accountIncarnation, epoch });
    const mine = ++ticket.current;
    const shown = loadedRef.current;
    const before = shown && shown.key === scopeKey ? shown : null;
    const kept = settled();
    pending.current += 1;
    try {
      let read = await readLists(kept ? AFTER_PAIR_ANSWER : ALL_LISTS, originating);
      assertAccountScope(originating);
      if (!alive.current || mine !== ticket.current) return null;
      if (kept && read.duels && !sameNominations(kept.duels.nominations, read.duels.nominations)) {
        read = { ...read, ...(await readLists(["shelves"], originating)) };
        assertAccountScope(originating);
        if (!alive.current || mine !== ticket.current) return null;
      }
      const next = assemble(kept, read, scopeKey);
      const risen = before ? movedUp(before.favourites, next.favourites) : null;
      loadedRef.current = next;
      setLoaded(next);
      setNote(null);
      failedRef.current = false;
      setFailedKey(null);
      setMoved(risen === null ? null : { key: scopeKey, appId: risen });
      return { reordered: risen !== null, nominations: next.duels.nominations };
    } catch {
      try {
        assertAccountScope(originating);
        if (!alive.current || mine !== ticket.current) return null;
        failedRef.current = true;
        setFailedKey(scopeKey);
      } catch {}
      return null;
    } finally {
      pending.current -= 1;
    }
  }

  const current = loaded && loaded.key === scopeKey ? loaded : null;
  const failed = failedKey === scopeKey;
  const topFive = current ? current.favourites.filter((f) => f.prompt_keys.includes(TOP_FIVE)) : [];
  const shownNote = note && note.key === scopeKey ? note.text : null;
  const movedEntry =
    moved && moved.key === scopeKey ? topFive.find((f) => f.app_id === moved.appId) : undefined;

  return (
    <section
      ref={sectionRef}
      aria-labelledby={SECTION_HEADING_ID}
      className="space-y-4 rounded-2xl bg-slate-900/70 p-4 text-sm text-slate-200 ring-1 ring-slate-800"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2
          id={SECTION_HEADING_ID}
          tabIndex={-1}
          className="rounded text-base font-semibold text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
        >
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
                    data-moved={entry.app_id === movedEntry?.app_id ? "true" : undefined}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-900/60 p-3 ${
                      entry.app_id === movedEntry?.app_id ? "ring-2 ring-indigo-400" : ""
                    }`}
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
                      {...focusKey(`remove:${entry.app_id}`)}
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
          {movedEntry && (
            <div role="status" className="sr-only">
              {movedUpText(movedEntry.name)}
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
          {current && current.favourites.length > 0 && (
            <FavouritesDuels
              key={`${scopeKey}:duels`}
              scope={scope}
              duels={current.duels}
              openShelves={current.shelves.dose.map((shelf) => shelf.prompt_key)}
              onAnswered={answered}
              onWritten={written}
            />
          )}
        </>
      )}
    </section>
  );
}
