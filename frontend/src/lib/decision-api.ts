import {
  assertAccountScope,
  jsonRequest,
  subscribeClientSession,
  type AccountRequestScope,
  type QuotaMetadata,
} from "./api";
import { validCatalogKey, type CatalogPresentation } from "./catalog-display";
import { HYPERION_GAME_ID, HYPERION_RELEASE_ID } from "./hyperion-ids";
import type { AvailableMinutes } from "./preferences-api";
export type Mode = "similar" | "playstyle" | "mood";
export type Scope = "library" | "discovery" | "either";
export type Platform = "all" | "playstation" | "pc";
export interface DecisionContext {
  platform?: Platform;
  available_minutes: AvailableMinutes;
  energy: "any" | "low" | "medium" | "high";
  social: "any" | "solo" | "coop" | "competitive";
  discovery: "familiar" | "balanced" | "adventurous";
}
export interface RunSelection {
  mode: Mode;
  scope: Scope;
  context: DecisionContext;
}
export interface CreateRunRequest extends RunSelection {
  request_id: string;
  force_refresh: boolean;
}
export interface ContextAssessment {
  field: keyof DecisionContext;
  requested_value: string | number | null;
  status: "assessed" | "not_assessed" | "conflict";
  reason: string;
  evidence_ids: string[];
}
export interface RunItem extends CatalogPresentation {
  impression_id: string;
  app_id: number;
  name: string;
  rank: number;
  pool: "owned" | "unowned" | "unknown";
  ownership_label: string;
  verdict: string | null;
  shown_reason: string;
  reasons: string[];
  explanation: Record<string, unknown>;
  section: string | null;
  context_assessments: ContextAssessment[];
}
export interface RunVersions {
  ingestion_revision: number;
  preferences_revision: number;
  declared_input_revision: number;
  state_revision: number;
  feedback_revision: number;
  catalog_version: string;
  profile_version: string | null;
  builder_version: string | null;
  policy_version: string | null;
}
export interface SavedRun extends RunSelection {
  run_id: string;
  created_at: string;
  as_of: string;
  versions: RunVersions;
  items: RunItem[];
  lead: RunItem | null;
  alternatives: RunItem[];
  owned: RunItem[];
  discovery: RunItem[];
  unknown: RunItem[];
  notes: string[];
  context_assessments: ContextAssessment[];
}
export type QuotaOut = QuotaMetadata;
export const STALE_REASONS = [
  "account_changed",
  "profile_changed",
  "catalog_changed",
  "policy_changed",
  "preferences_changed",
  "game_state_changed",
  "as_of_day_changed",
  "dismissal_changed",
] as const;
// Hyperion-owned identities. A catalog alias is Hyperion's internal key, never a
// Sony ID, and no store URL is ever built from these values.
export interface ProviderReference {
  provider: "steam" | "playstation";
  namespace: "app_id" | "hyperion_catalog_alias" | "product_id";
  external_id: string;
}
export interface ReleaseIdentity {
  hyperion_release_id: string;
  name: string;
  platforms: ("PC" | "PS4" | "PS5")[];
  provider_references: ProviderReference[];
}
export interface CatalogIdentity {
  hyperion_game_id: string;
  releases: ReleaseIdentity[];
  legacy_app_ids: number[];
}
export interface RunEnvelope {
  run: SavedRun;
  quota: QuotaOut;
  freshness: { matches_current_inputs: boolean; stale_reasons: (typeof STALE_REASONS)[number][] };
  // Live display lookup of evidence-cited titles (decimal app_id keys). Optional:
  // older responses omit it, and a missing entry means no verified title exists.
  cited_titles?: Record<string, string>;
  // Live Hyperion identities of the issued items (decimal app_id keys). Optional
  // like cited_titles; a missing entry means no assigned identity.
  catalog_identities?: Record<string, CatalogIdentity>;
  // Up to three games to ask about (little play, long idle), chosen when the report is
  // read. Optional like the lookups above; never an input to the picks.
  quick_check?: QuickCheckItem[];
}
export interface QuickCheckItem {
  app_id: number;
  name: string;
  hours: number;
}
const REFERENCE_PATTERNS: Record<string, RegExp> = {
  "steam:app_id": /^[1-9][0-9]{0,9}$/,
  "playstation:hyperion_catalog_alias": /^playstation:[a-z0-9]+(?:-[a-z0-9]+)*$/,
  "playstation:product_id": /^[A-Z]{2}[0-9]{4}-(?:CUSA|PPSA)[0-9]{5}_[0-9]{2}-[A-Z0-9]{16}$/,
};
const CATALOG_KEY = /^-?[1-9][0-9]{0,15}$/;
export const DEFAULT_SELECTION: RunSelection = {
  mode: "playstyle",
  scope: "library",
  context: {
    available_minutes: null,
    energy: "any",
    social: "any",
    discovery: "balanced",
    platform: "all",
  },
};
export function validRunId(value: unknown): value is string {
  return (
    typeof value === "string" &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
  );
}
const object = (v: unknown): Record<string, unknown> => {
  if (!v || typeof v !== "object" || Array.isArray(v))
    throw new Error("Invalid saved decision response");
  return v as Record<string, unknown>;
};
const strings = (v: unknown): v is string[] =>
  Array.isArray(v) && v.every((x) => typeof x === "string");
const count = (v: unknown) => typeof v === "number" && Number.isSafeInteger(v) && v >= 0;
const stamp = (v: unknown) => typeof v === "string" && Number.isFinite(Date.parse(v));
function catalogIdentity(raw: unknown, appId: number) {
  const identity = object(raw);
  if (
    typeof identity.hyperion_game_id !== "string" ||
    !HYPERION_GAME_ID.test(identity.hyperion_game_id) ||
    !Array.isArray(identity.legacy_app_ids) ||
    identity.legacy_app_ids.length > 50 ||
    !identity.legacy_app_ids.every(validCatalogKey) ||
    !identity.legacy_app_ids.includes(appId) ||
    !Array.isArray(identity.releases) ||
    identity.releases.length > 24
  )
    throw new Error("Invalid catalog identity");
  for (const rawRelease of identity.releases) {
    const release = object(rawRelease);
    if (
      typeof release.hyperion_release_id !== "string" ||
      !HYPERION_RELEASE_ID.test(release.hyperion_release_id) ||
      typeof release.name !== "string" ||
      !release.name.trim() ||
      !Array.isArray(release.platforms) ||
      release.platforms.length === 0 ||
      !release.platforms.every((p) => ["PC", "PS4", "PS5"].includes(String(p))) ||
      !Array.isArray(release.provider_references) ||
      release.provider_references.length > 16
    )
      throw new Error("Invalid catalog release");
    for (const rawReference of release.provider_references) {
      const reference = object(rawReference);
      const pattern =
        REFERENCE_PATTERNS[`${String(reference.provider)}:${String(reference.namespace)}`];
      if (
        !pattern ||
        typeof reference.external_id !== "string" ||
        !pattern.test(reference.external_id)
      )
        throw new Error("Invalid provider reference");
    }
  }
}
function assessments(v: unknown) {
  if (!Array.isArray(v)) throw new Error("Invalid context assessment");
  for (const raw of v) {
    const a = object(raw);
    if (
      !["available_minutes", "energy", "social", "discovery", "platform"].includes(
        String(a.field),
      ) ||
      !["assessed", "not_assessed", "conflict"].includes(String(a.status)) ||
      typeof a.reason !== "string" ||
      !strings(a.evidence_ids) ||
      !(
        a.requested_value === null ||
        typeof a.requested_value === "string" ||
        typeof a.requested_value === "number"
      )
    )
      throw new Error("Invalid context assessment");
  }
}
export function selectionKey(s: RunSelection): string {
  return JSON.stringify([
    s.mode,
    s.scope,
    s.context.available_minutes,
    s.context.energy,
    s.context.social,
    s.context.discovery,
    ...(s.context.platform && s.context.platform !== "all" ? [s.context.platform] : []),
  ]);
}
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object")
    return `{${Object.entries(value)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([k, v]) => `${JSON.stringify(k)}:${canonical(v)}`)
      .join(",")}}`;
  return JSON.stringify(value);
}
export function validateRunEnvelope(value: unknown): RunEnvelope {
  const e = object(value),
    r = object(e.run),
    q = object(e.quota),
    f = object(e.freshness),
    c = object(r.context),
    v = object(r.versions);
  if (
    !validRunId(r.run_id) ||
    !stamp(r.created_at) ||
    !stamp(r.as_of) ||
    !["similar", "playstyle", "mood"].includes(String(r.mode)) ||
    !["library", "discovery", "either"].includes(String(r.scope)) ||
    ![null, 15, 30, 60, 120].includes(c.available_minutes as AvailableMinutes) ||
    !["any", "low", "medium", "high"].includes(String(c.energy)) ||
    !["any", "solo", "coop", "competitive"].includes(String(c.social)) ||
    !["familiar", "balanced", "adventurous"].includes(String(c.discovery)) ||
    (c.platform !== undefined && !["all", "playstation", "pc"].includes(String(c.platform))) ||
    !strings(r.notes) ||
    !["limit", "used", "remaining"].every((k) => count(q[k])) ||
    (q.unlimited !== undefined && typeof q.unlimited !== "boolean") ||
    !stamp(q.resets_at) ||
    typeof f.matches_current_inputs !== "boolean" ||
    !strings(f.stale_reasons) ||
    !f.stale_reasons.every((x) => STALE_REASONS.includes(x as (typeof STALE_REASONS)[number]))
  )
    throw new Error("Invalid saved decision response");
  if (
    ![
      "ingestion_revision",
      "preferences_revision",
      "declared_input_revision",
      "state_revision",
      "feedback_revision",
    ].every((k) => count(v[k])) ||
    typeof v.catalog_version !== "string" ||
    !["profile_version", "builder_version", "policy_version"].every(
      (k) => v[k] === null || typeof v[k] === "string",
    )
  )
    throw new Error("Invalid saved decision versions");
  if (e.cited_titles !== undefined) {
    const titles = object(e.cited_titles);
    if (
      Object.keys(titles).length > 500 ||
      !Object.entries(titles).every(
        ([key, name]) =>
          /^-?[1-9][0-9]{0,15}$/.test(key) &&
          validCatalogKey(Number(key)) &&
          typeof name === "string",
      )
    )
      throw new Error("Invalid cited titles");
  }
  if (e.catalog_identities !== undefined) {
    const identities = object(e.catalog_identities);
    if (Object.keys(identities).length > 500) throw new Error("Invalid catalog identities");
    for (const [key, value] of Object.entries(identities)) {
      if (!CATALOG_KEY.test(key) || !validCatalogKey(Number(key)))
        throw new Error("Invalid catalog identities");
      catalogIdentity(value, Number(key));
    }
  }
  if (e.quick_check !== undefined) {
    if (!Array.isArray(e.quick_check) || e.quick_check.length > 3)
      throw new Error("Invalid quick check");
    const asked = new Set<number>();
    for (const raw of e.quick_check) {
      const q = object(raw);
      if (
        !validCatalogKey(q.app_id) ||
        asked.has(q.app_id) ||
        typeof q.name !== "string" ||
        typeof q.hours !== "number" ||
        !Number.isFinite(q.hours) ||
        q.hours <= 0
      )
        throw new Error("Invalid quick check");
      asked.add(q.app_id);
    }
  }
  assessments(r.context_assessments);
  if (!Array.isArray(r.items) || r.items.length > 24)
    throw new Error("Invalid saved decision items");
  const items = new Map<number, Record<string, unknown>>();
  const impressions = new Set<string>();
  for (const raw of r.items) {
    const i = object(raw);
    if (
      !validCatalogKey(i.app_id) ||
      (Number(i.app_id) < 0 &&
        (typeof i.catalog_id !== "string" ||
          !/^playstation:[a-z0-9][a-z0-9._-]*$/i.test(i.catalog_id))) ||
      (i.catalog_id !== undefined && i.catalog_id !== null && typeof i.catalog_id !== "string") ||
      (i.platforms !== undefined && !strings(i.platforms)) ||
      (i.cover_url !== undefined && i.cover_url !== null && typeof i.cover_url !== "string") ||
      (i.steam_app_id !== undefined &&
        i.steam_app_id !== null &&
        (!validCatalogKey(i.steam_app_id) || i.steam_app_id < 0 || Number(i.app_id) < 0)) ||
      (i.store_links !== undefined &&
        (!Array.isArray(i.store_links) ||
          !i.store_links.every((raw) => {
            const link = object(raw);
            return (
              ["steam", "playstation"].includes(String(link.provider)) &&
              typeof link.url === "string"
            );
          }))) ||
      !validRunId(i.impression_id) ||
      typeof i.name !== "string" ||
      !count(i.rank) ||
      !["owned", "unowned", "unknown"].includes(String(i.pool)) ||
      typeof i.ownership_label !== "string" ||
      typeof i.shown_reason !== "string" ||
      !strings(i.reasons) ||
      !(i.verdict === null || typeof i.verdict === "string") ||
      !(i.section === null || typeof i.section === "string") ||
      items.has(i.app_id as number) ||
      impressions.has(i.impression_id)
    )
      throw new Error("Invalid saved decision item");
    object(i.explanation);
    assessments(i.context_assessments);
    items.set(i.app_id as number, i);
    impressions.add(i.impression_id);
  }
  const linked = (raw: unknown) => {
    const i = object(raw),
      original = items.get(i.app_id as number);
    if (!original || canonical(original) !== canonical(i))
      throw new Error("Invalid saved decision reference");
  };
  if (r.lead !== null) linked(r.lead);
  for (const key of ["alternatives", "owned", "discovery", "unknown"]) {
    const list = r[key];
    if (!Array.isArray(list) || list.length > (key === "alternatives" ? 2 : 12))
      throw new Error("Invalid saved decision choices");
    list.forEach(linked);
  }
  return {
    ...e,
    run: { ...r, context: { ...c, platform: c.platform ?? "all" } },
  } as unknown as RunEnvelope;
}
export async function getCurrentRun(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<RunEnvelope> {
  return validateRunEnvelope(
    await jsonRequest<unknown>("/recommend/runs/current", { signal }, scope),
  );
}
export async function getRun(
  runId: string,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<RunEnvelope> {
  if (!validRunId(runId)) throw new Error("Invalid saved report link");
  return validateRunEnvelope(
    await jsonRequest<unknown>(`/recommend/runs/${runId}`, { signal }, scope),
  );
}
export async function createRun(
  request: CreateRunRequest,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<RunEnvelope> {
  return validateRunEnvelope(
    await jsonRequest<unknown>(
      "/recommend/runs",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...request,
          context: { ...request.context, platform: request.context.platform ?? "all" },
        }),
        signal,
      },
      scope,
    ),
  );
}
export interface RunOperation {
  readonly request: CreateRunRequest;
  readonly scope: AccountRequestScope;
  pending?: Promise<RunEnvelope>;
}
const operations = new Map<string, RunOperation>();
subscribeClientSession(() => operations.clear());
let operationScope = "";
export function runOperation(
  selection: RunSelection,
  scope: AccountRequestScope,
  intent: string,
  forceRefresh = false,
): RunOperation {
  assertAccountScope(scope);
  const own = `${scope.accountIncarnation}:${scope.epoch}`;
  if (operationScope !== own) {
    operations.clear();
    operationScope = own;
  }
  const key = `${own}:${intent}:${forceRefresh}:${selectionKey(selection)}`;
  let op = operations.get(key);
  if (!op) {
    op = {
      scope: Object.freeze({ ...scope }),
      request: Object.freeze({
        ...selection,
        context: Object.freeze({
          ...selection.context,
          platform: selection.context.platform ?? "all",
        }),
        request_id: crypto.randomUUID(),
        force_refresh: forceRefresh,
      }),
    };
    operations.set(key, op);
  }
  return op;
}
export async function executeRunOperation(
  op: RunOperation,
  scope: AccountRequestScope,
): Promise<RunEnvelope> {
  assertAccountScope(scope);
  if (op.scope.accountIncarnation !== scope.accountIncarnation || op.scope.epoch !== scope.epoch)
    throw new Error("The saved decision belongs to a previous account view.");
  if (!op.pending) {
    const pending = createRun(op.request, op.scope);
    op.pending = pending;
    void pending
      .finally(() => {
        if (op.pending === pending) op.pending = undefined;
      })
      .catch(() => {});
  }
  return op.pending;
}
