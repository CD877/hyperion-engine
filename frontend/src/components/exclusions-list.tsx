"use client";
import { useEffect, useState } from "react";
import { useAccountScope } from "./account-shell";
import { GameStateEditor } from "./game-state-editor";
import { fetchExclusionEntries, type ExclusionEntry } from "@/lib/game-state-api";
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
    <div className="space-y-3 rounded-2xl bg-slate-900/60 p-5">
      <h3 className="text-sm font-semibold text-indigo-300">Excluded games</h3>
      <p className="text-xs text-slate-400">
        Exclusion, played elsewhere and “Not for me” are separate corrections. Editing these reports
        does not change imported playtime or historical suggestions.
      </p>
      {error && (
        <p role="alert">
          Could not load exclusions.{" "}
          <button type="button" onClick={() => reload((v) => v + 1)}>
            Retry exclusions
          </button>
        </p>
      )}
      {!items && !error && <p>Loading exclusions…</p>}
      {items?.length === 0 && (
        <p className="text-xs text-slate-400">No games are explicitly excluded.</p>
      )}
      <ul>
        {items?.map((item) => (
          <li className="my-2 rounded border border-slate-800 p-3" key={item.app_id}>
            <p>{item.name ?? `App ${item.app_id}`}</p>
            <button
              type="button"
              onClick={() => setOpen(open === item.app_id ? null : item.app_id)}
            >
              Review correction for {item.name ?? item.app_id}
            </button>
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
        ))}
      </ul>
    </div>
  );
}
