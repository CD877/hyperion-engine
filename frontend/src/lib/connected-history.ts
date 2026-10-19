import { assertAccountScope, type AccountRequestScope } from "./api";

export const CONNECTED_HISTORY_CHANGED = "hyperion:connected-history-changed";
export const CONNECTOR_COMPLETED = "hyperion:connector-completed";
export type ConnectorPlatform = "steam" | "playstation" | "xbox" | "gog";
export interface ConnectorCompletion extends AccountRequestScope {
  platform: ConnectorPlatform;
  games: number;
  unlocks: number;
}

// Only a successful response for the active account may refresh its profile.
export function notifyConnectedHistoryChanged(scope: AccountRequestScope): void {
  assertAccountScope(scope);
  window.dispatchEvent(new CustomEvent(CONNECTED_HISTORY_CHANGED, { detail: scope }));
}

// One quiet acknowledgement per completed import, carrying the real delta.
export function notifyConnectorCompleted(
  scope: AccountRequestScope,
  completion: { platform: ConnectorPlatform; games: number; unlocks: number },
): void {
  assertAccountScope(scope);
  const detail: ConnectorCompletion = {
    accountIncarnation: scope.accountIncarnation,
    epoch: scope.epoch,
    ...completion,
  };
  window.dispatchEvent(new CustomEvent(CONNECTOR_COMPLETED, { detail }));
}
