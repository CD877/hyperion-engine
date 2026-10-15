// This adapter clones the D-owned wire fixture. It never supplies production data.
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import { validateIdentity } from "@/lib/account-api";
import type { SyncStatus } from "@/lib/sync-api";
export { validateIdentity };
function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Expected contract object");
  return value as Record<string, unknown>;
}
const state = ["never_synced", "queued", "running", "succeeded", "partial", "blocked", "failed"];
const stageState = ["not_started", "running", "succeeded", "partial", "blocked", "failed"];
const errors = [
  "private_or_unavailable",
  "malformed_response",
  "provider_rate_limited",
  "provider_unavailable",
  "credentials_unavailable",
  "worker_lease_expired",
  "profile_build_failed",
];
function nullableString(value: unknown) {
  if (value !== null && typeof value !== "string") throw new Error("Expected nullable string");
}
function count(value: unknown) {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0)
    throw new Error("Expected nonnegative integer");
}
export function validateSyncStatus(value: unknown): SyncStatus {
  const s = record(value);
  if (
    !state.includes(String(s.status)) ||
    !["missing", "fresh", "stale", "partial"].includes(String(s.freshness))
  )
    throw new Error("Invalid sync enum");
  for (const key of [
    "job_id",
    "requested_at",
    "started_at",
    "finished_at",
    "next_retry_at",
    "last_success_at",
    "profile_version",
  ])
    nullableString(s[key]);
  const stages = record(s.stages);
  for (const key of ["library", "recent", "achievements", "profile"]) {
    const stage = record(stages[key]);
    if (
      !stageState.includes(String(stage.status)) ||
      (stage.error_code !== null && !errors.includes(String(stage.error_code)))
    )
      throw new Error("Invalid stage enum");
    for (const date of ["last_attempt_at", "last_success_at"]) nullableString(stage[date]);
    count(stage.completed_count);
    count(stage.total_count);
  }
  const versions = record(s.versions);
  for (const key of [
    "ingestion_revision",
    "preferences_revision",
    "declared_input_revision",
    "state_revision",
    "feedback_revision",
  ])
    count(versions[key]);
  if (typeof versions.catalog_version !== "string") throw new Error("Invalid catalog version");
  for (const key of ["profile_version", "builder_version", "policy_version"])
    nullableString(versions[key]);
  return value as SyncStatus;
}
export function identityFixture(overrides: Partial<ReturnType<typeof validateIdentity>> = {}) {
  return validateIdentity({ ...structuredClone(wire.identity), ...overrides });
}
export function syncFixture(overrides: Partial<SyncStatus> = {}): SyncStatus {
  return validateSyncStatus({ ...structuredClone(wire.sync_status), ...overrides });
}

export interface PreferencesFixture {
  revision: number;
  declared_input_revision: number;
  facet_weights: Record<string, number>;
  timezone: string | null;
  typical_available_minutes: 15 | 30 | 60 | 120 | null;
}
export interface GameStateFixture {
  app_id: number;
  revision: number;
  status:
    | "unknown"
    | "unplayed"
    | "playing"
    | "paused"
    | "completed"
    | "dropped"
    | "played_elsewhere";
  excluded: boolean;
  enjoyment: "enjoyed" | "not_for_me" | null;
  platform: string | null;
  note: string | null;
  source: "user_report";
}
function enumeration(value: unknown, allowed: readonly unknown[]) {
  if (!allowed.includes(value)) throw new Error("Invalid contract enum");
}
export function preferencesFixture(
  overrides: Partial<PreferencesFixture> = {},
): PreferencesFixture {
  const value = { ...structuredClone(wire.preferences), ...overrides };
  count(value.revision);
  count(value.declared_input_revision);
  nullableString(value.timezone);
  enumeration(value.typical_available_minutes, [null, 15, 30, 60, 120]);
  for (const weight of Object.values(record(value.facet_weights)))
    if (typeof weight !== "number" || !Number.isFinite(weight))
      throw new Error("Invalid facet weight");
  return value as PreferencesFixture;
}
export function gameStateFixture(overrides: Partial<GameStateFixture> = {}): GameStateFixture {
  const value = { ...structuredClone(wire.game_state), ...overrides };
  count(value.app_id);
  count(value.revision);
  enumeration(value.status, [
    "unknown",
    "unplayed",
    "playing",
    "paused",
    "completed",
    "dropped",
    "played_elsewhere",
  ]);
  enumeration(value.enjoyment, [null, "enjoyed", "not_for_me"]);
  enumeration(value.source, ["user_report"]);
  if (typeof value.excluded !== "boolean") throw new Error("Invalid exclusion");
  nullableString(value.platform);
  nullableString(value.note);
  return value as GameStateFixture;
}
// Check required producer fields recursively without projecting or flattening them.
function requiredShape(value: unknown, example: unknown): void {
  if (example === null) return;
  if (Array.isArray(example)) {
    if (!Array.isArray(value)) throw new Error("Expected contract array");
    if (example.length) for (const child of value) requiredShape(child, example[0]);
    return;
  }
  if (typeof example === "object") {
    const actual = record(value);
    for (const [key, child] of Object.entries(record(example))) {
      if (!(key in actual)) throw new Error(`Missing contract field ${key}`);
      requiredShape(actual[key], child);
    }
    return;
  }
  if (typeof value !== typeof example) throw new Error("Invalid contract field type");
}
// Preserve the envelope: immutable run, quota and freshness remain siblings.
export function runFixture(overrides: Partial<typeof wire.run> = {}): typeof wire.run {
  const value = { ...structuredClone(wire.run), ...overrides };
  requiredShape(value, wire.run);
  enumeration(value.run.mode, ["similar", "playstyle", "mood"]);
  enumeration(value.run.scope, ["library", "discovery", "either"]);
  enumeration(value.run.context.available_minutes, [null, 15, 30, 60, 120]);
  enumeration(value.run.context.energy, ["low", "medium", "high", "any"]);
  enumeration(value.run.context.social, ["solo", "coop", "competitive", "any"]);
  enumeration(value.run.context.discovery, ["familiar", "balanced", "adventurous"]);
  for (const item of value.run.items) enumeration(item.pool, ["owned", "unowned", "unknown"]);
  return value;
}
