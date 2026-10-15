import { type AccountRequestScope, jsonRequest } from "./api";
// Frozen backend decision/facets.py vocabulary. Contract parity is tested until a shared artifact exists.
export const FACETS = {
  netherrealm_cinematic_fighter: "NetherRealm cinematic fighters",
  traditional_2d_fighter: "Traditional 2D fighters",
  anime_fighter: "Anime fighters",
  platform_fighter: "Platform fighters",
  tag_fighter: "Tag fighters",
  "3d_fighter": "3D fighters",
  arena_fighter: "Arena fighters",
  jrpg: "JRPGs",
  action_rpg: "Action RPGs",
  tactical_rpg: "Tactical RPGs",
  crpg: "CRPGs",
  soulslike: "Soulslike games",
  open_world_rpg: "Open world RPGs",
  party_based_rpg: "Party based RPGs",
  "4x": "4X strategy",
  grand_strategy: "Grand strategy",
  turn_based_tactics: "Turn based tactics",
  management: "Management games",
  city_builder: "City builders",
  rts: "Real time strategy",
  deckbuilder_strategy: "Deckbuilding strategy",
} as const;
export type AvailableMinutes = 15 | 30 | 60 | 120 | null;
export interface Preferences {
  revision: number;
  declared_input_revision: number;
  facet_weights: Record<string, number>;
  timezone: string | null;
  typical_available_minutes: AvailableMinutes;
}
export interface PreferencesInput {
  expected_revision: number;
  facet_weights: Record<string, number>;
  timezone: string | null;
  typical_available_minutes: AvailableMinutes;
}
const revision = (v: unknown) =>
  typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= 2147483647;
function validValues(p: Record<string, unknown>, knownOnly: boolean): boolean {
  const w = p.facet_weights;
  if (!w || typeof w !== "object" || Array.isArray(w) || (knownOnly && Object.keys(w).length > 21))
    return false;
  for (const [key, value] of Object.entries(w))
    if (
      (knownOnly && !Object.hasOwn(FACETS, key)) ||
      typeof value !== "number" ||
      !Number.isFinite(value) ||
      value < 0.25 ||
      value > 2
    )
      return false;
  if (p.timezone !== null) {
    if (typeof p.timezone !== "string" || !p.timezone.trim() || /^[+-]/.test(p.timezone))
      return false;
    try {
      new Intl.DateTimeFormat("en", { timeZone: p.timezone });
    } catch {
      return false;
    }
  }
  return [null, 15, 30, 60, 120].includes(p.typical_available_minutes as AvailableMinutes);
}
function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid preferences");
  return value as Record<string, unknown>;
}
export function validatePreferences(value: unknown): Preferences {
  const p = record(value);
  if (!revision(p.revision) || !revision(p.declared_input_revision) || !validValues(p, false))
    throw new Error("Invalid preferences response");
  return value as Preferences;
}
export function validatePreferencesInput(value: unknown): PreferencesInput {
  const p = record(value);
  if (!revision(p.expected_revision) || !validValues(p, true))
    throw new Error("Choose supported preferences and a valid IANA timezone, or leave it blank.");
  return value as PreferencesInput;
}
export async function fetchPreferences(
  scope: AccountRequestScope,
  signal?: AbortSignal,
): Promise<Preferences> {
  return validatePreferences(await jsonRequest<unknown>("/preferences", { signal }, scope));
}
export async function updatePreferences(
  input: PreferencesInput,
  scope: AccountRequestScope,
): Promise<Preferences> {
  return validatePreferences(
    await jsonRequest<unknown>(
      "/preferences",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validatePreferencesInput(input)),
      },
      scope,
    ),
  );
}
