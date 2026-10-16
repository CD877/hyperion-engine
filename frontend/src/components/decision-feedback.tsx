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
import { ReportedOutcome } from "./reported-outcome";
export interface DecisionFeedbackProps {
  runId: string;
  impressionId: string;
  appId: number;
  ownership: "owned" | "unowned" | "unknown";
  scope: AccountRequestScope;
  events?: readonly RunEvent[];
  onDismiss?: (impressionId: string, scope: DismissalScope, receipt: EventReceipt) => void;
}
export function DecisionFeedback({
  runId,
  impressionId,
  ownership,
  scope,
  events = [],
  onDismiss,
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
          ? "Saved in Hyperion. Your Steam wishlist has not changed."
          : kind.startsWith("intended_")
            ? "Plan saved. Tell us after you try it."
            : kind === "dismissed"
              ? "Dismissal saved. This does not mark the game as disliked."
              : "Your self-report was saved.",
      );
      if (kind === "dismissed") onDismiss?.(impressionId, op.payload.scope ?? "this_run", receipt);
    } catch {
      try {
        assertAccountScope(scope);
        setError(
          "We could not confirm this action. Retry the same action to check or save it once.",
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
  return (
    <div className="space-y-3 border-t border-slate-800 pt-3">
      <p className="text-xs text-slate-400">
        Plans are saved in Hyperion. Steam changes happen on Steam.
      </p>
      {ownership === "unknown" && (
        <p className="text-xs text-slate-400">
          Ownership is unknown. Check Steam before deciding to buy.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {(ownership === "unowned"
          ? [
              ["intended_buy", "Plan to buy"],
              ["intended_wishlist", "Save wishlist plan"],
            ]
          : [
              ["intended_play", "Playing tonight"],
              ["intended_wishlist", "Save wishlist plan"],
            ]
        ).map(([kind, label]) => (
          <button
            type="button"
            key={kind}
            className="rounded border border-slate-700 px-3 py-2 text-sm disabled:opacity-50"
            disabled={busy || !!retry || saved.has(kind as EventKind)}
            onClick={() => void submit(kind as EventKind)}
          >
            {label}
            {saved.has(kind as EventKind) ? " · plan saved" : ""}
          </button>
        ))}
      </div>
      <ReportedOutcome
        onReport={(kind) => void submit(kind)}
        disabled={busy || !!retry}
        saved={saved}
      />
      <details className="text-sm">
        <summary className="cursor-pointer">Skip this suggestion</summary>
        <p className="my-2 text-xs text-slate-400">
          This dismissal does not change genre preferences or enjoyment. Use the separate game
          correction for a permanent exclusion or “Not for me”.
        </p>
        <label className="block">
          Dismissal reason (optional)
          <select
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
        <label className="block">
          Dismissal scope
          <select
            disabled={busy || !!retry}
            value={dismissalScope}
            onChange={(e) => setScope(e.target.value as DismissalScope)}
          >
            <option value="this_run">Just this list</option>
            <option value="until_tomorrow">Until tomorrow</option>
          </select>
        </label>
        <button
          type="button"
          className="my-2 rounded border px-3 py-2 disabled:opacity-50"
          disabled={busy || !!retry || saved.has("dismissed")}
          onClick={() => void submit("dismissed")}
        >
          Not for me tonight
        </button>
      </details>
      {message && (
        <p role="status" className="text-xs text-emerald-300">
          {message}
        </p>
      )}
      {(error || retry) && (
        <div role="alert" className="text-xs text-amber-200">
          <p>{error || "An earlier action is unconfirmed. Retry it using the same event ID."}</p>
          {retry && (
            <button type="button" disabled={busy} onClick={() => void submit(retry!)}>
              Retry feedback
            </button>
          )}
        </div>
      )}
    </div>
  );
}
