import { assertAccountScope, type AccountRequestScope } from "./api";

export const CONNECTED_HISTORY_CHANGED = "hyperion:connected-history-changed";

// Only a successful response for the active account may refresh its profile.
export function notifyConnectedHistoryChanged(scope: AccountRequestScope): void {
  assertAccountScope(scope);
  window.dispatchEvent(new CustomEvent(CONNECTED_HISTORY_CHANGED, { detail: scope }));
}
