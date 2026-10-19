import type { CatalogPresentation } from "./catalog-display";
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function apiUrl(path: string): string {
  return `${API_URL.replace(/\/$/, "")}${path.startsWith("/") ? path : `/${path}`}`;
}

// Raw public transport remains available for health checks and legacy callers.
export function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  return fetch(apiUrl(path), { cache: "no-store", ...init, credentials: "include" });
}

export interface QuotaMetadata {
  unlimited?: boolean;
  limit: number;
  used: number;
  remaining: number;
  resets_at: string;
}
export interface NoEligibleMetadata {
  scope: "library" | "discovery" | "either";
  reason_code:
    | "membership_unknown"
    | "empty_library"
    | "no_usable_evidence"
    | "no_eligible_in_scope";
  reason: string;
  suggested_scope: "library" | "discovery" | "either" | null;
}
export class ApiError extends Error {
  quota?: QuotaMetadata;
  retryAfterSeconds?: number;
  noEligible?: NoEligibleMetadata;
  constructor(
    public status: number,
    message: string,
    public code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface AccountRequestScope {
  readonly accountIncarnation: string;
  readonly epoch: number;
}
export interface ClientAccountSession {
  accountIncarnation: string | null;
  epoch: number;
  checking: boolean;
}
let session: ClientAccountSession = { accountIncarnation: null, epoch: 0, checking: true };
let epochCounter = 0;
export function nextAccountEpoch(): number {
  return ++epochCounter;
}
const listeners = new Set<(reason: "expired" | "changed" | "logout") => void>();
type TokenEntry = { token?: string; pending?: Promise<string> };
const tokens = new Map<string, TokenEntry>();
const scopeKey = (scope: AccountRequestScope) => `${scope.accountIncarnation}:${scope.epoch}`;

export function setAccountSession(next: ClientAccountSession): void {
  if (next.accountIncarnation !== session.accountIncarnation || next.epoch !== session.epoch)
    tokens.clear();
  epochCounter = Math.max(epochCounter, next.epoch);
  session = { ...next };
}
export function subscribeClientSession(
  listener: (reason: "expired" | "changed" | "logout") => void,
): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
export function invalidateClientSession(
  reason: "expired" | "changed" | "logout" = "expired",
): void {
  tokens.clear();
  session = { accountIncarnation: null, epoch: nextAccountEpoch(), checking: false };
  listeners.forEach((listener) => listener(reason));
}
function legacyScope(): AccountRequestScope {
  if (!session.accountIncarnation) throw new ApiError(401, "Connect Steam to continue.");
  return { accountIncarnation: session.accountIncarnation, epoch: session.epoch };
}
export function assertAccountScope(scope: AccountRequestScope): void {
  if (
    !scope ||
    session.checking ||
    scope.epoch !== session.epoch ||
    scope.accountIncarnation !== session.accountIncarnation
  ) {
    throw new ApiError(
      409,
      "Your account changed. Please try again from the current page.",
      "account_context_changed",
    );
  }
}
async function responseError(res: Response): Promise<ApiError> {
  let code: string | undefined;
  let metadata: Record<string, unknown> | undefined;
  let message = `Request failed (${res.status}). Please try again.`;
  try {
    const body = await res.json();
    const detail = body.detail ?? body;
    if (typeof detail === "string") message = detail;
    else if (detail && typeof detail === "object") {
      metadata = detail;
      if (typeof detail.code === "string") code = detail.code;
      if (typeof detail.message === "string") message = detail.message;
    }
  } catch {
    /* Non-JSON errors retain safe fallback copy. */
  }
  const error = new ApiError(res.status, message, code);
  const q = metadata?.quota as Record<string, unknown> | undefined;
  if (
    code === "daily_refresh_quota_exceeded" &&
    q &&
    ["limit", "used", "remaining"].every(
      (k) => typeof q[k] === "number" && Number.isSafeInteger(q[k]) && Number(q[k]) >= 0,
    ) &&
    (q.unlimited === undefined || typeof q.unlimited === "boolean") &&
    typeof q.resets_at === "string" &&
    Number.isFinite(Date.parse(q.resets_at))
  )
    error.quota = q as unknown as QuotaMetadata;
  if (
    typeof metadata?.retry_after_seconds === "number" &&
    Number.isSafeInteger(metadata.retry_after_seconds) &&
    metadata.retry_after_seconds >= 0
  )
    error.retryAfterSeconds = metadata.retry_after_seconds;
  if (
    code === "no_eligible_candidates" &&
    metadata &&
    ["library", "discovery", "either"].includes(String(metadata.scope)) &&
    ["membership_unknown", "empty_library", "no_usable_evidence", "no_eligible_in_scope"].includes(
      String(metadata.reason_code),
    ) &&
    typeof metadata.reason === "string" &&
    (metadata.suggested_scope === null ||
      ["library", "discovery", "either"].includes(String(metadata.suggested_scope)))
  )
    error.noEligible = metadata as unknown as NoEligibleMetadata;
  return error;
}
function invalidateForError(error: ApiError, scope: AccountRequestScope): void {
  assertAccountScope(scope);
  if (error.status === 401) invalidateClientSession("expired");
  else if (error.code === "account_context_changed") invalidateClientSession("changed");
}
async function csrfToken(scope: AccountRequestScope): Promise<string> {
  assertAccountScope(scope);
  const key = scopeKey(scope);
  const cached = tokens.get(key);
  if (cached?.token) return cached.token;
  if (cached?.pending) return cached.pending;
  const entry: TokenEntry = {};
  const pending = (async () => {
    const res = await apiFetch("/api/csrf", {
      headers: { "X-Account-Incarnation": scope.accountIncarnation },
    });
    assertAccountScope(scope);
    if (!res.ok) {
      const error = await responseError(res);
      invalidateForError(error, scope);
      throw error;
    }
    const data: unknown = await res.json();
    assertAccountScope(scope);
    if (!data || typeof data !== "object" || !("token" in data) || typeof data.token !== "string")
      throw new ApiError(502, "Could not verify this session. Please try again.");
    entry.token = data.token;
    return data.token;
  })();
  entry.pending = pending;
  tokens.set(key, entry);
  try {
    return await pending;
  } catch (error) {
    if (tokens.get(key) === entry) tokens.delete(key);
    throw error;
  } finally {
    if (tokens.get(key) === entry) entry.pending = undefined;
  }
}

// New private callers MUST pass the immutable originating view/draft scope.
// Legacy adapters below keep their old signatures until U2/U3 replace their callers.
export async function accountRequest(
  path: string,
  init: RequestInit,
  scope: AccountRequestScope,
): Promise<Response> {
  assertAccountScope(scope);
  const method = (init.method ?? "GET").toUpperCase();
  const mutation = !["GET", "HEAD", "OPTIONS"].includes(method);
  const headers = new Headers(init.headers);
  headers.set("X-Account-Incarnation", scope.accountIncarnation);
  if (mutation) headers.set("X-CSRF-Token", await csrfToken(scope));
  assertAccountScope(scope);
  const send = () => {
    assertAccountScope(scope);
    return apiFetch(path, { ...init, method, headers });
  };
  let res = await send();
  assertAccountScope(scope);
  if (!res.ok) {
    let error = await responseError(res);
    assertAccountScope(scope);
    // Streams cannot be replayed; all in-app operations use immutable JSON strings.
    const replayable = init.body == null || typeof init.body === "string";
    if (mutation && replayable && error.status === 403 && error.code === "csrf_failed") {
      tokens.delete(scopeKey(scope));
      headers.set("X-CSRF-Token", await csrfToken(scope));
      assertAccountScope(scope);
      res = await send();
      assertAccountScope(scope);
      if (res.ok) return res;
      error = await responseError(res);
    }
    invalidateForError(error, scope);
    throw error;
  }
  return res;
}
export async function jsonRequest<T>(
  path: string,
  init: RequestInit,
  scope: AccountRequestScope,
): Promise<T> {
  const res = await accountRequest(path, init, scope);
  const data: T = res.status === 204 ? undefined : await res.json();
  assertAccountScope(scope);
  if (path === "/auth/logout" || (path === "/me" && init.method?.toUpperCase() === "DELETE"))
    invalidateClientSession("logout");
  return data;
}

// Bootstrap deliberately has no account assertion or automatic CSRF behavior.
export async function unscopedJsonRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await apiFetch(path, init);
  if (!res.ok) throw await responseError(res);
  return (await res.json()) as T;
}

// --- Recommend ---
export interface TraitContribution {
  name: string;
  fit: number;
  weight: number;
  weighted: number;
  label: string;
  detail: Record<string, unknown> | null;
}

export interface NeighbourRef {
  app_id: number | null;
  name: string;
  similarity: number;
  playtime_hours: number | null;
}

export interface ScoreAdjustment {
  name: string;
  factor: number;
  applied: boolean;
  reason: string;
}

export interface Explanation {
  mode: "similar" | "playstyle" | "mood";
  base_score: number;
  final_score: number;
  contributions: TraitContribution[];
  neighbours: NeighbourRef[];
  adjustments: ScoreAdjustment[];
}

export interface Recommendation extends CatalogPresentation {
  app_id: number;
  name: string;
  score: number;
  reasons: string[];
  hltb_main_hours: number | null;
  tags: string[];
  // Optional — only present once a scorer populates it (today: all three modes).
  // Clients that ignore it keep working unchanged.
  explanation?: Explanation;
}

export interface RecommendResponse {
  steam_id: string;
  mode: "similar" | "playstyle" | "mood";
  recommendations: Recommendation[];
}

export async function recommend(
  mode: "similar" | "playstyle" | "mood",
  limit = 10,
): Promise<RecommendResponse> {
  return jsonRequest<RecommendResponse>(
    "/recommend",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, limit }),
    },
    legacyScope(),
  );
}

export interface NarrateResponse {
  mode: "similar" | "playstyle" | "mood";
  game_name: string;
  narrative: string;
}

export async function narrateRecommendation(
  rec: Recommendation,
  mode: "similar" | "playstyle" | "mood",
): Promise<NarrateResponse> {
  return jsonRequest<NarrateResponse>(
    "/recommend/narrate",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode,
        game_name: rec.name,
        score: rec.score,
        reasons: rec.reasons,
        explanation: rec.explanation ?? {},
      }),
    },
    legacyScope(),
  );
}

// --- Profile ---
export interface ProfileResponse {
  steam_id: string;
  computed_at: string;
  games_owned: number;
  total_playtime_minutes: number;
  completionist: number;
  avg_session_hours: number;
  stickiness: number;
  recency_drift: number;
  difficulty_seeker: number;
  genre_fingerprint: Record<string, number>;
  session_profile: string;
  recent_session_profile: string;
  inferred_total_sessions: number;
  inferred_median_session_hours: number;
  inferred_p90_session_hours: number;
  binge_coefficient: number;
  achievement_velocity: number;
  weekday_distribution: number[];
  hour_distribution: number[];
  dominant_curve_shape: string;
}

export async function fetchProfile(): Promise<ProfileResponse> {
  return jsonRequest<ProfileResponse>("/profile", {}, legacyScope());
}

// --- Exclusions (cross-platform "already played" blocklist) ---
export interface Exclusion {
  app_id: number;
  name: string | null;
  cover_url: string | null;
  platform: string | null;
  notes: string | null;
  created_at: string;
}

export interface ExclusionsResponse {
  exclusions: Exclusion[];
}

export async function listExclusions(): Promise<ExclusionsResponse> {
  return jsonRequest<ExclusionsResponse>("/exclusions", {}, legacyScope());
}

export async function addExclusion(
  app_id: number,
  opts?: { platform?: string; notes?: string },
): Promise<void> {
  return jsonRequest<void>(
    "/exclusions",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ app_id, ...opts }),
    },
    legacyScope(),
  );
}

export async function removeExclusion(app_id: number): Promise<void> {
  return jsonRequest<void>(`/exclusions/${app_id}`, { method: "DELETE" }, legacyScope());
}

// --- Decision Report -------------------------------------------------------

export type Verdict =
  | "PLAY_NEXT"
  | "BUY_OR_WISHLIST"
  | "WAIT_FOR_SALE"
  | "LIKELY_BOUNCE"
  | "ALREADY_PLAYED_RISK";

export type Confidence = "LOW" | "MEDIUM" | "HIGH";

export type SourceMode = "similar" | "playstyle" | "mood" | "mixed";

export type UserAction =
  | "interested"
  | "not_interested"
  | "already_played_elsewhere"
  | "wishlisted"
  | "installed"
  | "played"
  | "good_pick"
  | "bad_pick";

export interface DecisionItem extends CatalogPresentation {
  app_id: number;
  igdb_game_id: number | null;
  name: string;
  cover_url: string | null;
  score: number;
  verdict: Verdict;
  confidence: Confidence;
  why_this_fits: string;
  risk: string | null;
  best_time_to_play: string | null;
  evidence_tags: string[];
  source_mode: SourceMode;
  rank: number;
}

export interface DecisionSection {
  verdict: Verdict;
  label: string;
  description: string;
  items: DecisionItem[];
}

export interface DecisionReportResponse {
  steam_id: string;
  source_mode: SourceMode;
  sections: DecisionSection[];
  items: DecisionItem[];
  notes: string[];
}

async function postWithCsrf<T>(path: string, body: unknown): Promise<T> {
  return jsonRequest<T>(
    path,
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    legacyScope(),
  );
}

export async function fetchDecisionReport(
  mode: SourceMode = "playstyle",
  limit_per_section = 5,
): Promise<DecisionReportResponse> {
  // `mixed` is server-side reserved; UI should pick one of the three real modes.
  const safeMode = mode === "mixed" ? "playstyle" : mode;
  return postWithCsrf<DecisionReportResponse>("/recommend/decision-report", {
    mode: safeMode,
    limit_per_section,
  });
}

export interface FeedbackPayload {
  app_id: number | null;
  igdb_game_id: number | null;
  mode: SourceMode;
  rank: number;
  score: number;
  verdict: Verdict;
  shown_reason: string;
  user_action: UserAction;
  feedback_note?: string | null;
}

export interface FeedbackResponse {
  id: number;
  created_at: string;
}

export async function submitFeedback(payload: FeedbackPayload): Promise<FeedbackResponse> {
  return postWithCsrf<FeedbackResponse>("/recommend/feedback", payload);
}
