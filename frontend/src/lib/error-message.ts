import { ApiError } from "@/lib/api";

export const COULD_NOT_LOAD = "Hyperion couldn't load this. Try again.";
export const TOO_MANY_REQUESTS = "Too many requests. Wait a moment and try again.";
export const SESSION_ENDED = "Your session has ended. Connect Steam again.";

// Typed codes whose message is written for the person reading it, so it is kept.
const HUMAN_CODES = new Set([
  "account_context_changed",
  "account_context_required",
  "daily_refresh_quota_exceeded",
]);

// Maps any failure to text a person can act on. Never prints a status code or a
// backend detail string; only client-authored and typed account/quota messages pass.
export function userMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return COULD_NOT_LOAD;
  // A 409 carries its own wording only when it is typed; a bare one has fallback text.
  if (error.code && (error.status === 409 || HUMAN_CODES.has(error.code))) return error.message;
  if (error.status === 401) return SESSION_ENDED;
  if (error.status === 429) return TOO_MANY_REQUESTS;
  return COULD_NOT_LOAD;
}
