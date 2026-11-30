import type { EventKind } from "@/lib/feedback-api";
export const OUTCOMES = {
  started_reported: "I started it",
  enjoyed_reported: "I enjoyed it",
  returned_reported: "I came back",
  bought_reported: "I bought it",
  wishlisted_reported: "I added it to a store wishlist",
} as const;
export const chipClass =
  "rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:opacity-50 disabled:hover:bg-transparent";
export function ReportedOutcome({
  onReport,
  disabled,
  saved,
}: {
  onReport: (kind: EventKind) => void;
  disabled: boolean;
  saved: ReadonlySet<string>;
}) {
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-slate-200">Report what happened</legend>
      <p className="text-xs text-slate-400">
        Optional. Opening a store or saving a plan doesn&apos;t count as playing or buying.
      </p>
      <div className="flex flex-wrap gap-2">
        {Object.entries(OUTCOMES).map(([kind, label]) => (
          <button
            type="button"
            className={chipClass}
            key={kind}
            disabled={disabled || saved.has(kind)}
            onClick={() => onReport(kind as EventKind)}
          >
            {label}
            {saved.has(kind) ? " · saved" : ""}
          </button>
        ))}
      </div>
    </fieldset>
  );
}
