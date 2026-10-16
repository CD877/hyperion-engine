import {
  accountRequest,
  ApiError,
  assertAccountScope,
  invalidateClientSession,
  type AccountRequestScope,
} from "./api";
function assertCurrent(scope: AccountRequestScope, signal?: AbortSignal) {
  signal?.throwIfAborted();
  assertAccountScope(scope);
}
export async function exportMyData(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Blob> {
  assertCurrent(scope, signal);
  const response = await accountRequest("/me/export", { signal, cache: "no-store" }, scope);
  if (response.headers.get("Content-Type")?.split(";")[0].trim() !== "application/json")
    throw new ApiError(502, "The private export could not be downloaded. Please try again.");
  const blob = await response.blob();
  // A stream can finish after sign-out or another account's bootstrap.
  assertCurrent(scope, signal);
  return blob;
}
export async function deleteMyData(
  scope: AccountRequestScope,
  signal?: AbortSignal,
  onDeleted?: () => void,
): Promise<void> {
  assertCurrent(scope, signal);
  const response = await accountRequest(
    "/me",
    { method: "DELETE", signal, cache: "no-store" },
    scope,
  );
  if (response.status !== 204)
    throw new ApiError(502, "Deletion was not confirmed. Please check and try again.");
  assertCurrent(scope, signal);
  // Keep clearing and the completion callback in one synchronous, scope-checked step.
  // Awaiting again between them could let an old action navigate a newer account.
  invalidateClientSession("logout");
  onDeleted?.();
}
