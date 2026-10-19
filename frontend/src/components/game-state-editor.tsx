"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  assertAccountScope,
  subscribeClientSession,
  type AccountRequestScope,
} from "@/lib/api";
import {
  GAME_STATUSES,
  getGameState,
  updateGameState,
  type GameState,
  type GameStateInput,
} from "@/lib/game-state-api";
const STATUS_LABELS: Record<GameState["status"], string> = {
  unknown: "Not set",
  unplayed: "Haven't played",
  playing: "Playing",
  paused: "Paused",
  completed: "Completed",
  dropped: "Dropped",
  played_elsewhere: "Played elsewhere (another platform)",
};
const control =
  "mt-1 block w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";
const button =
  "rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";
interface Draft {
  input: GameStateInput;
  conflict: boolean;
}
const drafts = new Map<string, Draft>();
subscribeClientSession(() => drafts.clear());
function inputOf(s: GameState): GameStateInput {
  return {
    expected_revision: s.revision,
    status: s.status,
    excluded: s.excluded,
    enjoyment: s.enjoyment,
    platform: s.platform,
    note: s.note,
  };
}
export function GameStateEditor({
  appId,
  scope,
  onSaved,
}: {
  appId: number;
  scope: AccountRequestScope;
  onSaved?: () => void;
}) {
  const { accountIncarnation, epoch } = scope;
  const originating = useMemo(
    () => Object.freeze({ accountIncarnation, epoch }),
    [accountIncarnation, epoch],
  );
  const key = JSON.stringify([scope.accountIncarnation, scope.epoch, appId]);
  const [draft, setDraft] = useState<Draft | null>(() => drafts.get(key) ?? null);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    const abort = new AbortController();
    if (!drafts.has(key))
      void getGameState(appId, originating, abort.signal)
        .then((state) => {
          if (alive.current && !abort.signal.aborted) {
            assertAccountScope(originating);
            const next = { input: inputOf(state), conflict: false };
            drafts.set(key, next);
            setDraft(next);
          }
        })
        .catch(() => {
          if (alive.current && !abort.signal.aborted)
            setError("Could not load game state. Reopen or retry.");
        });
    return () => {
      alive.current = false;
      abort.abort();
    };
  }, [appId, key, originating]);
  function change(patch: Partial<GameStateInput>) {
    if (!draft) return;
    const next = { ...draft, input: { ...draft.input, ...patch } };
    drafts.set(key, next);
    setDraft(next);
    setSaved(false);
  }
  async function load(keep: boolean) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    try {
      const state = await getGameState(appId, originating);
      assertAccountScope(originating);
      const next = {
        input:
          keep && draft ? { ...draft.input, expected_revision: state.revision } : inputOf(state),
        conflict: false,
      };
      drafts.set(key, next);
      setDraft(next);
    } catch {
      try {
        assertAccountScope(originating);
        setError("Could not reload game state. Your draft is retained.");
      } catch {}
    } finally {
      locked.current = false;
      if (alive.current) setBusy(false);
    }
  }
  async function save() {
    if (!draft || draft.conflict || locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    const input = Object.freeze({ ...draft.input });
    try {
      const result = await updateGameState(appId, input, originating);
      assertAccountScope(originating);
      const next = { input: inputOf(result), conflict: false };
      drafts.set(key, next);
      if (alive.current) {
        setDraft(next);
        setSaved(true);
      }
      // A dismissed card can unmount while its correction is still in flight.
      // The surviving owner must still invalidate after this scoped success.
      onSaved?.();
    } catch (e) {
      try {
        assertAccountScope(originating);
        if (e instanceof ApiError && e.code === "revision_conflict") {
          const next = { input, conflict: true };
          drafts.set(key, next);
          if (alive.current) setDraft(next);
        } else if (alive.current)
          setError(
            "Could not confirm this correction. Your draft is retained; retry with the same revision.",
          );
      } catch {}
    } finally {
      locked.current = false;
      if (alive.current) setBusy(false);
    }
  }
  if (!draft)
    return (
      <div>
        {error && <p role="alert">{error}</p>}
        <button type="button" disabled={busy} onClick={() => void load(false)}>
          {busy ? "Loading correction…" : "Load game correction"}
        </button>
      </div>
    );
  return (
    <div className="space-y-3 text-sm text-slate-300">
      <p className="max-w-prose text-xs text-slate-500">
        Your corrections sit alongside your connected gaming history; they don’t change it. Paused
        or dropped doesn’t mean disliked. Excluding only stops future suggestions. “Not for me” also
        stops this game counting as a positive signal.
      </p>
      <label className="block">
        Game status
        <select
          className={control}
          disabled={busy}
          value={draft.input.status}
          onChange={(e) => change({ status: e.target.value as GameState["status"] })}
        >
          {GAME_STATUSES.map((v) => (
            <option key={v} value={v}>
              {STATUS_LABELS[v]}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        Enjoyment report
        <select
          className={control}
          disabled={busy}
          value={draft.input.enjoyment ?? ""}
          onChange={(e) =>
            change({ enjoyment: (e.target.value || null) as GameState["enjoyment"] })
          }
        >
          <option value="">No report</option>
          <option value="enjoyed">Enjoyed</option>
          <option value="not_for_me">Not for me</option>
        </select>
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="h-4 w-4 accent-indigo-500"
          disabled={busy}
          checked={draft.input.excluded}
          onChange={(e) => change({ excluded: e.target.checked })}
        />
        Exclude from future suggestions
      </label>
      <label className="block">
        Platform (optional)
        <input
          className={control}
          disabled={busy}
          maxLength={40}
          value={draft.input.platform ?? ""}
          onChange={(e) => change({ platform: e.target.value || null })}
        />
      </label>
      <label className="block">
        Correction note
        <textarea
          className={control}
          rows={2}
          disabled={busy}
          maxLength={500}
          value={draft.input.note ?? ""}
          onChange={(e) => change({ note: e.target.value || null })}
        />
      </label>
      {draft.conflict && (
        <div role="alert" className="space-y-2 text-amber-200">
          <p>
            This game changed in another view. Your draft is retained. Reload the current revision,
            review your draft, then explicitly save to reapply.
          </p>
          <button
            type="button"
            className={`${button} mr-2`}
            disabled={busy}
            onClick={() => void load(true)}
          >
            Reload revision, keep draft
          </button>
          <button type="button" className={button} disabled={busy} onClick={() => void load(false)}>
            Discard draft and reload
          </button>
        </div>
      )}
      <button
        type="button"
        className={button}
        disabled={busy || draft.conflict}
        onClick={() => void save()}
      >
        Save game correction
      </button>
      {error && <p role="alert">{error}</p>}
      {saved && (
        <p role="status" className="text-emerald-300">
          Correction saved. Your recorded playtime wasn’t changed.
        </p>
      )}
    </div>
  );
}
