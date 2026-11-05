"use client";
import { useEffect, useRef, useState } from "react";
import { ApiError, assertAccountScope, type AccountRequestScope } from "@/lib/api";
import { updateGameState } from "@/lib/game-state-api";
import type { QuickCheckItem } from "@/lib/decision-api";
import {
  NOT_FOR_ME_CONFIRMATION,
  QUICK_CHECK_ANSWERS,
  playedFor,
  type QuickCheckAnswerId,
} from "@/lib/quick-check";

const button =
  "rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";

// Questions are fixed for the visit: refreshing the report after the last answer must not
// bring a second set. A game that has meanwhile become one of the report's picks is hidden,
// so the page never asks whether a game is for you beside "play this next".
export function QuickCheckCard({
  items,
  picked,
  scope,
  onClosed,
}: {
  items: readonly QuickCheckItem[];
  picked: ReadonlySet<number>;
  scope: AccountRequestScope;
  onClosed: () => void;
}) {
  const { accountIncarnation, epoch } = scope;
  const [asked, setAsked] = useState<readonly QuickCheckItem[]>([]);
  const [closed, setClosed] = useState<ReadonlySet<number>>(new Set());
  const [confirmed, setConfirmed] = useState<ReadonlySet<number>>(new Set());
  const [busy, setBusy] = useState<number | null>(null);
  const [failed, setFailed] = useState<number | null>(null);
  const locked = useRef(false);
  const refreshed = useRef(false);
  const alive = useRef(true);
  const onClosedRef = useRef(onClosed);
  onClosedRef.current = onClosed;
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  // Another account must never inherit this account's questions.
  useEffect(() => {
    setAsked([]);
    setClosed(new Set());
    setConfirmed(new Set());
    setFailed(null);
    refreshed.current = false;
  }, [accountIncarnation, epoch]);
  if (asked.length === 0 && items.length > 0) setAsked(items);
  const open = asked.filter((i) => !closed.has(i.app_id) && !picked.has(i.app_id));
  useEffect(() => {
    // The refresh follows the answers once, when the last question closes.
    if (asked.length > 0 && closed.size > 0 && open.length === 0 && !refreshed.current) {
      refreshed.current = true;
      onClosedRef.current();
    }
  });
  async function answer(item: QuickCheckItem, id: QuickCheckAnswerId) {
    if (locked.current) return;
    const chosen = QUICK_CHECK_ANSWERS.find((a) => a.id === id)!;
    const originating = Object.freeze({ accountIncarnation, epoch });
    locked.current = true;
    setBusy(item.app_id);
    setFailed(null);
    try {
      await updateGameState(item.app_id, { expected_revision: 0, ...chosen.state }, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      setClosed((previous) => new Set(previous).add(item.app_id));
      if (id === "not_for_me") setConfirmed((previous) => new Set(previous).add(item.app_id));
    } catch (e) {
      try {
        assertAccountScope(originating);
        if (!alive.current) return;
        // A saved row already exists (another tab answered): nothing to overwrite or ask.
        if (e instanceof ApiError && e.code === "revision_conflict")
          setClosed((previous) => new Set(previous).add(item.app_id));
        else setFailed(item.app_id);
      } catch {}
    } finally {
      locked.current = false;
      if (alive.current) setBusy(null);
    }
  }
  const thanks = asked.filter((i) => confirmed.has(i.app_id));
  if (open.length === 0 && thanks.length === 0) return null;
  return (
    <section
      aria-label="Quick check"
      className="space-y-4 rounded-2xl bg-slate-900/70 p-4 text-sm text-slate-200 ring-1 ring-slate-800"
    >
      <h2 className="text-sm font-medium text-slate-100">Quick check</h2>
      {open.map((item) => (
        <div key={item.app_id} className="space-y-2" data-quick-check-app={item.app_id}>
          <p>
            You&apos;ve played {item.name} for {playedFor(item.hours)}. How would you describe it?
          </p>
          <div className="flex flex-wrap gap-2">
            {QUICK_CHECK_ANSWERS.map((a) => (
              <button
                key={a.id}
                type="button"
                className={button}
                disabled={busy !== null}
                aria-label={`${a.label}: ${item.name}`}
                onClick={() => void answer(item, a.id)}
              >
                {a.label}
              </button>
            ))}
          </div>
          {failed === item.app_id && (
            <p role="alert" className="text-amber-200">
              Could not save that answer. Try again.
            </p>
          )}
        </div>
      ))}
      {thanks.map((item) => (
        <p key={item.app_id} role="status" className="text-emerald-300">
          {NOT_FOR_ME_CONFIRMATION}
        </p>
      ))}
    </section>
  );
}
