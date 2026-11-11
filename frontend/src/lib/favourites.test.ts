import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { SHELF_KEYS, type Consequence, type FavouriteProperty } from "./favourites-api";
import * as copy from "./favourites";
import {
  BANNED_COPY,
  GUESS_HEADING,
  basisLines,
  consequenceText,
  shortConsequence,
} from "./favourites";

const facet = (id: string, label = id.replace("_", " ")): FavouriteProperty => ({
  kind: "facet",
  key: id,
  label,
  facet_id: id,
});
const tag = (label: string): FavouriteProperty => ({
  kind: "tag",
  key: label.toLowerCase(),
  label,
  facet_id: null,
});
const SIMILAR: FavouriteProperty = { kind: "similar", key: "", label: "", facet_id: null };

const shaping = (property: FavouriteProperty, extra: Partial<Consequence> = {}): Consequence => ({
  shapes: true,
  property,
  catalog_count: 38,
  library_count: 12,
  already: false,
  still_elsewhere: false,
  reason: null,
  ...extra,
});
const NOT_SHAPING: Consequence = {
  shapes: false,
  property: null,
  catalog_count: null,
  library_count: null,
  already: false,
  still_elsewhere: false,
  reason: null,
};

describe("consequenceText", () => {
  it("names a curated subgenre by its display name with both counts", () => {
    expect(consequenceText(shaping(facet("jrpg")), "Persona 5")).toBe(
      "Persona 5 now shapes your suggestions through JRPGs. The catalog has 38 others, 12 of them in your library.",
    );
  });
  it("names a tag by the catalog's own casing", () => {
    expect(consequenceText(shaping(tag("Roguelike")), "Hades")).toBe(
      "Hades now shapes your suggestions through games tagged Roguelike. The catalog has 38 others, 12 of them in your library.",
    );
  });
  it("falls back to the label then the key for a facet this page does not know", () => {
    expect(consequenceText(shaping(facet("new_facet", "new facet")), "A")).toContain(
      "through new facet.",
    );
    expect(consequenceText(shaping({ ...facet("new_facet", ""), label: "" }), "A")).toContain(
      "through new_facet.",
    );
  });
  it("says only what is known about the library and a singular catalog count", () => {
    expect(consequenceText(shaping(facet("jrpg"), { library_count: null }), "A")).toBe(
      "A now shapes your suggestions through JRPGs. The catalog has 38 others.",
    );
    expect(
      consequenceText(shaping(facet("jrpg"), { catalog_count: 1, library_count: 1 }), "A"),
    ).toContain("The catalog has 1 other, 1 of them in your library.");
    expect(
      consequenceText(shaping(facet("jrpg"), { catalog_count: 5, library_count: 0 }), "A"),
    ).toContain("The catalog has 5 others, none of them in your library.");
    expect(
      consequenceText(shaping(facet("jrpg"), { catalog_count: 0, library_count: 0 }), "A"),
    ).toContain("The catalog has no others.");
  });
  it("describes a vector-only favourite without a count", () => {
    expect(
      consequenceText(shaping(SIMILAR, { catalog_count: null, library_count: null }), "Tetris"),
    ).toBe("Tetris now shapes your suggestions through games similar to it.");
  });
  it("says when there is nothing to shape suggestions with", () => {
    expect(consequenceText({ ...NOT_SHAPING, reason: "no_anchor" }, "Obscure Game")).toBe(
      "Saved as a favourite. Hyperion has no tags or description for Obscure Game yet, so it can't shape suggestions.",
    );
  });
  it("says it already shapes suggestions, and removal in both forms", () => {
    expect(consequenceText(shaping(facet("jrpg"), { already: true }), "A")).toBe(
      "Already shaping your suggestions through JRPGs.",
    );
    expect(consequenceText(NOT_SHAPING, "Old Game")).toBe(
      "Old Game no longer shapes your suggestions.",
    );
    expect(consequenceText(shaping(facet("jrpg"), { still_elsewhere: true }), "Old Game")).toBe(
      "Old Game is still on another shelf, so it still shapes your suggestions.",
    );
  });
  it("explains a Not for me favourite", () => {
    expect(consequenceText({ ...NOT_SHAPING, reason: "not_for_me" }, "A")).toBe(
      "Not shaping suggestions: you marked it Not for me.",
    );
  });
});

describe("shortConsequence", () => {
  it("is the one-line form for the list", () => {
    expect(shortConsequence(shaping(facet("jrpg")))).toBe("Shapes suggestions through JRPGs");
    expect(shortConsequence(shaping(tag("Roguelike")))).toBe(
      "Shapes suggestions through games tagged Roguelike",
    );
    expect(shortConsequence(shaping(SIMILAR))).toBe(
      "Shapes suggestions through games similar to it",
    );
    expect(shortConsequence({ ...NOT_SHAPING, reason: "not_for_me" })).toBe(
      "Not shaping suggestions: you marked it Not for me",
    );
    expect(shortConsequence({ ...NOT_SHAPING, reason: "no_anchor" })).toBe(
      "Saved. No tags or description yet, so it can't shape suggestions",
    );
  });
});

describe("basisLines", () => {
  const guess = (basis: string[], hours_total: number | null = null) =>
    ({ app_id: 1, name: "A", cover_url: "", hours_total, basis }) as never;
  it("lists the reasons in a fixed order", () => {
    expect(basisLines(guess(["enjoyed", "reported_completed", "hours"], 120))).toEqual([
      "You marked it enjoyed",
      "You marked it finished",
      "Played for about 120 hours",
    ]);
  });
  it("tells a cited unlock record from a reported finish, and prefers the report", () => {
    expect(basisLines(guess(["completion_record"]))).toEqual(["Your unlocks show you finished it"]);
    expect(basisLines(guess(["reported_completed", "completion_record"]))).toEqual([
      "You marked it finished",
    ]);
  });
  it("never invents hours", () => {
    expect(basisLines(guess(["hours"], null))).toEqual([]);
  });
});

describe("copy rules", () => {
  // The one required heading says what the guess is built from; the ban is on points as
  // a game mechanic, so that exact string is exempt and nothing else is.
  const stripHeading = (text: string) => text.split(GUESS_HEADING).join("");
  const scan = (text: string) =>
    BANNED_COPY.filter((pattern) => pattern.test(stripHeading(text))).map(String);

  it("keeps the required heading exactly", () => {
    expect(GUESS_HEADING).toBe("Games your history points at");
  });
  it("bans the gamified and judgemental words", () => {
    for (const bad of [
      "dropped",
      "bounced",
      "abandoned",
      "gave up",
      "barely started",
      "love",
      "loved",
      "points",
      "streak",
      "badge",
      "score",
      "progress",
      "50%",
      "3 of 7",
    ])
      expect(
        BANNED_COPY.some((pattern) => pattern.test(bad)),
        bad,
      ).toBe(true);
  });
  it("matches none of the exported strings", () => {
    const strings = Object.values<unknown>(copy).filter(
      (value): value is string => typeof value === "string",
    );
    expect(strings.length).toBeGreaterThan(3);
    for (const text of strings) expect(scan(text), text).toEqual([]);
    for (const text of Object.values<string>(copy.PROMPTS)) expect(scan(text), text).toEqual([]);
    const samples = [
      consequenceText(shaping(facet("jrpg")), "A"),
      consequenceText(shaping(tag("Roguelike")), "A"),
      consequenceText(shaping(SIMILAR), "A"),
      consequenceText({ ...NOT_SHAPING, reason: "no_anchor" }, "A"),
      consequenceText({ ...NOT_SHAPING, reason: "not_for_me" }, "A"),
      consequenceText(NOT_SHAPING, "A"),
      consequenceText(shaping(facet("jrpg"), { already: true }), "A"),
      consequenceText(shaping(facet("jrpg"), { still_elsewhere: true }), "A"),
      shortConsequence(shaping(facet("jrpg"))),
      shortConsequence({ ...NOT_SHAPING, reason: "no_anchor" }),
      ...basisLines({
        app_id: 1,
        name: "A",
        cover_url: "",
        hours_total: 120,
        basis: ["enjoyed", "reported_completed", "completion_record", "hours"],
      }),
    ];
    for (const text of samples) expect(scan(text), text).toEqual([]);
    const shelfCopy = [
      copy.SHELVES_HEADING,
      copy.SKIP_LABEL,
      copy.SHOW_SKIPPED_LABEL,
      copy.HIDE_SKIPPED_LABEL,
      copy.CHANGE_LABEL,
      copy.REMOVE_LABEL,
      copy.ASK_AGAIN_LABEL,
      copy.shelfAnswerLine("The story that stayed with you", "A"),
      copy.changeAnswerName("The story that stayed with you"),
      copy.removeAnswerName("The story that stayed with you"),
      copy.askAgainName("The story that stayed with you"),
      copy.shelfSearchName("The story that stayed with you"),
      copy.SHELF_SEARCH_PLACEHOLDER,
      copy.shelfRemovedText("A"),
    ];
    for (const text of shelfCopy) expect(scan(text), text).toEqual([]);
    const duelCopy = [
      copy.DUELS_HEADING,
      copy.CANT_CHOOSE_LABEL,
      copy.DUEL_SKIP_LABEL,
      copy.DUELS_MORE_LABEL,
      copy.DUEL_OR_LABEL,
      copy.CHOOSE_SHELF_LABEL,
      copy.NOT_NOW_LABEL,
      copy.DUEL_KEPT_TEXT,
      copy.duelPairName("A", "B"),
      copy.nominationText("C", ["A", "B"]),
      copy.nominationText("D", ["A", "B", "C"]),
      copy.nominationText("E", ["A", "B", "C", "D"]),
      copy.movedUpText("A"),
    ];
    for (const text of duelCopy) expect(scan(text), text).toEqual([]);
  });
  it("matches none of the literals in the components or the copy module", () => {
    for (const file of [
      "src/lib/favourites.ts",
      "src/components/favourites-section.tsx",
      "src/components/favourites-opener.tsx",
      "src/components/favourites-shelves.tsx",
      "src/components/favourites-duels.tsx",
    ]) {
      const source = readFileSync(join(process.cwd(), file), "utf8");
      expect(scan(source), file).toEqual([]);
    }
  });
});

describe("shelf prompts", () => {
  // Duplicated on purpose from SHELF_KEYS in backend/src/hyperion/favourites/contracts.py:
  // the prompt copy must change together with the stored keys, and this list makes a
  // one-sided change fail here.
  const KEYS = [
    "made_me_a_gamer",
    "first_time_again",
    "comfort",
    "story",
    "world",
    "hidden_gem",
    "took_over",
    "proudest",
    "soundtrack",
    "changed_games",
  ];

  it("holds exactly the ten shelf keys, in the stored order", () => {
    expect(Object.keys(copy.PROMPTS)).toEqual(KEYS);
    expect([...SHELF_KEYS]).toEqual(KEYS);
  });
  it("words each shelf exactly as the spec does", () => {
    expect(copy.PROMPTS).toEqual({
      made_me_a_gamer: "The one that made you a gamer",
      first_time_again: "The one you'd forget so you could play it for the first time again",
      comfort: "The one you go back to when you want something familiar",
      story: "The story that stayed with you",
      world: "The world you'd move into",
      hidden_gem: "The one you wish more people knew about",
      took_over: "The one that took over a whole summer",
      proudest: "The one you're proudest of beating",
      soundtrack: "The soundtrack you still hear in your head",
      changed_games: "The one that changed what you thought games could be",
    });
  });
  it("builds the finished-shelf line and the shelf-scoped button names", () => {
    expect(copy.shelfAnswerLine(copy.PROMPTS.story, "Disco Elysium")).toBe(
      "The story that stayed with you: Disco Elysium",
    );
    expect(copy.changeAnswerName(copy.PROMPTS.story)).toBe(
      "Change your answer: The story that stayed with you",
    );
    expect(copy.removeAnswerName(copy.PROMPTS.story)).toBe(
      "Remove your answer: The story that stayed with you",
    );
    expect(copy.askAgainName(copy.PROMPTS.story)).toBe("Ask again: The story that stayed with you");
  });
  it("tells the eye what a shelf search box is for, apart from its full accessible name", () => {
    expect(copy.SHELF_SEARCH_PLACEHOLDER).toBe("Search for a game");
  });
});

describe("this or that copy", () => {
  it("words the block and its buttons exactly as the spec does", () => {
    expect(copy.DUELS_HEADING).toBe("Which meant more to you?");
    expect(copy.CANT_CHOOSE_LABEL).toBe("Can't choose");
    expect(copy.DUEL_SKIP_LABEL).toBe("Skip for now");
    expect(copy.DUELS_MORE_LABEL).toBe("Three more");
    expect(copy.DUEL_OR_LABEL).toBe("or");
    expect(copy.CHOOSE_SHELF_LABEL).toBe("Choose a shelf");
    expect(copy.NOT_NOW_LABEL).toBe("Not now");
    expect(copy.DUEL_KEPT_TEXT).toBe("Kept. Hyperion won't ask about this pair again.");
  });
  it("names a pair as its two games", () => {
    expect(copy.duelPairName("Hades", "Celeste")).toBe("Hades or Celeste");
  });
  it("lists the games a nomination was chosen over", () => {
    expect(copy.nominationText("C", ["A", "B"])).toBe(
      "You chose C over A and B. Put it on a shelf?",
    );
    expect(copy.nominationText("D", ["A", "B", "C"])).toBe(
      "You chose D over A, B and C. Put it on a shelf?",
    );
    expect(copy.nominationText("E", ["A", "B", "C", "D"])).toBe(
      "You chose E over A, B, C and D. Put it on a shelf?",
    );
  });
  it("says which favourite moved without a number", () => {
    expect(copy.movedUpText("Hades")).toBe("Hades moved up.");
  });
});
