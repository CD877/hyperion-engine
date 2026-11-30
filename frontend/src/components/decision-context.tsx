"use client";
import { useEffect, useState } from "react";
import type { ContextAssessment, DecisionContext } from "@/lib/decision-api";
export const fieldClass =
  "block rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:opacity-50";
export const PLATFORM_LABELS = {
  all: "All platforms",
  playstation: "PlayStation",
  pc: "PC",
} as const;
export const DISCOVERY_LABELS: Record<DecisionContext["discovery"], string> = {
  familiar: "Stay familiar",
  balanced: "Balanced",
  adventurous: "Try new things",
};
export const SOCIAL_LABELS: Record<DecisionContext["social"], string> = {
  any: "No preference",
  solo: "Solo",
  coop: "Co-op",
  competitive: "Competitive",
};
export function DecisionContextControls({
  context,
  onApply,
  disabled = false,
}: {
  context: DecisionContext;
  onApply: (context: DecisionContext) => void;
  disabled?: boolean;
}) {
  const [draft, setDraft] = useState(context);
  useEffect(() => setDraft(context), [context]);
  const changed =
    draft.social !== context.social ||
    draft.discovery !== context.discovery ||
    (draft.platform ?? "all") !== (context.platform ?? "all");
  return (
    <form
      className="flex flex-wrap items-end gap-x-4 gap-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        onApply(draft);
      }}
    >
      <label className="space-y-1 text-sm text-slate-300">
        <span>Platform</span>
        <select
          className={fieldClass}
          value={draft.platform ?? "all"}
          disabled={disabled}
          aria-describedby="decision-platform-hint"
          onChange={(e) =>
            setDraft({ ...draft, platform: e.target.value as DecisionContext["platform"] })
          }
        >
          {Object.entries(PLATFORM_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <p id="decision-platform-hint" className="basis-full text-xs text-slate-500">
        Only shows games released on this platform. All connected gaming history still shapes your
        picks.
      </p>
      <label className="space-y-1 text-sm text-slate-300">
        <span>Adventurousness</span>
        <select
          className={fieldClass}
          value={draft.discovery}
          disabled={disabled}
          aria-describedby="decision-discovery-hint"
          onChange={(e) =>
            setDraft({ ...draft, discovery: e.target.value as DecisionContext["discovery"] })
          }
        >
          {Object.entries(DISCOVERY_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <p id="decision-discovery-hint" className="basis-full text-xs text-slate-500">
        How far from your usual games to look. &quot;Stay familiar&quot; keeps picks close to what
        you already play.
      </p>
      <label className="space-y-1 text-sm text-slate-300">
        <span>Playing with others</span>
        <select
          id="decision-social"
          aria-describedby="decision-social-hint"
          className={fieldClass}
          value={draft.social}
          disabled={disabled}
          onChange={(e) =>
            setDraft({ ...draft, social: e.target.value as DecisionContext["social"] })
          }
        >
          {Object.entries(SOCIAL_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <button
        type="submit"
        disabled={disabled}
        className={`rounded-lg px-4 py-2 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:opacity-50 ${
          changed ? "bg-indigo-600 text-white" : "border border-slate-700 text-slate-200"
        }`}
      >
        Update picks
      </button>
      <p id="decision-social-hint" className="basis-full text-xs text-slate-500">
        This doesn&apos;t filter picks. It only warns you about a game that&apos;s known not to fit.
      </p>
    </form>
  );
}
const FIELD_LABELS: Record<ContextAssessment["field"], string> = {
  platform: "Platform",
  available_minutes: "Time available",
  energy: "Energy",
  social: "Playing with others",
  discovery: "Adventurousness",
};
// Copy keyed on typed field/status. Only conflicts carry server reasons into
// the default view, because they ask the player to make a deliberate choice.
const STATUS_COPY: Partial<Record<`${ContextAssessment["field"]}:${string}`, string>> = {
  "available_minutes:not_assessed": "not checked; game data doesn't measure session length",
  "energy:not_assessed": "not checked; game data doesn't measure energy demand",
  "social:not_assessed": "not checked; reliable game-mode data isn't available",
  "discovery:assessed": "applied to how widely Hyperion looked",
};
export function assessmentLine(a: ContextAssessment): string {
  const copy = STATUS_COPY[`${a.field}:${a.status}`];
  if (copy) return `${FIELD_LABELS[a.field]}: ${copy}.`;
  if (a.status === "conflict") return `${FIELD_LABELS[a.field]} conflict: ${a.reason}`;
  const status = a.status === "not_assessed" ? "not checked" : "applied";
  return `${FIELD_LABELS[a.field]}: ${status}.`;
}
export function ContextAssessments({
  assessments,
  onChangeContext,
  showAll = false,
}: {
  assessments: ContextAssessment[];
  onChangeContext?: () => void;
  showAll?: boolean;
}) {
  const [acknowledged, setAcknowledged] = useState(false);
  const conflicts = assessments.filter((a) => a.status === "conflict");
  const shown = showAll ? assessments : conflicts;
  if (shown.length === 0) return null;
  return (
    <div
      className={
        conflicts.length > 0 && !showAll
          ? "space-y-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-amber-100"
          : "space-y-1 text-sm text-slate-400"
      }
    >
      <ul className="space-y-1">
        {shown.map((a, index) => (
          <li
            key={`${a.field}:${index}`}
            className={a.status === "conflict" ? "text-amber-200" : ""}
          >
            {assessmentLine(a)}
          </li>
        ))}
      </ul>
      {conflicts.length > 0 && !showAll && (
        <div className="flex flex-wrap gap-3 text-amber-200">
          {acknowledged ? (
            <p>Showing these anyway. We can&apos;t confirm they fit your filters.</p>
          ) : (
            <>
              {onChangeContext && (
                <button type="button" onClick={onChangeContext} className="underline">
                  Change filters
                </button>
              )}
              <button type="button" onClick={() => setAcknowledged(true)} className="underline">
                Show anyway
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
