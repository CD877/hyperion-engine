"use client";
import { useEffect, useId, useRef, useState } from "react";
import { ApiError, assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  answerDuel,
  declareFavourite,
  type DuelChoice,
  type DuelNomination,
  type DuelPair,
  type Duels,
  type ShelfKey,
} from "@/lib/favourites-api";
import {
  CANT_CHOOSE_LABEL,
  CHOOSE_SHELF_LABEL,
  DUELS_HEADING,
  DUELS_MORE_LABEL,
  DUEL_KEPT_TEXT,
  DUEL_OR_LABEL,
  DUEL_SKIP_LABEL,
  NOT_FOR_ME_ERROR,
  NOT_NOW_LABEL,
  PROMPTS,
  WRITE_ERROR,
  consequenceText,
  duelPairName,
  nominationText,
  savedText,
} from "@/lib/favourites";
import type { WriteKind } from "@/lib/favourites-reads";

const button =
  "rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";
// The two games are the choice, so they are the louder buttons, equal in width and allowed to wrap
// a long title inside themselves. Can't choose and Skip for now are the quieter ones below.
const choiceButton =
  "w-full min-w-0 break-words rounded-lg border border-indigo-500/50 px-3 py-2 text-sm text-indigo-200 hover:bg-indigo-500/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";
const DOSE = 3;

/** What the section is told when an answer was saved: the pair and the choice, nothing else. */
export interface DuelAnswerInfo {
  low: number;
  high: number;
  choice: DuelChoice;
}

/** What the section found when it read the free lists again after an answer. */
export interface DuelEffect {
  /** The person's own list shows a different order. */
  reordered: boolean;
  nominations: DuelNomination[];
}

// What this visit has shown and settled. It is never stored: a new visit starts clean, so a pair
// that was skipped for now can come back, and "Not now" lasts only as long as the page.
interface Visit {
  owner: string;
  /** The pairs on offer, as keys. Null until the first pairs arrive. */
  dose: string[] | null;
  /** Every pair offered so far this visit. */
  seen: string[];
  /** Pairs answered or skipped this visit. */
  done: string[];
  /** For a game whose card was dismissed: how many games it had been chosen over. */
  hidden: Record<number, number>;
  /** The game whose shelves are open. */
  choosing: number | null;
}

const fresh = (owner: string): Visit => ({
  owner,
  dose: null,
  seen: [],
  done: [],
  hidden: {},
  choosing: null,
});
const keyOf = (pair: DuelPair) => `${pair.low}:${pair.high}`;

/** The same games chosen over the same number of others: the answer added nothing to ask about. */
export function sameNominations(before: DuelNomination[], after: DuelNomination[]): boolean {
  return (
    before.length === after.length &&
    before.every(
      (item, index) =>
        item.app_id === after[index].app_id && item.over.length === after[index].over.length,
    )
  );
}

// This or that: two of the person's own favourites to weigh against each other, three pairs at
// a time. An answer is a plain write; the section then reads the free lists again and says what
// changed. Nothing here calls a recommendation endpoint, and nothing says how many pairs there
// are or how many are left: "Three more" appears only when more were fetched.
export function FavouritesDuels({
  scope,
  duels,
  openShelves,
  onAnswered,
  onWritten,
}: {
  scope: AccountRequestScope;
  duels: Duels;
  /** The shelves a nominated game can be put on. */
  openShelves: readonly ShelfKey[];
  /** Reads the free lists again after a saved answer. Null when that read failed. */
  onAnswered: (answer: DuelAnswerInfo) => Promise<DuelEffect | null>;
  onWritten: (kind: WriteKind) => void;
}) {
  const { accountIncarnation, epoch } = scope;
  const owner = `${accountIncarnation}:${epoch}`;
  const cardId = useId();
  const [visit, setVisit] = useState(() => fresh(owner));
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const alive = useRef(true);
  const duelsRef = useRef(duels);
  duelsRef.current = duels;
  const onAnsweredRef = useRef(onAnswered);
  onAnsweredRef.current = onAnswered;
  const onWrittenRef = useRef(onWritten);
  onWrittenRef.current = onWritten;
  // Keep an unmounted component from setting state.
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  // Another account must never inherit this account's visit.
  let current = visit;
  if (current.owner !== owner) {
    current = fresh(owner);
    setVisit(current);
    setNote(null);
  }
  // The first pairs to arrive are the first dose. Once offered they stay, whatever the read
  // does under them.
  const { pairs, nominations } = duels;
  if (current.dose === null && pairs.length > 0) {
    const first = pairs.slice(0, DOSE).map(keyOf);
    current = { ...current, dose: first, seen: first };
    setVisit(current);
  }

  let dose = current.dose ?? [];
  let onShow = pairs.filter((p) => dose.includes(keyOf(p)) && !current.done.includes(keyOf(p)));
  // A pair on offer can leave the read without the person touching it (a favourite was removed,
  // so every pair that named it is gone). When that empties the dose, the next pairs are offered
  // at once: "Three more" is for a dose the person settled themselves.
  if (
    current.dose !== null &&
    onShow.length === 0 &&
    dose.some((k) => !current.done.includes(k) && !pairs.some((p) => keyOf(p) === k))
  ) {
    const next = pairs
      .filter((p) => !current.seen.includes(keyOf(p)))
      .slice(0, DOSE)
      .map(keyOf);
    if (next.length > 0) {
      current = { ...current, dose: next, seen: [...current.seen, ...next] };
      setVisit(current);
      dose = next;
      onShow = pairs.filter((p) => next.includes(keyOf(p)));
    }
  }
  const unseen = pairs.filter((p) => !current.seen.includes(keyOf(p)));
  const asking = onShow.length > 0;
  const canMore = current.dose !== null && !asking && unseen.length > 0;
  const card =
    openShelves.length > 0
      ? nominations.find((n) => n.over.length > (current.hidden[n.app_id] ?? 0))
      : undefined;

  // Runs one write under the scope it started in. The answer to a write made for another
  // account is ignored without a word.
  async function run(write: (originating: AccountRequestScope) => Promise<void>) {
    if (locked.current) return;
    const originating = Object.freeze({ accountIncarnation, epoch });
    locked.current = true;
    setBusy(true);
    setNote(null);
    try {
      await write(originating);
    } catch (e) {
      try {
        assertAccountScope(originating);
        if (!alive.current) return;
        const code = e instanceof ApiError ? e.code : undefined;
        if (code === "account_context_changed") return;
        setNote(code === "favourite_not_for_me" ? NOT_FOR_ME_ERROR : WRITE_ERROR);
      } catch {}
    } finally {
      locked.current = false;
      if (alive.current) setBusy(false);
    }
  }

  function settle(pair: DuelPair) {
    setVisit((v) => (v.owner === owner ? { ...v, done: [...v.done, keyOf(pair)] } : v));
  }

  function skip(pair: DuelPair) {
    setNote(null);
    settle(pair);
  }

  function more() {
    setNote(null);
    setVisit((v) => {
      if (v.owner !== owner) return v;
      const next = duelsRef.current.pairs
        .filter((p) => !v.seen.includes(keyOf(p)))
        .slice(0, DOSE)
        .map(keyOf);
      return next.length === 0 ? v : { ...v, dose: next, seen: [...v.seen, ...next] };
    });
  }

  function choose(pair: DuelPair, choice: DuelChoice) {
    void run(async (originating) => {
      const before = duelsRef.current.nominations;
      await answerDuel(pair.low, pair.high, choice, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      settle(pair);
      const effect = await onAnsweredRef.current({ low: pair.low, high: pair.high, choice });
      assertAccountScope(originating);
      if (!alive.current) return;
      // The list or the card is the news when either changed; a pair that changed neither is
      // said to be kept. A failed refresh claims nothing.
      if (effect !== null && !effect.reordered && sameNominations(before, effect.nominations))
        setNote(DUEL_KEPT_TEXT);
    });
  }

  function dismiss(nomination: DuelNomination) {
    setNote(null);
    setVisit((v) =>
      v.owner === owner
        ? {
            ...v,
            choosing: null,
            hidden: { ...v.hidden, [nomination.app_id]: nomination.over.length },
          }
        : v,
    );
  }

  function putOnShelf(nomination: DuelNomination, shelf: ShelfKey) {
    void run(async (originating) => {
      const result = await declareFavourite(shelf, nomination.app_id, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      setNote(
        result.consequence
          ? consequenceText(result.consequence, nomination.name)
          : savedText(nomination.name),
      );
      setVisit((v) =>
        v.owner === owner
          ? {
              ...v,
              choosing: null,
              hidden: { ...v.hidden, [nomination.app_id]: nomination.over.length },
            }
          : v,
      );
      onWrittenRef.current("shelf");
    });
  }

  if (!asking && !canMore && !card && !note) return null;

  return (
    <div className="space-y-3">
      {(asking || canMore) && (
        <h3 className="text-sm font-medium text-slate-100">{DUELS_HEADING}</h3>
      )}
      {onShow.map((pair) => (
        <div
          key={keyOf(pair)}
          role="group"
          aria-label={duelPairName(pair.low_name, pair.high_name)}
          className="space-y-3 rounded-lg bg-slate-900/60 p-3"
        >
          <div className="grid grid-cols-1 items-center gap-2 sm:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
            <button
              type="button"
              className={choiceButton}
              disabled={busy}
              onClick={() => choose(pair, "low")}
            >
              {pair.low_name}
            </button>
            <span aria-hidden="true" className="text-center text-xs text-slate-400">
              {DUEL_OR_LABEL}
            </span>
            <button
              type="button"
              className={choiceButton}
              disabled={busy}
              onClick={() => choose(pair, "high")}
            >
              {pair.high_name}
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className={button}
              disabled={busy}
              onClick={() => choose(pair, "neither")}
            >
              {CANT_CHOOSE_LABEL}
            </button>
            <button type="button" className={button} disabled={busy} onClick={() => skip(pair)}>
              {DUEL_SKIP_LABEL}
            </button>
          </div>
        </div>
      ))}
      {canMore && (
        <button type="button" className={button} disabled={busy} onClick={more}>
          {DUELS_MORE_LABEL}
        </button>
      )}
      {card && (
        <div
          role="group"
          aria-labelledby={cardId}
          className="space-y-3 rounded-lg bg-slate-900/60 p-3"
        >
          <p id={cardId} className="text-sm text-slate-100">
            {nominationText(
              card.name,
              card.over.map((game) => game.name),
            )}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            {current.choosing === card.app_id ? (
              openShelves.map((shelf) => (
                <button
                  key={shelf}
                  type="button"
                  className={button}
                  disabled={busy}
                  onClick={() => putOnShelf(card, shelf)}
                >
                  {PROMPTS[shelf]}
                </button>
              ))
            ) : (
              <button
                type="button"
                className={button}
                disabled={busy}
                onClick={() =>
                  setVisit((v) => (v.owner === owner ? { ...v, choosing: card.app_id } : v))
                }
              >
                {CHOOSE_SHELF_LABEL}
              </button>
            )}
            <button type="button" className={button} disabled={busy} onClick={() => dismiss(card)}>
              {NOT_NOW_LABEL}
            </button>
          </div>
        </div>
      )}
      {note && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-lg bg-slate-800/60 px-3 py-2 text-sm text-slate-100"
        >
          <span>{note}</span>
        </div>
      )}
    </div>
  );
}
