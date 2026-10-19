import {
  assertAccountScope,
  jsonRequest,
  subscribeClientSession,
  type AccountRequestScope,
} from "./api";
import { validRunId, type SavedRun } from "./decision-api";
export const EVENT_KINDS = [
  "impression_visible",
  "why_opened",
  "store_opened",
  "dismissed",
  "intended_play",
  "intended_buy",
  "intended_wishlist",
  "started_reported",
  "enjoyed_reported",
  "returned_reported",
  "bought_reported",
  "wishlisted_reported",
] as const;
export type EventKind = (typeof EVENT_KINDS)[number];
export const DISMISSAL_REASONS = {
  not_tonight: "Not tonight",
  not_interested: "Not interested",
  wrong_subgenre: "Wrong subgenre",
  wrong_combat_style: "Wrong combat style",
  too_old: "Too old",
  already_known: "Already known",
  already_played_elsewhere: "Already played elsewhere",
  other: "Other",
} as const;
export type DismissalScope = "this_run" | "until_tomorrow";
export interface EventPayload {
  event_id: string;
  impression_id: string;
  kind: EventKind;
  note?: string | null;
  reason?: keyof typeof DISMISSAL_REASONS | null;
  scope?: DismissalScope;
}
export interface EventReceipt {
  event_id: string;
  recorded_at: string;
  expires_at: string | null;
}
export interface RunEvent extends EventReceipt {
  run_id: string;
  impression_id: string;
  app_id: number;
  kind: EventKind;
  source: "client_interaction" | "user_report";
  note: string | null;
  reason: keyof typeof DISMISSAL_REASONS | null;
  scope: DismissalScope | null;
}
const stamp = (v: unknown) => typeof v === "string" && Number.isFinite(Date.parse(v));
const record = (v: unknown): Record<string, unknown> => {
  if (!v || typeof v !== "object" || Array.isArray(v)) throw new Error("Invalid event response");
  return v as Record<string, unknown>;
};
function validatePayload(p: EventPayload): EventPayload {
  if (
    !validRunId(p.event_id) ||
    !validRunId(p.impression_id) ||
    !EVENT_KINDS.includes(p.kind) ||
    Object.keys(p).some(
      (k) => !["event_id", "impression_id", "kind", "note", "reason", "scope"].includes(k),
    ) ||
    (p.note != null && (typeof p.note !== "string" || p.note.length > 500))
  )
    throw new Error("Invalid event request");
  if (p.kind !== "dismissed" && ("reason" in p || "scope" in p))
    throw new Error("Only dismissals have a reason or scope");
  if (
    (p.reason != null && !Object.hasOwn(DISMISSAL_REASONS, p.reason)) ||
    (p.scope !== undefined && !["this_run", "until_tomorrow"].includes(p.scope))
  )
    throw new Error("Invalid dismissal");
  return p;
}
function receipt(value: unknown): EventReceipt {
  const r = record(value);
  if (
    !validRunId(r.event_id) ||
    !stamp(r.recorded_at) ||
    !(r.expires_at === null || stamp(r.expires_at))
  )
    throw new Error("Invalid event receipt");
  return value as EventReceipt;
}
export async function submitRunEvent(
  runId: string,
  payload: EventPayload,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<EventReceipt> {
  if (!validRunId(runId)) throw new Error("Invalid run ID");
  const result = receipt(
    await jsonRequest<unknown>(
      `/recommend/runs/${runId}/events`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validatePayload(payload)),
        signal,
      },
      scope,
    ),
  );
  if (
    result.event_id !== payload.event_id ||
    (payload.kind === "dismissed" &&
      payload.scope === "until_tomorrow" &&
      result.expires_at === null)
  )
    throw new Error("Invalid event receipt identity or expiry");
  return result;
}
export async function fetchRunEvents(
  runId: string,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<RunEvent[]> {
  if (!validRunId(runId)) throw new Error("Invalid run ID");
  const summary = record(
    await jsonRequest<unknown>(`/recommend/runs/${runId}/events`, { signal }, scope),
  );
  if (summary.run_id !== runId || !Array.isArray(summary.events))
    throw new Error("Invalid event history");
  const seen = new Set<string>();
  for (const raw of summary.events) {
    const e = record(raw);
    receipt(e);
    if (
      e.run_id !== runId ||
      !validRunId(e.impression_id) ||
      !Number.isSafeInteger(e.app_id) ||
      Number(e.app_id) === 0 ||
      !EVENT_KINDS.includes(e.kind as EventKind) ||
      !["client_interaction", "user_report"].includes(String(e.source)) ||
      !(e.note === null || typeof e.note === "string") ||
      !(e.reason === null || Object.hasOwn(DISMISSAL_REASONS, String(e.reason))) ||
      ![null, "this_run", "until_tomorrow"].includes(e.scope as DismissalScope | null) ||
      (e.kind !== "dismissed" && (e.reason !== null || e.scope !== null)) ||
      (e.scope === "until_tomorrow" && e.expires_at === null) ||
      seen.has(String(e.event_id))
    )
      throw new Error("Invalid event history");
    seen.add(String(e.event_id));
  }
  return summary.events as RunEvent[];
}
export interface FeedbackOperation {
  readonly runId: string;
  readonly payload: Readonly<EventPayload>;
  readonly scope: AccountRequestScope;
  pending?: Promise<EventReceipt>;
  receipt?: EventReceipt;
  attempts: number;
}
const operations = new Map<string, FeedbackOperation>();
subscribeClientSession(() => operations.clear());
export function feedbackOperation(
  runId: string,
  impressionId: string,
  kind: EventKind,
  scope: AccountRequestScope,
  dismissal?: { reason?: EventPayload["reason"]; scope: DismissalScope },
): FeedbackOperation {
  assertAccountScope(scope);
  const key = JSON.stringify([scope.accountIncarnation, scope.epoch, runId, impressionId, kind]);
  let op = operations.get(key);
  if (op?.receipt?.expires_at && Date.parse(op.receipt.expires_at) <= Date.now()) {
    operations.delete(key);
    op = undefined;
  }
  if (!op) {
    op = {
      runId,
      scope: Object.freeze({ ...scope }),
      payload: Object.freeze({
        event_id: crypto.randomUUID(),
        impression_id: impressionId,
        kind,
        ...(kind === "dismissed" ? (dismissal ?? { scope: "this_run" as const }) : {}),
      }),
      attempts: 0,
    };
    operations.set(key, op);
  }
  return op;
}
export async function executeFeedbackOperation(
  op: FeedbackOperation,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<EventReceipt> {
  assertAccountScope(scope);
  if (scope.accountIncarnation !== op.scope.accountIncarnation || scope.epoch !== op.scope.epoch)
    throw new Error("This action belongs to an earlier account view.");
  if (op.receipt) return op.receipt;
  if (!op.pending) {
    op.attempts++;
    const request = submitRunEvent(op.runId, op.payload, op.scope, signal).then((result) => {
      assertAccountScope(op.scope);
      op.receipt = result;
      return result;
    });
    op.pending = request;
    void request
      .finally(() => {
        if (op.pending === request) op.pending = undefined;
      })
      .catch(() => {});
  }
  return op.pending;
}
// A derived view only. The saved run and all original impressions remain immutable.
export function projectRun(run: SavedRun, events: readonly RunEvent[], now = Date.now()): SavedRun {
  const hidden = new Set(
    events
      .filter(
        (e) =>
          e.run_id === run.run_id &&
          e.kind === "dismissed" &&
          (e.scope === "this_run" ||
            (e.scope === "until_tomorrow" &&
              e.expires_at !== null &&
              Date.parse(e.expires_at) > now)),
      )
      .map((e) => e.impression_id),
  );
  const eligible = run.items.filter((i) => !hidden.has(i.impression_id));
  const lead =
    run.lead && !hidden.has(run.lead.impression_id)
      ? run.lead
      : run.lead
        ? (eligible[0] ?? null)
        : null;
  const alternatives = run.alternatives.filter(
    (i) => !hidden.has(i.impression_id) && i.impression_id !== lead?.impression_id,
  );
  for (const item of eligible)
    if (
      alternatives.length < run.alternatives.length &&
      item.impression_id !== lead?.impression_id &&
      !alternatives.some((i) => i.impression_id === item.impression_id)
    )
      alternatives.push(item);
  const keep = (items: SavedRun["items"]) => items.filter((i) => !hidden.has(i.impression_id));
  return {
    ...run,
    items: eligible,
    lead,
    alternatives,
    owned: keep(run.owned),
    discovery: keep(run.discovery),
    unknown: keep(run.unknown),
  };
}
export function expiryLabel(expiresAt: string, timezone: string | null): string {
  let zone = timezone ?? "UTC";
  try {
    new Intl.DateTimeFormat("en-GB", { timeZone: zone });
  } catch {
    zone = "UTC";
  }
  return `${new Intl.DateTimeFormat("en-GB", { timeZone: zone, dateStyle: "medium", timeStyle: "short" }).format(new Date(expiresAt))} (${zone})`;
}

export function existingFeedbackOperation(
  runId: string,
  impressionId: string,
  kind: EventKind,
  scope: AccountRequestScope,
): FeedbackOperation | undefined {
  assertAccountScope(scope);
  const op = operations.get(
    JSON.stringify([scope.accountIncarnation, scope.epoch, runId, impressionId, kind]),
  );
  return op?.receipt?.expires_at && Date.parse(op.receipt.expires_at) <= Date.now()
    ? undefined
    : op;
}
