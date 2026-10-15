"use client";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  FACETS,
  fetchPreferences,
  updatePreferences,
  type Preferences,
  type PreferencesInput,
} from "@/lib/preferences-api";
import { useAccountScope } from "./account-shell";
import { ActionableError } from "./actionable-error";
const weightLabel = (value: number | undefined) =>
  value === undefined
    ? "No override"
    : `${value < 1 ? "Prefer less" : value > 1 ? "Prefer more" : "Explicit neutral"} (${value})`;
const timezoneLabel = (value: string | null) => value ?? "Not confirmed";
function changes(old: Preferences, next: Preferences): string[] {
  const result: string[] = [];
  for (const key of new Set([
    ...Object.keys(old.facet_weights),
    ...Object.keys(next.facet_weights),
  ])) {
    if (old.facet_weights[key] !== next.facet_weights[key])
      result.push(
        `${FACETS[key as keyof typeof FACETS] ?? key}: ${weightLabel(old.facet_weights[key])} → ${weightLabel(next.facet_weights[key])}`,
      );
  }
  if (old.timezone !== next.timezone)
    result.push(`Timezone: ${timezoneLabel(old.timezone)} → ${timezoneLabel(next.timezone)}`);
  if (old.typical_available_minutes !== next.typical_available_minutes)
    result.push(
      `Declared time: ${old.typical_available_minutes ?? "Not declared"} → ${next.typical_available_minutes ?? "Not declared"}`,
    );
  return result;
}
export function PreferenceEditor({
  initial,
  onSaved,
  onPersisted,
}: {
  initial: Preferences;
  onSaved?: (revision: number) => void;
  onPersisted?: (preferences: Preferences) => void;
}) {
  const account = useAccountScope();
  const scope = useMemo(
    () =>
      account.accountIncarnation
        ? { accountIncarnation: account.accountIncarnation, epoch: account.epoch }
        : null,
    [account.accountIncarnation, account.epoch],
  );
  if (!scope) return null;
  return (
    <Editor
      key={`${scope.accountIncarnation}:${scope.epoch}`}
      initial={initial}
      scope={scope}
      checking={account.checking}
      onSaved={onSaved}
      onPersisted={onPersisted}
    />
  );
}
function Editor({
  initial,
  scope,
  checking,
  onSaved,
  onPersisted,
}: {
  initial: Preferences;
  scope: AccountRequestScope;
  checking: boolean;
  onSaved?: (revision: number) => void;
  onPersisted?: (preferences: Preferences) => void;
}) {
  const [base, setBase] = useState(initial);
  const [weights, setWeights] = useState(() => ({ ...initial.facet_weights }));
  const [timezone, setTimezone] = useState(initial.timezone ?? "");
  const [minutes, setMinutes] = useState<Preferences["typical_available_minutes"]>(
    initial.typical_available_minutes,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [latest, setLatest] = useState<Preferences | null>(null);
  const inFlight = useRef(false);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  function current() {
    if (!alive.current) return false;
    try {
      assertAccountScope(scope);
      return true;
    } catch {
      return false;
    }
  }
  function replaceDraft(next: Preferences) {
    setWeights({ ...next.facet_weights });
    setTimezone(next.timezone ?? "");
    setMinutes(next.typical_available_minutes);
  }
  async function readLatest() {
    if (!current()) return;
    try {
      const next = await fetchPreferences(scope);
      if (current()) setLatest(next);
    } catch {
      if (current())
        setError(
          "Your preferences changed. Review your retained draft; we could not load the latest saved values. Try loading them again.",
        );
    }
  }
  async function save() {
    if (checking || inFlight.current || conflict || !current()) return;
    const input: PreferencesInput = {
      expected_revision: base.revision,
      facet_weights: { ...weights },
      timezone: timezone.trim() || null,
      typical_available_minutes: minutes,
    };
    inFlight.current = true;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const next = await updatePreferences(input, scope);
      if (!current()) return;
      setBase(next);
      replaceDraft(next);
      setSaved(true);
      onPersisted?.(next);
      onSaved?.(next.revision);
    } catch (failure) {
      if (!current()) return;
      if (
        failure instanceof ApiError &&
        failure.status === 409 &&
        failure.code !== "account_context_changed"
      ) {
        setConflict(true);
        setLatest(null);
        setError(
          "Your preferences changed elsewhere. Review the latest saved values and your retained draft before reapplying or reloading.",
        );
        await readLatest();
      } else if (failure instanceof Error && !(failure instanceof ApiError)) {
        setError(
          "We could not save your corrections. Check your timezone is a valid IANA name, such as Europe/London or UTC, and try again; your draft is retained.",
        );
      } else
        setError(
          "We could not save your corrections. Check your connection and try again; your draft is retained.",
        );
    } finally {
      if (alive.current) {
        inFlight.current = false;
        setBusy(false);
      }
    }
  }
  const unknown = Object.keys(weights).filter((k) => !Object.hasOwn(FACETS, k));
  return (
    <section
      aria-labelledby="preferences"
      className="space-y-4 rounded-2xl border border-slate-700 bg-slate-900/50 p-6"
    >
      <h2 id="preferences" className="text-xl font-semibold">
        Your preferences
      </h2>
      <p className="text-sm text-slate-300">
        Choose Prefer less, No override, or Prefer more. No override leaves a facet neutral; it does
        not mean dislike. Current corrections cover fighting, RPG and strategy subgenres.
      </p>
      <p className="text-xs text-slate-400">
        Preference revision: {base.revision} · Declaration revision: {base.declared_input_revision}
      </p>
      {error && <ActionableError message={error} />}
      {unknown.length > 0 && (
        <p role="alert">
          Some saved facets are not supported by this app version: {unknown.join(", ")}. They are
          retained in your draft. Reload an updated app before saving, or deliberately reset all
          facet overrides.
        </p>
      )}
      <fieldset disabled={checking || busy} className="space-y-4">
        <legend className="sr-only">Preference corrections</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {Object.entries(FACETS).map(([key, label]) => (
            <label key={key} className="space-y-1 text-sm">
              <span className="block">{label}</span>
              <select
                className="w-full rounded-md border border-slate-600 bg-slate-950 p-2"
                value={weights[key] === undefined ? "" : String(weights[key])}
                onChange={(e) => {
                  const value = e.target.value;
                  setWeights((old) => {
                    const next = { ...old };
                    if (value === "") delete next[key];
                    else next[key] = Number(value);
                    return next;
                  });
                  setSaved(false);
                }}
              >
                <option value="">No override</option>
                <option value="0.5">Prefer less</option>
                <option value="1.5">Prefer more</option>
                {weights[key] !== undefined && ![0.5, 1.5].includes(weights[key]) && (
                  <option value={String(weights[key])}>
                    {weightLabel(weights[key])} · saved value
                  </option>
                )}
              </select>
            </label>
          ))}
        </div>
        <button
          type="button"
          className="rounded-md border border-slate-600 px-3 py-2 text-sm"
          onClick={() => {
            setWeights({});
            setSaved(false);
          }}
        >
          Reset facet overrides
        </button>
        <label className="block space-y-1 text-sm">
          <span className="block">Confirmed IANA timezone</span>
          <input
            aria-label="Confirmed IANA timezone"
            className="w-full rounded-md border border-slate-600 bg-slate-950 p-2"
            value={timezone}
            placeholder="For example, Europe/London"
            onChange={(e) => {
              setTimezone(e.target.value);
              setSaved(false);
            }}
          />
          <span className="block text-slate-400">
            Saving confirms this declaration. Leave blank to reset; dates use UTC until confirmed.
          </span>
        </label>
        <details className="space-y-2 text-sm">
          <summary>Available time declaration and limits</summary>
          <p className="py-2 text-slate-400">
            This records what you tell us. Candidate session time and energy fit are not assessed,
            so available time is not an active recommendation filter.
          </p>
          <label className="block">
            Typical available minutes
            <select
              className="ml-3 rounded-md border border-slate-600 bg-slate-950 p-2"
              value={minutes ?? ""}
              onChange={(e) => {
                setMinutes(
                  e.target.value
                    ? (Number(e.target.value) as Preferences["typical_available_minutes"])
                    : null,
                );
                setSaved(false);
              }}
            >
              <option value="">Not declared</option>
              {[15, 30, 60, 120].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        </details>
        {conflict && (
          <section
            aria-label="Review revision conflict"
            className="space-y-3 rounded-xl border border-amber-500/40 p-4"
          >
            <h3 className="font-semibold">Review saved changes</h3>
            {latest ? (
              <>
                <p>
                  Latest preference revision: {latest.revision} · Declaration revision:{" "}
                  {latest.declared_input_revision}
                </p>
                <ul className="space-y-1 text-sm">
                  {changes(base, latest).map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
                <p className="text-sm">
                  Reapplying keeps your draft and any unsupported saved facets, and replaces other
                  saved values on your next Save. Reloading replaces your draft with the saved
                  values.
                </p>
                <button
                  type="button"
                  className="mr-3 rounded-md border border-amber-400 px-3 py-2"
                  onClick={() => {
                    if (!current()) return;
                    setWeights((draft) => ({
                      ...draft,
                      ...Object.fromEntries(
                        Object.entries(latest.facet_weights).filter(
                          ([key]) => !Object.hasOwn(FACETS, key),
                        ),
                      ),
                    }));
                    setBase(latest);
                    setConflict(false);
                    setLatest(null);
                    setError(null);
                  }}
                >
                  Reapply my draft to revision {latest.revision}
                </button>
                <button
                  type="button"
                  className="rounded-md border border-slate-600 px-3 py-2"
                  onClick={() => {
                    if (!current()) return;
                    setBase(latest);
                    replaceDraft(latest);
                    onPersisted?.(latest);
                    setConflict(false);
                    setLatest(null);
                    setError(null);
                  }}
                >
                  Reload saved preferences
                </button>
              </>
            ) : (
              <button type="button" onClick={() => void readLatest()}>
                Load latest saved preferences
              </button>
            )}
          </section>
        )}
        <button
          type="button"
          className="rounded-full bg-indigo-600 px-5 py-2 font-semibold text-white disabled:opacity-50"
          disabled={conflict || unknown.length > 0}
          onClick={() => void save()}
        >
          {busy ? "Saving corrections…" : "Save corrections"}
        </button>
      </fieldset>
      {saved && (
        <p role="status">
          Corrections saved. Your next free version-key run uses these corrections. Historical
          reports retain their original evidence; saving does not spend a manual refresh.
        </p>
      )}
      <Link className="inline-block text-sm text-indigo-300" href="/decision-report">
        Skip corrections and continue
      </Link>
    </section>
  );
}
