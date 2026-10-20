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
// `quiet` marks an additive change (an import or sync that settled): the profile keeps
// showing while it refreshes. Anything else, such as a disconnect, clears it first so
// removed history never stays on screen.
export function notifyConnectedHistoryChanged(
  scope: AccountRequestScope,
  options: { quiet?: boolean } = {},
): void {
  assertAccountScope(scope);
  const detail = options.quiet ? { ...scope, quiet: true } : scope;
  window.dispatchEvent(new CustomEvent(CONNECTED_HISTORY_CHANGED, { detail }));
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
