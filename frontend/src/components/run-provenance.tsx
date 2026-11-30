import { Fragment } from "react";
import Link from "next/link";
import type { SavedRun } from "@/lib/decision-api";
import { timeLabel } from "@/lib/evidence-display";
import {
  assessmentLine,
  DISCOVERY_LABELS,
  SOCIAL_LABELS,
  PLATFORM_LABELS,
} from "./decision-context";
import { MODE_LABELS, SCOPE_LABELS } from "./decision-options";
const VERSION_LABELS: Record<string, string> = {
  ingestion_revision: "Imported history",
  preferences_revision: "Preferences",
  declared_input_revision: "Playing-with-others setting",
  state_revision: "Game states",
  feedback_revision: "Feedback",
  catalog_version: "Game catalog",
  profile_version: "Profile",
  builder_version: "Profile builder",
  policy_version: "Pick rules",
};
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
      className="group/report rounded-2xl border border-slate-800 text-sm text-slate-400"
    >
      <summary className="cursor-pointer list-none rounded-2xl px-4 py-3 before:mr-2 before:inline-block before:transition-transform before:content-['›'] hover:bg-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background group-open/report:before:rotate-90 [&::-webkit-details-marker]:hidden">
        About these picks
      </summary>
      <div className="space-y-4 border-t border-slate-800 px-4 py-4">
        <p>
          {historical ? "Saved picks" : "Picks created"} · {timeLabel(run.created_at, timezone)}
        </p>
        {notes.length > 0 && (
          <section data-testid="notes-banner" className="space-y-2">
            <h3 className="font-medium text-slate-200">About the data behind these picks</h3>
            <ul className="list-disc space-y-1 pl-5">
              {notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
            <Link
              href="/dna"
              className="inline-block text-indigo-300 underline-offset-4 hover:underline"
            >
              Check connected accounts
            </Link>
          </section>
        )}
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-slate-400">Choose from</dt>
          <dd>{SCOPE_LABELS[run.scope]}</dd>
          <dt className="text-slate-400">Platform</dt>
          <dd>{PLATFORM_LABELS[run.context.platform ?? "all"]}</dd>
          <dt className="text-slate-400">Based on</dt>
          <dd>{MODE_LABELS[run.mode]}</dd>
          <dt className="text-slate-400">Adventurousness</dt>
          <dd>{DISCOVERY_LABELS[run.context.discovery]}</dd>
          <dt className="text-slate-400">Playing with others</dt>
          <dd>{SOCIAL_LABELS[run.context.social]}</dd>
          <dt className="text-slate-400">Based on your history as of</dt>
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
          <summary className="cursor-pointer rounded text-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background">
            Details for support
          </summary>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            <dt className="text-slate-400">Reference</dt>
            <dd className="break-all">{run.run_id}</dd>
            {Object.entries(run.versions).map(([key, value]) => (
              <Fragment key={key}>
                <dt className="text-slate-400">
                  {VERSION_LABELS[key] ?? key.replaceAll("_", " ")}
                </dt>
                <dd className="break-all">{value ?? "not recorded"}</dd>
              </Fragment>
            ))}
          </dl>
        </details>
        <a
          className="inline-block text-indigo-300 underline-offset-4 hover:underline"
          href={`/decision-report?run=${run.run_id}`}
        >
          Open these saved picks
        </a>
      </div>
    </details>
  );
}
