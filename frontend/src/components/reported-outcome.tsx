import type { EventKind } from "@/lib/feedback-api";
export const OUTCOMES = {
  started_reported: "I started it",
  enjoyed_reported: "I enjoyed it",
  returned_reported: "I came back",
  bought_reported: "I bought it",
  wishlisted_reported: "I added it to my Steam wishlist",
} as const;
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
    <details className="space-y-2 text-sm">
      <summary className="cursor-pointer">Report what happened</summary>
      <p className="text-xs text-slate-400">
        Optional self-reports. A plan or Steam link click does not confirm that you played, bought
        or enjoyed this game.
      </p>
      <div className="flex flex-wrap gap-2">
        {Object.entries(OUTCOMES).map(([kind, label]) => (
          <button
            type="button"
            className="rounded border border-slate-700 px-3 py-2 disabled:opacity-50"
            key={kind}
            disabled={disabled || saved.has(kind)}
            onClick={() => onReport(kind as EventKind)}
          >
            {label}
            {saved.has(kind) ? " · report saved" : ""}
          </button>
        ))}
      </div>
    </details>
  );
}
