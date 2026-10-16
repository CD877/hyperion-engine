"use client";
import { useEffect, useState } from "react";
import type { ContextAssessment, DecisionContext } from "@/lib/decision-api";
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
  return (
    <form
      className="space-y-4 rounded-xl border border-slate-800 p-4"
      onSubmit={(e) => {
        e.preventDefault();
        onApply(draft);
      }}
    >
      <div className="flex flex-wrap items-end gap-4">
        <label className="space-y-1 text-sm">
          Social preference
          <select
            id="decision-social"
            className="block rounded bg-slate-900 p-2"
            value={draft.social}
            disabled={disabled}
            onChange={(e) =>
              setDraft({ ...draft, social: e.target.value as DecisionContext["social"] })
            }
          >
            <option value="any">Any</option>
            <option value="solo">Solo</option>
            <option value="coop">Co-op</option>
            <option value="competitive">Competitive</option>
          </select>
        </label>
        <label className="space-y-1 text-sm">
          Discovery
          <select
            className="block rounded bg-slate-900 p-2"
            value={draft.discovery}
            disabled={disabled}
            onChange={(e) =>
              setDraft({ ...draft, discovery: e.target.value as DecisionContext["discovery"] })
            }
          >
            <option value="familiar">Familiar</option>
            <option value="balanced">Balanced</option>
            <option value="adventurous">Adventurous</option>
          </select>
        </label>
        <button
          type="submit"
          disabled={disabled}
          className="rounded bg-indigo-600 px-4 py-2 text-sm disabled:opacity-50"
        >
          Apply context
        </button>
      </div>
      <p className="text-xs text-slate-400">
        Social compatibility is assessed only where reliable game mode evidence is available.
      </p>
      <details className="text-sm text-slate-400">
        <summary className="cursor-pointer">Recorded preferences and limitations</summary>
        <p className="mt-2">
          Time and energy fit are not assessed. These preferences do not filter suggestions. You can
          record typical available time in{" "}
          <a href="/dna" className="underline">
            My profile
          </a>
          .
        </p>
        <p>
          Saved time preference:{" "}
          {context.available_minutes === null ? "Any" : `${context.available_minutes} minutes`}.
          Saved energy preference: {context.energy}.
        </p>
      </details>
    </form>
  );
}
const fields = {
  available_minutes: "Time preference",
  energy: "Energy preference",
  social: "Social preference",
  discovery: "Discovery",
};
export function ContextAssessments({
  assessments,
  onChangeContext,
}: {
  assessments: ContextAssessment[];
  onChangeContext?: () => void;
}) {
  const [acknowledged, setAcknowledged] = useState(false);
  const conflict = assessments.some((a) => a.status === "conflict");
  return (
    <div className="space-y-2 text-sm text-slate-400">
      <ul>
        {assessments.map((a, index) => (
          <li
            key={`${a.field}:${index}`}
            className={a.status === "conflict" ? "text-amber-200" : ""}
          >
            {fields[a.field]} {a.status === "not_assessed" ? "not assessed" : a.status}: {a.reason}
          </li>
        ))}
      </ul>
      {conflict && (
        <div className="space-x-3 text-amber-200">
          {acknowledged ? (
            <p>Exploring with this context conflict. Compatibility is not confirmed.</p>
          ) : (
            <>
              <button type="button" onClick={onChangeContext} className="underline">
                Change context
              </button>
              <button type="button" onClick={() => setAcknowledged(true)} className="underline">
                Explore anyway
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
