const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  const url = `${API_URL.replace(/\/$/, "")}${path.startsWith("/") ? path : `/${path}`}`;
  return fetch(url, { cache: "no-store", credentials: "include", ...init });
}

// --- CSRF ---
// The token is deterministic per session (HMAC over session_id), so we can
// fetch once and cache in module scope. If the session rotates, the mutating
// request will 403 and we'll re-fetch.
let _csrfToken: string | null = null;

async function fetchCsrfToken(): Promise<string> {
  const res = await apiFetch("/api/csrf");
  if (!res.ok) {
    throw new ApiError(res.status, "Not signed in. Connect your Steam account first.");
  }
  const data: { token: string } = await res.json();
  _csrfToken = data.token;
  return data.token;
}

async function getCsrfToken(): Promise<string> {
  if (_csrfToken) return _csrfToken;
  return fetchCsrfToken();
}

// --- Error type ---
export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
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

export interface Recommendation {
  app_id: number;
  name: string;
  cover_url: string;
  score: number;
  reasons: string[];
  hltb_main_hours: number | null;
  tags: string[];
  // Optional — only present once a scorer populates it (today: all three modes).
  // Clients that ignore it keep working unchanged.
  explanation?: Explanation;
}

export interface RecommendResponse {
  steam_id: number;
  mode: "similar" | "playstyle" | "mood";
  recommendations: Recommendation[];
}

export async function recommend(
  mode: "similar" | "playstyle" | "mood",
  limit = 10,
): Promise<RecommendResponse> {
  let token = await getCsrfToken();
  let res = await apiFetch("/recommend", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
    body: JSON.stringify({ mode, limit }),
  });

  // Retry once with a fresh token if CSRF failed (session may have rotated).
  if (res.status === 403) {
    _csrfToken = null;
    token = await getCsrfToken();
    res = await apiFetch("/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
      body: JSON.stringify({ mode, limit }),
    });
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // response wasn't JSON; keep default
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as RecommendResponse;
}

export interface NarrateResponse {
  mode: "similar" | "playstyle" | "mood";
  game_name: string;
  narrative: string;
}

export async function narrateRecommendation(rec: Recommendation, mode: "similar" | "playstyle" | "mood"): Promise<NarrateResponse> {
  const res = await csrfRequest("/recommend/narrate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode,
      game_name: rec.name,
      score: rec.score,
      reasons: rec.reasons,
      explanation: rec.explanation ?? {},
    }),
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // non-JSON
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as NarrateResponse;
}

// --- Profile ---
export interface ProfileResponse {
  steam_id: number;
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
  const res = await apiFetch("/profile");
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // non-JSON body
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as ProfileResponse;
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
  const res = await apiFetch("/exclusions");
  if (!res.ok) {
    throw new ApiError(res.status, `Request failed (${res.status})`);
  }
  return (await res.json()) as ExclusionsResponse;
}

async function csrfRequest(
  path: string,
  init: RequestInit,
): Promise<Response> {
  let token = await getCsrfToken();
  let res = await apiFetch(path, {
    ...init,
    headers: { ...(init.headers ?? {}), "X-CSRF-Token": token },
  });
  if (res.status === 403) {
    // Session may have rotated; refetch once.
    _csrfToken = null;
    token = await getCsrfToken();
    res = await apiFetch(path, {
      ...init,
      headers: { ...(init.headers ?? {}), "X-CSRF-Token": token },
    });
  }
  return res;
}

export async function addExclusion(
  app_id: number,
  opts?: { platform?: string; notes?: string },
): Promise<void> {
  const res = await csrfRequest("/exclusions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ app_id, ...opts }),
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // non-JSON
    }
    throw new ApiError(res.status, detail);
  }
}

export async function removeExclusion(app_id: number): Promise<void> {
  const res = await csrfRequest(`/exclusions/${app_id}`, { method: "DELETE" });
  if (!res.ok) {
    throw new ApiError(res.status, `Request failed (${res.status})`);
  }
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

export interface DecisionItem {
  app_id: number;
  igdb_game_id: number | null;
  name: string;
  cover_url: string;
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
  steam_id: number;
  source_mode: SourceMode;
  sections: DecisionSection[];
  items: DecisionItem[];
  notes: string[];
}

async function postWithCsrf<T>(path: string, body: unknown): Promise<T> {
  let token = await getCsrfToken();
  let res = await apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
    body: JSON.stringify(body),
  });

  // Retry once with a fresh token if CSRF failed (session may have rotated).
  if (res.status === 403) {
    _csrfToken = null;
    token = await getCsrfToken();
    res = await apiFetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
      body: JSON.stringify(body),
    });
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = (await res.json()) as { detail?: string };
      if (errBody.detail) detail = errBody.detail;
    } catch {
      // non-JSON body
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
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

export async function submitFeedback(
  payload: FeedbackPayload,
): Promise<FeedbackResponse> {
  return postWithCsrf<FeedbackResponse>("/recommend/feedback", payload);
}
