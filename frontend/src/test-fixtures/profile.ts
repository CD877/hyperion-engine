import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import evidence from "../../../docs/contracts/fixtures/evidence-v1.json";
import type { EvidenceProfile } from "@/lib/profile-api";
import type { Preferences } from "@/lib/preferences-api";
export function profileFixture(overrides: Partial<EvidenceProfile> = {}): EvidenceProfile {
  return { ...structuredClone(wire.profile), ...overrides } as EvidenceProfile;
}
export function richProfileFixture(): EvidenceProfile {
  return profileFixture({ evidence: structuredClone(evidence) as EvidenceProfile["evidence"] });
}
export function preferencesFixture(overrides: Partial<Preferences> = {}): Preferences {
  return { ...structuredClone(wire.preferences), ...overrides };
}
