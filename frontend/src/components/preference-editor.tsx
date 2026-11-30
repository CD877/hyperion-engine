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
import { buttonClass } from "@/components/ui/button";
import { disclosureSummary } from "@/components/ui/disclosure";
const weightLabel = (value: number | undefined) =>
  value === undefined
    ? "No preference"
    : value === 0.5
      ? "Prefer less"
      : value === 1.5
        ? "Prefer more"
        : value === 1
          ? "Neutral"
          : `${value < 1 ? "Prefer less" : "Prefer more"} (custom)`;
const timezoneLabel = (value: string | null) => value ?? "Not confirmed";
const minutesLabel = (value: Preferences["typical_available_minutes"]) =>
  value === null
    ? "Not declared"
    : value >= 60
      ? `${value / 60} ${value === 60 ? "hour" : "hours"}`
      : `${value} minutes`;
type FacetKey = keyof typeof FACETS;
const FACET_GROUPS: readonly (readonly [string, readonly FacetKey[]])[] = [
  [
    "Fighting games",
    [
      "netherrealm_cinematic_fighter",
      "traditional_2d_fighter",
      "anime_fighter",
      "platform_fighter",
      "tag_fighter",
      "3d_fighter",
      "arena_fighter",
    ],
  ],
  [
    "RPGs",
    [
      "jrpg",
      "action_rpg",
      "tactical_rpg",
      "crpg",
      "soulslike",
      "open_world_rpg",
      "party_based_rpg",
    ],
  ],
  [
    "Strategy games",
    [
      "4x",
      "grand_strategy",
      "turn_based_tactics",
      "management",
      "city_builder",
      "rts",
      "deckbuilder_strategy",
    ],
  ],
];
const groupedFacets = new Set<string>(FACET_GROUPS.flatMap(([, keys]) => keys));
const otherFacets = (Object.keys(FACETS) as FacetKey[]).filter((k) => !groupedFacets.has(k));
const facetGroups = otherFacets.length
  ? [...FACET_GROUPS, ["Other", otherFacets] as const]
  : FACET_GROUPS;
const focusRing =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background";
const control = `rounded-lg border border-slate-700 bg-slate-900 p-2 text-slate-200 ${focusRing}`;
const secondaryButton = buttonClass({ variant: "secondary" });
function changes(old: Preferences, next: Preferences): string[] {
  const result: string[] = [];
  for (const key of new Set([
    ...Object.keys(old.facet_weights),
    ...Object.keys(next.facet_weights),
  ])) {
    if (old.facet_weights[key] !== next.facet_weights[key])
      result.push(
        `${FACETS[key as FacetKey] ?? key}: ${weightLabel(old.facet_weights[key])} → ${weightLabel(next.facet_weights[key])}`,
      );
  }
  if (old.timezone !== next.timezone)
    result.push(`Timezone: ${timezoneLabel(old.timezone)} → ${timezoneLabel(next.timezone)}`);
  if (old.typical_available_minutes !== next.typical_available_minutes)
    result.push(
      `Available time: ${minutesLabel(old.typical_available_minutes)} → ${minutesLabel(next.typical_available_minutes)}`,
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
          "Your preferences were changed somewhere else, and we could not load the saved version. Your draft is kept. Try loading it again.",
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
          "Your preferences were changed somewhere else, such as another tab. Review the saved version below, then keep your edits or reload.",
        );
        await readLatest();
      } else if (failure instanceof Error && !(failure instanceof ApiError)) {
        setError(
          "We could not save your corrections. Check that your timezone is a valid IANA timezone name, such as Europe/London or UTC, and try again. Your draft is kept.",
        );
      } else
        setError(
          "We could not save your corrections. Check your connection and try again. Your draft is kept.",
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
      className="space-y-5 border-t border-slate-800/80 px-5 py-5 sm:px-6"
    >
      <div className="space-y-2">
        {/* The disclosure summary already names this section; keep the heading for
            screen readers and focus without repeating it on screen. */}
        <h2 id="preferences" className="sr-only">
          Your preferences
        </h2>
        <p className="max-w-[70ch] text-sm text-slate-400">
          Tell Hyperion which kinds of fighting, RPG and strategy games you want more or less of.
          &ldquo;No preference&rdquo; is neutral, not a dislike.
        </p>
      </div>
      {error && <ActionableError message={error} />}
      {unknown.length > 0 && (
        <p role="alert" className="max-w-[70ch] text-sm text-amber-200">
          Some saved preferences aren&rsquo;t supported by this version of the app:{" "}
          {unknown.join(", ")}. They are retained in your draft. Reload to get the latest app before
          saving, or clear all genre preferences.
        </p>
      )}
      <fieldset disabled={checking || busy} className="space-y-5">
        <legend className="sr-only">Preference corrections</legend>
        {facetGroups.map(([group, keys]) => (
          <fieldset key={group} className="space-y-2">
            <legend className="text-sm font-medium text-slate-300">{group}</legend>
            <div className="grid gap-x-10 sm:grid-cols-2">
              {keys.map((key) => (
                <label
                  key={key}
                  className="flex items-center justify-between gap-3 border-b border-slate-800/60 py-2 text-sm text-slate-200"
                >
                  <span className="min-w-0">{FACETS[key]}</span>
                  <select
                    className={`w-36 shrink-0 ${control} ${weights[key] === undefined ? "text-slate-400" : ""}`}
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
                    <option value="">No preference</option>
                    <option value="0.5">Prefer less</option>
                    <option value="1.5">Prefer more</option>
                    {weights[key] !== undefined && ![0.5, 1.5].includes(weights[key]) && (
                      <option value={String(weights[key])}>{weightLabel(weights[key])}</option>
                    )}
                  </select>
                </label>
              ))}
            </div>
          </fieldset>
        ))}
        <button
          type="button"
          className={secondaryButton}
          onClick={() => {
            setWeights({});
            setSaved(false);
          }}
        >
          Clear all genre preferences
        </button>
        <label className="block space-y-1 text-sm text-slate-200">
          <span className="block">Timezone</span>
          <input
            aria-label="Confirmed IANA timezone"
            className={`w-full ${control}`}
            value={timezone}
            placeholder="For example, Europe/London"
            onChange={(e) => {
              setTimezone(e.target.value);
              setSaved(false);
            }}
          />
          <span className="block text-slate-400">
            Use a timezone name such as Europe/London or America/New_York. Leave blank if you
            prefer; times then show in UTC.
          </span>
        </label>
        <details className="space-y-2 text-sm text-slate-200">
          <summary className={disclosureSummary}>How much time you usually have</summary>
          <p className="max-w-[70ch] py-2 text-slate-400">
            Hyperion saves this answer but does not use it to filter picks yet, because it
            can&rsquo;t check how much time each game needs.
          </p>
          <label className="flex flex-wrap items-center gap-3">
            Typical time available
            <select
              className={control}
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
              {([15, 30, 60, 120] as const).map((n) => (
                <option key={n} value={n}>
                  {minutesLabel(n)}
                </option>
              ))}
            </select>
          </label>
        </details>
        {conflict && (
          <section
            aria-label="Review revision conflict"
            className="space-y-3 rounded-lg border border-amber-500/40 bg-slate-950/40 p-4"
          >
            <h3 className="font-semibold text-amber-200">Review saved changes</h3>
            {latest ? (
              <>
                <p className="text-sm text-slate-300">These settings changed since you started:</p>
                <ul className="list-inside list-disc space-y-1 text-sm text-slate-200">
                  {changes(base, latest).map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
                <p className="max-w-[70ch] text-sm text-slate-400">
                  Keeping your edits applies your draft on top of the saved version when you save.
                  Loading the saved version discards your draft.
                </p>
                <div className="flex flex-wrap gap-3">
                  <button
                    type="button"
                    className={`${buttonClass({ variant: "secondary" })} text-amber-100`}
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
                    Keep my edits
                  </button>
                  <button
                    type="button"
                    className={secondaryButton}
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
                </div>
              </>
            ) : (
              <button type="button" className={secondaryButton} onClick={() => void readLatest()}>
                Load latest saved preferences
              </button>
            )}
          </section>
        )}
        <button
          type="button"
          className={buttonClass({ variant: "primary" })}
          disabled={conflict || unknown.length > 0}
          onClick={() => void save()}
        >
          {busy ? "Saving preferences…" : "Save preferences"}
        </button>
      </fieldset>
      {saved && (
        <p role="status" className="max-w-[70ch] text-sm text-slate-200">
          Corrections saved. Genre preferences shape your next picks. Timezone changes how dates are
          shown; available time is saved for reference. Earlier picks stay unchanged.
        </p>
      )}
      <Link
        className={`inline-block rounded text-sm text-indigo-300 underline-offset-4 hover:underline ${focusRing}`}
        href="/decision-report"
      >
        Go to my picks
      </Link>
      <details className="text-xs text-slate-400">
        <summary className={disclosureSummary}>Details for support</summary>
        <p className="mt-2">
          Preference revision: {base.revision} · Declaration revision:{" "}
          {base.declared_input_revision}
          {latest
            ? ` · Latest saved preference revision: ${latest.revision} · Latest declaration revision: ${latest.declared_input_revision}`
            : ""}
        </p>
      </details>
    </section>
  );
}
