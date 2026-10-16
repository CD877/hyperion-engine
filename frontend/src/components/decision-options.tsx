import type { Mode, SavedRun } from "@/lib/decision-api";
export const MODE_LABELS: Record<Mode, string> = {
  similar: "Similar games",
  playstyle: "Shared interests",
  mood: "Recent games",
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
    <details className="rounded-xl border border-slate-800 p-4 text-sm">
      <summary className="cursor-pointer text-slate-300">How suggestions are ranked</summary>
      <p className="my-3 text-slate-400">
        Similar games uses supported similarity; Shared interests uses observed or declared
        interests; Recent games uses recent evidence when available.
      </p>
      <div className="flex flex-wrap gap-2">
        {(Object.keys(MODE_LABELS) as Mode[]).map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={mode === m}
            disabled={disabled}
            onClick={() => onModeChange(m)}
            className={`rounded-full px-4 py-2 ${mode === m ? "bg-indigo-600" : "bg-slate-900 text-slate-300"} disabled:opacity-50`}
          >
            {MODE_LABELS[m]}
          </button>
        ))}
      </div>
    </details>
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
  return (
    <details className="space-y-4 rounded-xl border border-slate-800 p-4">
      <summary className="cursor-pointer text-sm text-slate-300">
        More candidates and evidence
      </summary>
      {(
        [
          ["In imported library", remaining(run.owned)],
          ["Not in imported library", remaining(run.discovery)],
          ["Library membership unknown", remaining(run.unknown)],
        ] as const
      )
        .filter(([, items]) => items.length > 0)
        .map(([label, items]) => (
          <section key={label}>
            <h2 className="my-4 text-sm text-slate-400">{label}</h2>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {items.slice(0, 12).map(renderItem)}
            </div>
          </section>
        ))}
    </details>
  );
}
