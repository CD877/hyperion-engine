"use client";

import { useCallback, useEffect, useState } from "react";

import {
  ApiError,
  type Exclusion,
  listExclusions,
  removeExclusion,
} from "@/lib/api";

/**
 * Compact read/manage view of the user's cross-platform exclusions.
 *
 * Sits below the DNA card on /dna. Intentionally minimal: shows the games
 * the user has marked as played-elsewhere, with one-click removal. Adding
 * exclusions happens from the recommendation card (per-pick action) — this
 * view is for review + undo, not for catalog browsing.
 */
export function ExclusionsList() {
  const [items, setItems] = useState<Exclusion[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [removing, setRemoving] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setErrorStatus(null);
    try {
      const res = await listExclusions();
      setItems(res.exclusions);
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.message);
        setErrorStatus(e.status);
      } else if (e instanceof Error) {
        setError(e.message);
      } else {
        setError("Couldn't load exclusions.");
      }
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleRemove(app_id: number) {
    if (removing !== null) return;
    setRemoving(app_id);
    try {
      await removeExclusion(app_id);
      setItems((prev) => (prev ?? []).filter((x) => x.app_id !== app_id));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't remove");
    } finally {
      setRemoving(null);
    }
  }

  if (errorStatus === 401 || errorStatus === 403) {
    return null; // logged-out path; the DNA card surfaces the auth prompt
  }

  return (
    <div className="w-full max-w-sm space-y-3 rounded-2xl bg-slate-900/60 p-5 ring-1 ring-inset ring-slate-800">
      <div className="flex items-baseline justify-between">
        <h3 className="text-[10px] font-semibold uppercase tracking-widest text-indigo-400">
          Played elsewhere
        </h3>
        {items && items.length > 0 && (
          <span className="text-[10px] tabular-nums text-slate-500">
            {items.length}
          </span>
        )}
      </div>

      {error && <p className="text-xs text-rose-300">{error}</p>}

      {!error && items === null && (
        <p className="text-xs text-slate-500">Loading…</p>
      )}

      {!error && items?.length === 0 && (
        <p className="text-xs leading-relaxed text-slate-500">
          Nothing here yet. Mark recommendations as &ldquo;played
          elsewhere&rdquo; from the picks page and they&rsquo;ll show up here
          — and stop being recommended.
        </p>
      )}

      {items && items.length > 0 && (
        <ul className="space-y-1.5">
          {items.map((it) => (
            <li
              key={it.app_id}
              className="flex items-center justify-between gap-3 rounded-md bg-slate-800/40 px-2.5 py-1.5 text-xs"
            >
              <div className="min-w-0 flex-1">
                <p className="truncate text-slate-200">
                  {it.name ?? `app ${it.app_id}`}
                </p>
                {it.platform && (
                  <p className="text-[10px] text-slate-500">{it.platform}</p>
                )}
              </div>
              <button
                onClick={() => handleRemove(it.app_id)}
                disabled={removing === it.app_id}
                className="rounded px-1.5 py-0.5 text-[10px] font-medium text-slate-400 ring-1 ring-inset ring-slate-700 transition hover:text-rose-300 hover:ring-rose-500/30 disabled:opacity-50"
              >
                {removing === it.app_id ? "…" : "Undo"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
