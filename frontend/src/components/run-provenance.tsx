import type { SavedRun } from "@/lib/decision-api";
import { timeLabel } from "@/lib/evidence-display";
import {
  assessmentLine,
  DISCOVERY_LABELS,
  SOCIAL_LABELS,
  PLATFORM_LABELS,
} from "./decision-context";
import { MODE_LABELS } from "./decision-options";
const SCOPE_LABELS = { library: "My library", discovery: "Discover", either: "Either" };
export function RunProvenance({
  run,
  historical,
  timezone = null,
  notes = [],
}: {
  run: SavedRun;
  historical: boolean;
  timezone?: string | null;
  notes?: string[];
}) {
  return (
    <details
      data-testid="run-provenance"
      data-run-id={run.run_id}
      className="group/report rounded-xl border border-slate-800 text-sm text-slate-400"
    >
      <summary className="cursor-pointer list-none rounded-xl px-4 py-3 before:mr-2 before:inline-block before:transition-transform before:content-['›'] hover:bg-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 group-open/report:before:rotate-90 [&::-webkit-details-marker]:hidden">
        Advanced details
      </summary>
      <div className="space-y-4 border-t border-slate-800 px-4 py-4">
        <p>
          {historical ? "Saved report" : "Report created"} · {timeLabel(run.created_at, timezone)}
        </p>
        {notes.length > 0 && (
          <section data-testid="notes-banner" className="space-y-2">
            <h3 className="font-medium text-slate-200">About the data behind these picks</h3>
            <ul className="list-disc space-y-1 pl-5">
              {notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
            <a
              href="/dna"
              className="inline-block text-indigo-300 underline-offset-4 hover:underline"
            >
              Check connected accounts
            </a>
          </section>
        )}
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-slate-500">Choose from</dt>
          <dd>{SCOPE_LABELS[run.scope]}</dd>
          <dt className="text-slate-500">Platform</dt>
          <dd>{PLATFORM_LABELS[run.context.platform ?? "all"]}</dd>
          <dt className="text-slate-500">Match by</dt>
          <dd>{MODE_LABELS[run.mode]}</dd>
          <dt className="text-slate-500">Discovery</dt>
          <dd>{DISCOVERY_LABELS[run.context.discovery]}</dd>
          <dt className="text-slate-500">Social preference</dt>
          <dd>{SOCIAL_LABELS[run.context.social]}</dd>
          <dt className="text-slate-500">Evidence as of</dt>
          <dd>{timeLabel(run.as_of, timezone)}</dd>
        </dl>
        {run.context_assessments.length > 0 && (
          <div className="space-y-1">
            <h3 className="font-medium text-slate-300">What was checked</h3>
            <ul className="space-y-1">
              {run.context_assessments.map((a, index) => (
                <li key={`${a.field}:${index}`}>{assessmentLine(a)}</li>
              ))}
            </ul>
          </div>
        )}
        <p className="max-w-prose">
          Order reflects how well the evidence fits, not a prediction that you&apos;ll enjoy a game.
          Platform labels describe catalog editions, not current access. Confirm price, availability
          and hardware requirements with the store; session fit isn&apos;t checked.
        </p>
        <details className="text-xs">
          <summary className="cursor-pointer text-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400">
            Technical details
          </summary>
          <div className="mt-2 space-y-1 font-mono text-slate-500">
            <p>Report: {run.run_id}</p>
            {run.notes.length > 0 && <p>Data notes: {run.notes.join(", ")}</p>}
            {Object.entries(run.versions).map(([key, value]) => (
              <p key={key}>
                {key.replaceAll("_", " ")}: {value ?? "unknown"}
              </p>
            ))}
          </div>
        </details>
        <a
          className="inline-block text-indigo-300 underline-offset-4 hover:underline"
          href={`/decision-report?run=${run.run_id}`}
        >
          Open this saved report
        </a>
      </div>
    </details>
  );
}
