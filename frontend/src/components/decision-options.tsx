import type { Mode, SavedRun } from "@/lib/decision-api";
export const MODE_LABELS: Record<Mode, string> = {
  similar: "Similar games",
  playstyle: "Shared interests",
  mood: "Recent games",
};
const MODE_HINTS: Record<Mode, string> = {
  similar: "Close to the games you've played most.",
  playstyle: "Overlaps with your played and declared interests.",
  mood: "Follows what you've played recently, when that data is available.",
};
export const POOL_LABELS: Record<SavedRun["items"][number]["pool"], string> = {
  owned: "In connected library or history",
  unowned: "Not found in connected library or history",
  unknown: "Library status unknown",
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
    <div role="group" aria-labelledby="decision-mode-label" className="space-y-1 text-sm">
      <span id="decision-mode-label" className="block text-slate-300">
        Match by
      </span>
      <div className="inline-flex flex-wrap gap-1 rounded-lg border border-slate-800 bg-slate-900 p-1">
        {(Object.keys(MODE_LABELS) as Mode[]).map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={mode === m}
            disabled={disabled}
            title={MODE_HINTS[m]}
            onClick={() => onModeChange(m)}
            className={`rounded-md px-3 py-1.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50 ${
              mode === m ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            {MODE_LABELS[m]}
          </button>
        ))}
      </div>
      <p className="text-xs text-slate-500">{MODE_HINTS[mode]}</p>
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
    <details className="group/candidates rounded-xl border border-slate-800">
      <summary className="cursor-pointer list-none rounded-xl px-4 py-3 text-sm text-slate-300 before:mr-2 before:inline-block before:transition-transform before:content-['›'] hover:bg-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 group-open/candidates:before:rotate-90 [&::-webkit-details-marker]:hidden">
        More to consider ({total})
      </summary>
      <div className="space-y-6 px-4 pb-4">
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
