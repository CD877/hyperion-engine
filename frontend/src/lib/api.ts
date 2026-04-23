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
