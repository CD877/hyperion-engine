"use client";
import { useRef, useState } from "react";
import { assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  DISMISSAL_REASONS,
  existingFeedbackOperation,
  feedbackOperation,
  executeFeedbackOperation,
  type DismissalScope,
  type EventKind,
  type EventReceipt,
  type RunEvent,
} from "@/lib/feedback-api";
import { fieldClass } from "./decision-context";
import { ReportedOutcome } from "./reported-outcome";
import { buttonClass } from "@/components/ui/button";
export interface DecisionFeedbackProps {
  runId: string;
  impressionId: string;
  appId: number;
  ownership: "owned" | "unowned" | "unknown";
  scope: AccountRequestScope;
  events?: readonly RunEvent[];
  onDismiss?: (impressionId: string, scope: DismissalScope, receipt: EventReceipt) => void;
  leadingAction?: React.ReactNode;
  moreOptions?: React.ReactNode;
}
export function DecisionFeedback({
  runId,
  impressionId,
  ownership,
  scope,
  events = [],
  onDismiss,
  leadingAction,
  moreOptions,
}: DecisionFeedbackProps) {
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const [, refresh] = useState(0);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [dismissalScope, setScope] = useState<DismissalScope>("this_run");
  const [reason, setReason] = useState<keyof typeof DISMISSAL_REASONS | "">("");
  const kinds: EventKind[] = [
    "intended_play",
    "intended_buy",
    "intended_wishlist",
    "started_reported",
    "enjoyed_reported",
    "returned_reported",
    "bought_reported",
    "wishlisted_reported",
    "dismissed",
  ];
  const saved = new Set(
    events
      .filter(
        (e) =>
          e.impression_id === impressionId &&
          !(e.scope === "until_tomorrow" && e.expires_at && Date.parse(e.expires_at) <= Date.now()),
      )
      .map((e) => e.kind),
  );
  let retry: EventKind | undefined;
  for (const kind of kinds) {
    const op = existingFeedbackOperation(runId, impressionId, kind, scope);
    if (op?.receipt) saved.add(kind);
    else if (op && op.attempts > 0) retry = kind;
  }
  async function submit(kind: EventKind) {
    if (locked.current) return;
    try {
      assertAccountScope(scope);
    } catch {
      return;
    }
    locked.current = true;
    setBusy(true);
    setError("");
    const op = feedbackOperation(
      runId,
      impressionId,
      kind,
      scope,
      kind === "dismissed" ? { scope: dismissalScope, ...(reason ? { reason } : {}) } : undefined,
    );
    try {
      const receipt = await executeFeedbackOperation(op, scope);
      assertAccountScope(scope);
      setMessage(
        kind === "intended_wishlist"
          ? "Saved in Hyperion. Your store wishlists have not changed."
          : kind.startsWith("intended_")
            ? "Plan saved. Tell us after you try it."
            : kind === "dismissed"
              ? "Skipped. This doesn't mark the game as disliked."
              : "Thanks, your answer was saved.",
      );
      if (kind === "dismissed") onDismiss?.(impressionId, op.payload.scope ?? "this_run", receipt);
    } catch {
      try {
        assertAccountScope(scope);
        setError(
          "We couldn't confirm this action. Retry the same action to check or save it once.",
        );
      } catch {
        /* A later account owns its own view. */
      }
    } finally {
      locked.current = false;
      try {
        assertAccountScope(scope);
        setBusy(false);
        refresh((v) => v + 1);
      } catch {
        /* Keep old completions fenced. */
      }
    }
  }
  const actionClass = buttonClass({ variant: "quiet" });
  const intents = (
    ownership === "unowned"
      ? [
          ["intended_buy", "Plan to buy"],
          ["intended_wishlist", "Save for later"],
        ]
      : [
          ["intended_play", "Playing tonight"],
          ["intended_wishlist", "Save for later"],
        ]
  ) as [EventKind, string][];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 max-sm:[&>a]:w-full max-sm:[&>button]:px-2">
        {leadingAction}
        {intents.map(([kind, label]) => (
          <button
            type="button"
            key={kind}
            className={actionClass}
            disabled={busy || !!retry || saved.has(kind)}
            onClick={() => void submit(kind)}
          >
            {label}
            {saved.has(kind) ? " · saved" : ""}
          </button>
        ))}
      </div>
      {ownership === "unknown" && (
        <p className="text-xs text-amber-200/90">
          Hyperion can&apos;t tell whether you own this. Check your libraries before buying.
        </p>
      )}
      {message && (
        <p role="status" className="text-sm text-emerald-300">
          {message}
        </p>
      )}
      {(error || retry) && (
        <div role="alert" className="space-y-1 text-sm text-amber-200">
          <p>{error || "An earlier action wasn't confirmed. Retry it to check or save it once."}</p>
          {retry && (
            <button
              type="button"
              className={`rounded underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background`}
              disabled={busy}
              onClick={() => void submit(retry!)}
            >
              Retry feedback
            </button>
          )}
        </div>
      )}
      <details className="group/more text-sm">
        <summary className="w-fit cursor-pointer list-none rounded px-1 text-slate-400 before:mr-1.5 before:inline-block before:transition-transform before:duration-200 before:content-['›'] hover:text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background group-open/more:before:rotate-90 [&::-webkit-details-marker]:hidden">
          More options
        </summary>
        <div className="mt-3 space-y-5 rounded-2xl border border-slate-800/80 p-4">
          <p className="text-xs text-slate-400">
            Plans stay in Hyperion; your store accounts stay unchanged.
          </p>
          <ReportedOutcome
            onReport={(kind) => void submit(kind)}
            disabled={busy || !!retry}
            saved={saved}
          />
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium text-slate-200">Skip for now</legend>
            <p className="text-xs text-slate-400">
              Skipping doesn&apos;t mark the game as disliked or change your interests. To rule it
              out for good, use the correction below.
            </p>
            <div className="flex flex-wrap items-end gap-3">
              <label className="space-y-1 text-sm text-slate-300">
                <span>Reason (optional)</span>
                <select
                  className={fieldClass}
                  disabled={busy || !!retry}
                  value={reason}
                  onChange={(e) => setReason(e.target.value as typeof reason)}
                >
                  <option value="">No reason</option>
                  {Object.entries(DISMISSAL_REASONS).map(([v, l]) => (
                    <option value={v} key={v}>
                      {l}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-sm text-slate-300">
                <span>Hide for</span>
                <select
                  className={fieldClass}
                  disabled={busy || !!retry}
                  value={dismissalScope}
                  onChange={(e) => setScope(e.target.value as DismissalScope)}
                >
                  <option value="this_run">This list only</option>
                  <option value="until_tomorrow">Until tomorrow</option>
                </select>
              </label>
              <button
                type="button"
                className={actionClass}
                disabled={busy || !!retry || saved.has("dismissed")}
                onClick={() => void submit("dismissed")}
              >
                Skip this pick
              </button>
            </div>
          </fieldset>
          {moreOptions}
        </div>
      </details>
    </div>
  );
}
