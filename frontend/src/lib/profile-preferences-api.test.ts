import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import evidence from "../../../docs/contracts/fixtures/evidence-v1.json";
import { validateEvidenceProfile } from "./profile-api";
import { FACETS, validatePreferences, validatePreferencesInput } from "./preferences-api";

describe("producer contract adapters", () => {
  it("accepts actual producer envelopes and evidence, rejecting removed legacy/numeric identity shapes", () => {
    expect(validateEvidenceProfile(wire.profile).evidence.observations).toEqual([]);
    expect(validateEvidenceProfile({ ...wire.profile, evidence }).evidence).toEqual(evidence);
    expect(() =>
      validateEvidenceProfile({ ...wire.profile, steam_id: 76561198000000001 }),
    ).toThrow();
    expect(() => validateEvidenceProfile({ steam_id: "1", completionist: 0.8 })).toThrow();
    expect(() =>
      validateEvidenceProfile({
        ...wire.profile,
        evidence: {
          ...evidence,
          observations: [{ ...evidence.observations[0], source_class: "confidence" }],
        },
      }),
    ).toThrow();
  });
  it("pins the exact 21 frontend facet keys to the frozen backend vocabulary", () => {
    const backend = readFileSync("../backend/src/hyperion/decision/facets.py", "utf8");
    const rules = backend.split("_FACET_RULES: dict[str, _FacetRule] = {")[1].split("\n}")[0];
    const keys = [...rules.matchAll(/"([a-z0-9_]+)": is_/g)].map((m) => m[1]);
    expect(Object.keys(FACETS)).toEqual(keys);
    expect(keys).toHaveLength(21);
  });
  it("accepts producer preferences, preserves unknown server keys, and validates replacement bounds", () => {
    expect(validatePreferences(wire.preferences)).toEqual(wire.preferences);
    expect(
      validatePreferences({ ...wire.preferences, facet_weights: { future_facet: 1.3 } })
        .facet_weights,
    ).toEqual({ future_facet: 1.3 });
    const input = {
      expected_revision: 2,
      facet_weights: {},
      timezone: null,
      typical_available_minutes: null,
    };
    expect(validatePreferencesInput(input)).toEqual(input);
    for (const facet_weights of [
      { jrpg: NaN },
      { jrpg: 0 },
      { jrpg: Infinity },
      { jrpg: 2.1 },
      { future_facet: 1 },
    ])
      expect(() => validatePreferencesInput({ ...input, facet_weights })).toThrow();
    expect(() => validatePreferencesInput({ ...input, timezone: "Not/A_Zone" })).toThrow();
    expect(() => validatePreferencesInput({ ...input, typical_available_minutes: 45 })).toThrow();
  });
});
it("accepts named zones and rejects numeric UTC offsets outside the backend contract", () => {
  const input = {
    expected_revision: 3,
    facet_weights: {},
    timezone: null,
    typical_available_minutes: null,
  };
  for (const timezone of ["Europe/London", "UTC", "Etc/GMT+1"])
    expect(validatePreferencesInput({ ...input, timezone }).timezone).toBe(timezone);
  for (const timezone of ["+01:00", "-01:30", "+0100", "+01"])
    expect(() => validatePreferencesInput({ ...input, timezone })).toThrow(/valid IANA/);
});

it("accepts optional real interest examples and rejects malformed names", () => {
  const p = { ...wire.profile, evidence: structuredClone(evidence) };
  const interest = p.evidence.interests[0];
  Object.assign(interest, { title_examples: ["Bloodborne", "God of War"] });
  expect(validateEvidenceProfile(p).evidence.interests[0].title_examples).toEqual([
    "Bloodborne",
    "God of War",
  ]);
  Object.assign(interest, { title_examples: [123] });
  expect(() => validateEvidenceProfile(p)).toThrow(/interest/);
});
