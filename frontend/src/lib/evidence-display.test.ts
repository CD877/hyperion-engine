import { expect, it } from "vitest";
import { runFixture } from "@/test-fixtures/private-api";
import type { RunItem } from "./decision-api";
import {
  citedTitlesFor,
  durationLabel,
  noteMessages,
  primaryReason,
  strengthLabel,
  timeLabel,
} from "./evidence-display";
const base = () => runFixture().run.items[0] as RunItem;
it("translates every known note code and never echoes a raw code", () => {
  const codes = [
    "recent_unavailable",
    "recent_stale",
    "unsupported_interest_vocabulary",
    "verified_encoder_unavailable_tag_fallback",
    "compatible_observables_unavailable",
    "catalog_only_fallback",
    "no_usable_evidence",
    "familiar_retrieval_budget_exhausted",
    "explore_retrieval_budget_exhausted",
    "backlog_no_candidates",
    "some_future_code",
  ];
  const messages = noteMessages(codes);
  for (const message of messages) {
    expect(message).not.toMatch(/_/);
    for (const code of codes) expect(message).not.toContain(code);
  }
  // Repeated channel diagnostics collapse into one line each.
  expect(messages.filter((m) => m.includes("hit their limit"))).toHaveLength(1);
  expect(messages).toHaveLength(10);
});
it("falls back to the issued reason when no allowlisted fact exists", () => {
  const item = { ...base(), shown_reason: "An exploratory pick; evidence is limited." };
  expect(primaryReason({ ...item, explanation: {} }, {})).toBe(item.shown_reason);
  expect(
    primaryReason({ ...item, explanation: { facts: [{ kind: "catalog_capability" }] } }, {}),
  ).toBe(item.shown_reason);
});
it("renders declared interests and limited aggregate similarity without overclaiming", () => {
  const item = base();
  expect(
    primaryReason(
      {
        ...item,
        explanation: { facts: [{ kind: "explicit_interest", detail: { facet: "jrpg" } }] },
      },
      {},
    ),
  ).toBe("Matches your declared interest in jrpg.");
  expect(
    primaryReason(
      { ...item, explanation: { facts: [{ kind: "aggregate_similarity", app_ids: [1, 2] }] } },
      {},
    ),
  ).toMatch(/evidence is limited/);
});
it("summarises long cited lists and only uses verified titles", () => {
  const item = {
    ...base(),
    explanation: {
      facts: [
        {
          kind: "played_tag_overlap",
          app_ids: [1, 2, 3, 4],
          detail: { facet: "metroidvania" },
        },
      ],
    },
  };
  const titles = { "1": "Hollow Knight", "2": "Celeste", "3": "Ori" };
  expect(primaryReason(item, titles)).toBe(
    "Shares metroidvania with games you've played, like Hollow Knight and Celeste and 2 more.",
  );
  expect(citedTitlesFor(item, titles)).toEqual(["Hollow Knight", "Celeste", "Ori"]);
});
it("prints the catalog's own tag casing and the subgenre's display name when issued", () => {
  const item = base();
  const titles = { "1": "Ultra Street Fighter IV", "2": "Street Fighter V" };
  const tag = {
    ...item,
    explanation: {
      facts: [
        {
          kind: "played_tag_overlap",
          app_ids: [1, 2],
          detail: { facet: "2d fighter", facet_kind: "tag", facet_label: "2D Fighter" },
        },
      ],
    },
  };
  expect(primaryReason(tag, titles)).toBe(
    "Shares 2D Fighter with games you've played, like Ultra Street Fighter IV and Street Fighter V.",
  );
  const subgenre = {
    ...item,
    explanation: {
      facts: [
        {
          kind: "played_tag_overlap",
          app_ids: [1, 2, 3],
          detail: { facet: "jrpg", facet_kind: "facet", facet_id: "jrpg", facet_label: "jrpg" },
        },
      ],
    },
  };
  expect(primaryReason(subgenre, titles)).toBe(
    "JRPGs, like Ultra Street Fighter IV and Street Fighter V and 1 more you've played.",
  );
  expect(primaryReason(subgenre, {})).toBe("JRPGs, like 3 games you've played.");
  const declared = {
    ...item,
    explanation: {
      facts: [{ kind: "explicit_interest", detail: { facet: "4x", facet_id: "4x" } }],
    },
  };
  expect(primaryReason(declared, {})).toBe("Matches your declared interest in 4X strategy.");
  // An unknown facet id or a blank label never invents a name: the claim key stays.
  const unknown = {
    ...item,
    explanation: {
      facts: [
        {
          kind: "played_tag_overlap",
          app_ids: [1],
          detail: { facet: "roguelike", facet_id: "not_a_facet", facet_label: "  " },
        },
      ],
    },
  };
  expect(primaryReason(unknown, titles)).toBe(
    "Shares roguelike with games you've played, like Ultra Street Fighter IV.",
  );
});
it("names declared favourites as ones the owner named, never as played", () => {
  const item = base();
  const shared = { facet: "souls-like", facet_label: "Souls-like" };
  const favourite = (id: number, name: string, detail: Record<string, unknown> = {}) => ({
    kind: "declared_favourite",
    app_ids: id > 0 ? [id] : [],
    detail: { name, ...detail },
  });
  const withFacts = (...facts: unknown[]) => ({ ...item, explanation: { facts } });
  expect(primaryReason(withFacts(favourite(50, "Elden Ring", shared)), {})).toBe(
    "Shares Souls-like with Elden Ring, one of the favourites you named.",
  );
  expect(
    primaryReason(
      withFacts(favourite(50, "Elden Ring", shared), favourite(51, "Dark Souls", shared)),
      {},
    ),
  ).toBe("Shares Souls-like with Elden Ring and Dark Souls, favourites you named.");
  // A native console title has no app id; the fact still carries its name.
  expect(primaryReason(withFacts(favourite(-5, "Bloodborne")), {})).toBe(
    "Catalog similarity to Bloodborne, one of the favourites you named; evidence is limited.",
  );
  // A curated subgenre prints its display name.
  expect(
    primaryReason(
      withFacts(
        favourite(50, "Persona 5", { facet: "jrpg", facet_id: "jrpg", facet_label: "jrpg" }),
      ),
      {},
    ),
  ).toBe("Shares JRPGs with Persona 5, one of the favourites you named.");
  for (const fact of [favourite(50, "Elden Ring", shared), favourite(-5, "Bloodborne")]) {
    expect(primaryReason(withFacts(fact), {})).not.toMatch(/played|loved/i);
  }
  // A fact with no usable name falls back to the issued reason.
  expect(
    primaryReason(
      {
        ...withFacts({ kind: "declared_favourite", app_ids: [50], detail: {} }),
        shown_reason: "Issued.",
      },
      {},
    ),
  ).toBe("Issued.");
});
it("does not credit a favourite-only claim to the play history", () => {
  const item = {
    ...base(),
    explanation: {
      strength: "supported",
      facts: [{ kind: "declared_favourite", app_ids: [50], detail: { name: "Elden Ring" } }],
    },
  };
  expect(strengthLabel(item)).toBe("Good supporting evidence from favourites you named.");
});
it("maps strength without exposing the raw enum", () => {
  expect(strengthLabel({ ...base(), explanation: { strength: "supported" } })).not.toMatch(
    /supported/,
  );
  expect(strengthLabel({ ...base(), explanation: { strength: "bogus" } })).toBeNull();
});
it("formats durations and localized boundaries", () => {
  expect(durationLabel(43200)).toBe("about 12 hours");
  expect(durationLabel(30)).toBe("30 seconds");
  expect(durationLabel(600)).toBe("about 10 minutes");
  expect(timeLabel("2026-10-16T00:00:00Z", "Europe/London")).toBe(
    "16 Oct 2026, 01:00 (Europe/London)",
  );
  expect(timeLabel("2026-10-16T00:00:00Z", "Not/AZone")).toBe("16 Oct 2026, 00:00 (UTC)");
});
