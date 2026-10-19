import { type AccountRequestScope, jsonRequest } from "./api";
export interface Observation {
  id: string;
  label: string;
  value: number | string | null;
  unit: string | null;
  source_class: "observed" | "declared" | "inferred" | "unknown" | "measured";
  sample_size: number;
  eligible_count: number | null;
  coverage: number | null;
  source: string;
  observed_at: string | null;
  time_coverage: { from: string | null; to: string | null };
  computation_version: string;
  limitations: string[];
}
export interface Interest {
  facet: string;
  source: "observed_play" | "explicit";
  supporting_title_count: number;
  evidence_ids: string[];
  title_examples?: string[];
}
export interface EvidenceProfile {
  steam_id: string;
  computed_at: string;
  profile_version: string;
  freshness: "missing" | "fresh" | "stale" | "partial";
  evidence: {
    schema_version: "evidence-v1";
    profile_version: string;
    observations: Observation[];
    interests: Interest[];
    unavailable: string[];
  };
}
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid evidence response");
  return value as Record<string, unknown>;
}
const strings = (v: unknown): v is string[] =>
  Array.isArray(v) && v.every((s) => typeof s === "string");
const count = (v: unknown) => typeof v === "number" && Number.isInteger(v) && v >= 0;
const stamp = (v: unknown) =>
  v === null || (typeof v === "string" && Number.isFinite(Date.parse(v)));
export function validateEvidenceProfile(value: unknown): EvidenceProfile {
  const p = object(value);
  const e = object(p.evidence);
  if (
    typeof p.steam_id !== "string" ||
    !/^\d+$/.test(p.steam_id) ||
    typeof p.computed_at !== "string" ||
    !stamp(p.computed_at) ||
    typeof p.profile_version !== "string" ||
    !["missing", "fresh", "stale", "partial"].includes(p.freshness as string) ||
    e.schema_version !== "evidence-v1" ||
    typeof e.profile_version !== "string" ||
    !strings(e.unavailable) ||
    !Array.isArray(e.observations) ||
    !Array.isArray(e.interests)
  )
    throw new Error("Invalid evidence response");
  for (const value of e.observations) {
    const o = object(value);
    const time = object(o.time_coverage);
    if (
      !["id", "label", "source", "computation_version"].every((k) => typeof o[k] === "string") ||
      !["observed", "declared", "inferred", "unknown", "measured"].includes(
        o.source_class as string,
      ) ||
      !(
        o.value === null ||
        typeof o.value === "string" ||
        (typeof o.value === "number" && Number.isFinite(o.value))
      ) ||
      !(o.unit === null || typeof o.unit === "string") ||
      !count(o.sample_size) ||
      !(o.eligible_count === null || count(o.eligible_count)) ||
      !(
        o.coverage === null ||
        (typeof o.coverage === "number" &&
          Number.isFinite(o.coverage) &&
          o.coverage >= 0 &&
          o.coverage <= 1)
      ) ||
      !stamp(o.observed_at) ||
      !stamp(time.from) ||
      !stamp(time.to) ||
      !strings(o.limitations)
    )
      throw new Error("Invalid evidence observation");
  }
  for (const value of e.interests) {
    const i = object(value);
    if (
      typeof i.facet !== "string" ||
      !["observed_play", "explicit"].includes(i.source as string) ||
      !count(i.supporting_title_count) ||
      !strings(i.evidence_ids) ||
      (i.title_examples !== undefined && !strings(i.title_examples))
    )
      throw new Error("Invalid evidence interest");
  }
  return value as EvidenceProfile;
}
export async function fetchEvidenceProfile(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<EvidenceProfile> {
  return validateEvidenceProfile(await jsonRequest<unknown>("/profile", { signal }, scope));
}
