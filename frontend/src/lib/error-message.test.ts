import { expect, it } from "vitest";
import { ApiError } from "@/lib/api";
import { COULD_NOT_LOAD, SESSION_ENDED, TOO_MANY_REQUESTS, userMessage } from "@/lib/error-message";

it("maps offline and server failures to one plain sentence", () => {
  expect(userMessage(new TypeError("offline"))).toBe(COULD_NOT_LOAD);
  expect(userMessage(new ApiError(500, "Request failed (500). Please try again."))).toBe(
    COULD_NOT_LOAD,
  );
  expect(userMessage(new ApiError(503, "upstream exploded: trace 42"))).toBe(COULD_NOT_LOAD);
  expect(userMessage(new ApiError(404, "Not Found"))).toBe(COULD_NOT_LOAD);
});

it("maps 429 and 401 by status", () => {
  expect(userMessage(new ApiError(429, "slow down"))).toBe(TOO_MANY_REQUESTS);
  expect(userMessage(new ApiError(401, "Connect Steam to continue."))).toBe(SESSION_ENDED);
});

it("keeps already-human 409 and typed account or quota messages", () => {
  const changed = new ApiError(
    409,
    "Your account changed. Please try again from the current page.",
    "account_context_changed",
  );
  expect(userMessage(changed)).toBe(changed.message);
  expect(userMessage(new ApiError(409, "Your inputs changed.", "inputs_changed"))).toBe(
    "Your inputs changed.",
  );
  const quota = new ApiError(
    429,
    "You have used today's refreshes.",
    "daily_refresh_quota_exceeded",
  );
  expect(userMessage(quota)).toBe(quota.message);
});

it("never includes a status code or backend text", () => {
  const text = userMessage(new ApiError(500, "IntegrityError at /recommend/runs"));
  expect(text).not.toMatch(/\d{3}|Integrity|recommend/);
  expect(userMessage(new ApiError(409, "Request failed (409). Please try again."))).toBe(
    COULD_NOT_LOAD,
  );
});
