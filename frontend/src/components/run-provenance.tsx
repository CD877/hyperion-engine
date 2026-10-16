import type { SavedRun } from "@/lib/decision-api";
import { MODE_LABELS } from "./decision-options";
export function RunProvenance({ run, historical }: { run: SavedRun; historical: boolean }) {
  return (
    <details
      data-testid="run-provenance"
      data-run-id={run.run_id}
      className="rounded-xl border border-slate-800 p-4 text-xs text-slate-400"
    >
      <summary className="cursor-pointer">
        {historical ? "Saved report" : "Current report"} · {MODE_LABELS[run.mode]} ·{" "}
        {new Date(run.created_at).toLocaleString()}
      </summary>
      <div className="mt-3 space-y-1">
        <p>Report: {run.run_id}</p>
        <p>Evidence as of: {run.as_of}</p>
        <p>
          Scope: {run.scope}. Social: {run.context.social}. Discovery: {run.context.discovery}.
        </p>
        <p>
          Time preference: {run.context.available_minutes ?? "Any"}; energy preference:{" "}
          {run.context.energy}. Fit is not assessed.
        </p>
        {Object.entries(run.versions).map(([key, value]) => (
          <p key={key}>
            {key.replaceAll("_", " ")}: {value ?? "unknown"}
          </p>
        ))}
        <a className="inline-block underline" href={`/decision-report?run=${run.run_id}`}>
          Open this saved report
        </a>
      </div>
    </details>
  );
}
