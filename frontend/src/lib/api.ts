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
export interface Recommendation {
  app_id: number;
  name: string;
  cover_url: string;
  score: number;
  reasons: string[];
  hltb_main_hours: number | null;
  tags: string[];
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
