import { type AccountRequestScope, jsonRequest } from "./api";
export type SyncState =
  | "never_synced"
  | "queued"
  | "running"
  | "succeeded"
  | "partial"
  | "blocked"
  | "failed";
export type StageState = "not_started" | "running" | "succeeded" | "partial" | "blocked" | "failed";
export type SyncErrorCode =
  | "private_or_unavailable"
  | "malformed_response"
  | "provider_rate_limited"
  | "provider_unavailable"
  | "credentials_unavailable"
  | "worker_lease_expired"
  | "profile_build_failed";
export interface InputVersions {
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
export interface SyncStage {
  status: StageState;
  last_attempt_at: string | null;
  last_success_at: string | null;
  error_code: SyncErrorCode | null;
  completed_count: number;
  total_count: number;
}
export interface SyncStatus {
  status: SyncState;
  job_id: string | null;
  requested_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  next_retry_at: string | null;
  last_success_at: string | null;
  stages: Record<"library" | "recent" | "achievements" | "profile", SyncStage>;
  profile_version: string | null;
  versions: InputVersions;
  freshness: "missing" | "fresh" | "stale" | "partial";
}
export interface SyncAccepted {
  job_id: string;
  status: SyncState;
  coalesced: boolean;
}
export function fetchSyncStatus(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<SyncStatus> {
  return jsonRequest("/sync/status", { signal }, scope);
}
export function startSync(scope: AccountRequestScope, requestId: string): Promise<SyncAccepted> {
  return jsonRequest(
    "/sync",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request_id: requestId }),
    },
    scope,
  );
}
