"use client";
import { useEffect, useState } from "react";
import { useAccountScope } from "./account-shell";
import { GameStateEditor } from "./game-state-editor";
import { fetchExclusionEntries, type ExclusionEntry } from "@/lib/game-state-api";
const buttonClass =
  "rounded-md border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-950";
export function ExclusionsList() {
  const view = useAccountScope();
  const [items, setItems] = useState<ExclusionEntry[] | null>(null);
  const [error, setError] = useState(false);
  const [revision, reload] = useState(0);
  const [open, setOpen] = useState<number | null>(null);
  useEffect(() => {
    if (view.checking || !view.accountIncarnation) return;
    const scope = Object.freeze({ accountIncarnation: view.accountIncarnation, epoch: view.epoch });
    const abort = new AbortController();
    setError(false);
    void fetchExclusionEntries(scope, abort.signal)
      .then((entries) => {
        if (!abort.signal.aborted) setItems(entries);
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(true);
      });
    return () => abort.abort();
  }, [view.accountIncarnation, view.epoch, view.checking, revision]);
  if (view.checking || !view.accountIncarnation) return null;
  const scope = Object.freeze({ accountIncarnation: view.accountIncarnation, epoch: view.epoch });
  return (
    <section
      aria-labelledby="exclusions-title"
      className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:p-6"
    >
      <h2 id="exclusions-title" className="text-xl font-semibold text-slate-100">
        Excluded games
      </h2>
      <p className="max-w-[70ch] text-sm text-slate-400">
        Games you&rsquo;ve asked Hyperion not to suggest. Changing these doesn&rsquo;t alter your
        recorded playtime or past reports.
      </p>
      {error && (
        <div role="alert" className="flex flex-wrap items-center gap-3 text-sm text-rose-200">
          <span>Could not load your excluded games.</span>
          <button type="button" className={buttonClass} onClick={() => reload((v) => v + 1)}>
            Retry exclusions
          </button>
        </div>
      )}
      {!items && !error && (
        <p role="status" className="text-sm text-slate-400">
          Loading exclusions…
        </p>
      )}
      {items?.length === 0 && (
        <p className="text-sm text-slate-400">No games are explicitly excluded.</p>
      )}
      {items && items.length > 0 && (
        <ul className="space-y-2">
          {items.map((item) => {
            const name = item.name ?? "Unnamed game";
            return (
              <li className="space-y-2 rounded-xl border border-slate-800 p-3" key={item.app_id}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-slate-200">{name}</p>
                  <button
                    type="button"
                    aria-expanded={open === item.app_id}
                    className={buttonClass}
                    onClick={() => setOpen(open === item.app_id ? null : item.app_id)}
                  >
                    Review correction for {name}
                  </button>
                </div>
                {open === item.app_id && (
                  <GameStateEditor
                    appId={item.app_id}
                    scope={scope}
                    onSaved={() => {
                      reload((v) => v + 1);
                    }}
                  />
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
