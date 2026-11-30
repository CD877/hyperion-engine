import type { Mode, SavedRun } from "@/lib/decision-api";
export const MODE_LABELS: Record<Mode, string> = {
  similar: "Favourites",
  playstyle: "Interests",
  mood: "Recent play",
};
export const MODE_HINTS: Record<Mode, string> = {
  similar: "Games like the ones you've played most.",
  playstyle: "Games that share genres and themes with what you play and the interests you've set.",
  mood: "Based only on what you've played in the last 2 weeks. If that's mostly one genre, expect mostly that genre.",
};
export const SCOPE_LABELS: Record<SavedRun["scope"], string> = {
  library: "My games",
  discovery: "New games",
  either: "Both",
};
export const SCOPE_HINTS: Record<SavedRun["scope"], string> = {
  library: "Games from your connected accounts and play history.",
  discovery:
    "Games we couldn't find in your connected accounts. You may still own some on an account that isn't connected.",
  either: "Your own games and new ones together.",
};
export const POOL_LABELS: Record<SavedRun["items"][number]["pool"], string> = {
  owned: "In your connected accounts",
  unowned: "Not in your connected accounts",
  unknown: "Not sure if you have it",
};
export function DecisionOptions({
  mode,
  onModeChange,
  disabled = false,
}: {
  mode: Mode;
  onModeChange: (mode: Mode) => void;
  disabled?: boolean;
}) {
  return (
    <div
      role="group"
      aria-labelledby="decision-mode-label"
      className="flex w-full flex-wrap items-center gap-2 text-xs sm:w-auto sm:text-sm"
    >
      <span id="decision-mode-label" className="text-slate-400">
        Based on
      </span>
      <div className="flex flex-1 gap-1 rounded-full bg-slate-900 p-1 ring-1 ring-slate-800 sm:inline-flex sm:flex-none">
        {(Object.keys(MODE_LABELS) as Mode[]).map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={mode === m}
            disabled={disabled}
            title={MODE_HINTS[m]}
            onClick={() => onModeChange(m)}
            className={`flex-1 whitespace-nowrap rounded-full px-2 py-1.5 transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:opacity-50 sm:flex-none sm:px-3.5 ${
              mode === m ? "bg-slate-50 text-slate-900" : "text-slate-400 hover:text-slate-100"
            }`}
          >
            {MODE_LABELS[m]}
          </button>
        ))}
      </div>
    </div>
  );
}
export function CandidateDetails({
  run,
  renderItem,
}: {
  run: SavedRun;
  renderItem: (item: SavedRun["items"][number]) => React.ReactNode;
}) {
  const featured = new Set([run.lead?.app_id, ...run.alternatives.map((i) => i.app_id)]);
  const remaining = (items: SavedRun["items"]) => items.filter((i) => !featured.has(i.app_id));
  const groups = (
    [
      [POOL_LABELS.owned, remaining(run.owned)],
      [POOL_LABELS.unowned, remaining(run.discovery)],
      [POOL_LABELS.unknown, remaining(run.unknown)],
    ] as const
  ).filter(([, items]) => items.length > 0);
  if (groups.length === 0) return null;
  const total = groups.reduce((sum, [, items]) => sum + Math.min(items.length, 12), 0);
  return (
    <details className="group/candidates">
      <summary className="w-fit cursor-pointer list-none rounded px-1 text-sm text-slate-400 before:mr-1.5 before:inline-block before:transition-transform before:duration-200 before:content-['›'] hover:text-slate-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background group-open/candidates:before:rotate-90 [&::-webkit-details-marker]:hidden">
        More to consider ({total})
      </summary>
      <div className="mt-4 space-y-6">
        {groups.map(([label, items]) => (
          <section key={label} className="space-y-3">
            <h3 className="text-sm font-medium text-slate-400">{label}</h3>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {items.slice(0, 12).map(renderItem)}
            </div>
          </section>
        ))}
      </div>
    </details>
  );
}
