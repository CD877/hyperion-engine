import { jsonRequest, type AccountRequestScope } from "./api";
export const GAME_STATUSES = [
  "unknown",
  "unplayed",
  "playing",
  "paused",
  "completed",
  "dropped",
  "played_elsewhere",
] as const;
export interface GameState {
  app_id: number;
  revision: number;
  status: (typeof GAME_STATUSES)[number];
  excluded: boolean;
  enjoyment: "enjoyed" | "not_for_me" | null;
  platform: string | null;
  note: string | null;
  source: "user_report";
}
export type GameStateInput = Pick<
  GameState,
  "status" | "excluded" | "enjoyment" | "platform" | "note"
> & { expected_revision: number };
const revision = (v: unknown) =>
  typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= 2147483647;
function validFields(p: Record<string, unknown>) {
  return (
    GAME_STATUSES.includes(p.status as GameState["status"]) &&
    typeof p.excluded === "boolean" &&
    [null, "enjoyed", "not_for_me"].includes(p.enjoyment as GameState["enjoyment"]) &&
    (p.platform === null || (typeof p.platform === "string" && p.platform.length <= 40)) &&
    (p.note === null || (typeof p.note === "string" && p.note.length <= 500))
  );
}
function validate(value: unknown, appId: number): GameState {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid game state");
  const p = value as Record<string, unknown>;
  if (p.app_id !== appId || !revision(p.revision) || !validFields(p) || p.source !== "user_report")
    throw new Error("Invalid game state");
  return value as GameState;
}
function path(appId: number) {
  if (!Number.isSafeInteger(appId) || appId === 0 || Math.abs(appId) > 2147483647)
    throw new Error("Invalid game ID");
  return `/library/games/${appId}/state`;
}
export async function getGameState(
  appId: number,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<GameState> {
  return validate(await jsonRequest<unknown>(path(appId), { signal }, scope), appId);
}
export async function updateGameState(
  appId: number,
  input: GameStateInput,
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<GameState> {
  if (
    !revision(input.expected_revision) ||
    !validFields(input as unknown as Record<string, unknown>) ||
    Object.keys(input).some(
      (k) =>
        !["expected_revision", "status", "excluded", "enjoyment", "platform", "note"].includes(k),
    )
  )
    throw new Error("Choose valid game corrections.");
  return validate(
    await jsonRequest<unknown>(
      path(appId),
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(input),
        signal,
      },
      scope,
    ),
    appId,
  );
}
export interface ExclusionEntry {
  app_id: number;
  name: string | null;
  platform: string | null;
}
// Existing D2 list adapter supplies discoverable IDs; all edits use revisioned state.
export async function fetchExclusionEntries(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<ExclusionEntry[]> {
  const result = await jsonRequest<{ exclusions: ExclusionEntry[] }>(
    "/exclusions",
    { signal },
    scope,
  );
  if (
    !Array.isArray(result.exclusions) ||
    result.exclusions.some(
      (x) =>
        !Number.isSafeInteger(x.app_id) ||
        x.app_id === 0 ||
        Math.abs(x.app_id) > 2147483647 ||
        !(x.name === null || typeof x.name === "string"),
    )
  )
    throw new Error("Invalid exclusions response");
  return result.exclusions;
}
