import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ProfileEvidence } from "./profile-evidence";
import { validateEvidenceProfile } from "@/lib/profile-api";
import { profileFixture, richProfileFixture } from "@/test-fixtures/profile";

function connectedProfile() {
  const p = richProfileFixture();
  const sample = p.evidence.observations.find((o) => o.id === "library_engagement_breadth")!;
  p.evidence.observations = p.evidence.observations.filter((o) => o.id !== "steam_games_played");
  p.evidence.observations.push(
    { ...sample, id: "steam_games_played", label: "Steam games played", value: 42, unit: "games" },
    {
      ...sample,
      id: "playstation_games_played",
      label: "PlayStation games played",
      source: "playstation_history",
      value: 99,
      unit: "games",
    },
    {
      ...sample,
      id: "playstation_playtime_hours",
      label: "PlayStation reported playtime",
      source: "playstation_history",
      value: 1200,
      unit: "hours",
    },
    {
      ...sample,
      id: "playstation_trophies_earned",
      label: "PlayStation trophies",
      source: "playstation_history",
      value: 850,
      unit: "trophies",
    },
    {
      ...sample,
      id: "playstation_history_used",
      label: "PlayStation history used",
      source: "playstation_history",
      value: 101,
      unit: "records",
    },
  );
  p.evidence.interests[0] = {
    ...p.evidence.interests[0],
    title_examples: ["Bloodborne", "God of War"],
  };
  return p;
}

describe("gaming profile summary", () => {
  it("shows one plain row per platform, including Xbox, and no analytics", () => {
    const profile = connectedProfile();
    const sample = profile.evidence.observations.find((o) => o.id === "steam_games_played")!;
    profile.evidence.observations.push({
      ...sample,
      id: "xbox_catalog_matches",
      label: "Xbox games matched to the recommendation catalog",
      source: "xbox_history",
      value: 14,
      sample_size: 19,
      unit: "games",
    });
    profile.evidence.observations.push({
      ...sample,
      id: "xbox_playtime_hours",
      label: "Reported Xbox playtime",
      source: "xbox_history",
      value: 283.5,
      unit: "hours",
    });
    profile.evidence.observations.push({
      ...sample,
      id: "xbox_achievements_earned",
      label: "Xbox achievements earned",
      source: "xbox_history",
      value: 2470,
      unit: "achievements",
    });
    render(<ProfileEvidence profile={profile} />);
    const summary = screen.getByRole("region", { name: "Your gaming history" });
    const rows = within(summary)
      .getAllByRole("term")
      .map((term) => term.parentElement!);
    const byName = Object.fromEntries(rows.map((row) => [row.firstChild!.textContent, row]));
    expect(Object.keys(byName)).toEqual(["Steam", "PlayStation", "Xbox"]);
    expect(byName.Steam).toHaveTextContent("42 games");
    expect(byName.PlayStation).toHaveTextContent("99 games");
    expect(byName.PlayStation).toHaveTextContent("1,200 hours");
    expect(byName.PlayStation).toHaveTextContent("850 trophies");
    // Xbox shows every title in its history, not only the catalog matches.
    expect(byName.Xbox).toHaveTextContent("19 games");
    expect(byName.Xbox).toHaveTextContent("284 hours");
    expect(byName.Xbox).toHaveTextContent("2,470 achievements");
    expect(screen.queryByText("101 records")).toBeNull();
    expect(screen.queryByText(/Profile version:/)).toBeNull();
    expect(screen.queryByText("Advanced details")).toBeNull();
    expect(screen.queryByText(/completionist|the curator|difficulty seeker/i)).toBeNull();
  });
  it("shows strongest interests as a short tag list without the long tail", () => {
    const profile = connectedProfile();
    profile.evidence.interests.push(
      ...Array.from({ length: 12 }, (_, n) => ({
        facet: `Small interest ${n}`,
        source: "observed_play" as const,
        supporting_title_count: 1,
        evidence_ids: [],
      })),
    );
    profile.evidence.interests.push({
      facet: "Singleplayer",
      source: "observed_play",
      supporting_title_count: 1000,
      evidence_ids: [],
    });
    render(<ProfileEvidence profile={profile} />);
    const interests = screen.getByRole("region", { name: "Strongest interests" });
    const action = within(interests).getByText("Action");
    expect(action).toBeVisible();
    expect(action).toHaveAttribute("title", "Bloodborne · God of War");
    expect(within(interests).queryByText("Singleplayer")).toBeNull();
    expect(within(interests).getAllByRole("listitem").length).toBeLessThanOrEqual(6);
    expect(screen.queryByText(/Small interest 9/)).toBeNull();
  });
  it("keeps what you told us separate from observed interests", () => {
    const profile = richProfileFixture();
    profile.evidence.interests.push({
      ...profile.evidence.interests[0],
      source: "explicit",
      supporting_title_count: 0,
    });
    render(<ProfileEvidence profile={profile} />);
    expect(
      within(screen.getByRole("region", { name: "You told us" })).getByText(/Action/),
    ).toBeVisible();
  });
  it("keeps weighted interest order when a strong interest has fewer supporting titles", () => {
    const profile = connectedProfile();
    profile.evidence.interests = [
      { facet: "Fighting", source: "observed_play", supporting_title_count: 1, evidence_ids: [] },
      ...Array.from({ length: 6 }, (_, n) => ({
        facet: `Lighter interest ${n}`,
        source: "observed_play" as const,
        supporting_title_count: 100,
        evidence_ids: [],
      })),
    ];
    render(<ProfileEvidence profile={profile} />);
    const interests = screen.getByRole("region", { name: "Strongest interests" });
    expect(within(interests).getAllByRole("listitem")[0]).toHaveTextContent("Fighting");
    expect(within(interests).queryByText("Lighter interest 5")).toBeNull();
  });
  it("offers a useful empty state without inventing totals or traits", () => {
    render(<ProfileEvidence profile={profileFixture()} />);
    expect(screen.getByText(/No usable connected history is available yet/)).toBeVisible();
    expect(screen.getByRole("link", { name: /Explore with limited data/ })).toBeVisible();
    expect(screen.getByRole("link", { name: /Add preferences/ })).toHaveAttribute(
      "href",
      "#preferences",
    );
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(screen.queryByText("0 games")).toBeNull();
  });
});

function trajectoryProfile() {
  const p = richProfileFixture();
  const sample = p.evidence.observations.find((o) => o.id === "library_engagement_breadth")!;
  p.evidence.observations.push(
    {
      ...sample,
      id: "measured_mean_session_minutes",
      label: "Typical PlayStation session",
      value: 100.9,
      unit: "minutes",
      source: "playstation_play_history",
      source_class: "measured",
      sample_size: 12,
    },
    {
      ...sample,
      id: "measured_session_count",
      label: "PlayStation sessions recorded",
      value: 2314,
      unit: "sessions",
      source: "playstation_play_history",
      source_class: "measured",
      sample_size: 12,
    },
    {
      ...sample,
      id: "archetype_mix:traditional_2d_fighter:front_loaded_long_tail",
      label: "Traditional 2D fighters: finished the list fast, kept playing for years",
      value: 6,
      unit: "games",
      source: "trajectory",
      source_class: "inferred",
      sample_size: 8,
    },
    {
      ...sample,
      id: "archetype_mix:traditional_2d_fighter:slow_burn",
      label: "Traditional 2D fighters: long slow burn",
      value: 1,
      unit: "games",
      source: "trajectory",
      source_class: "inferred",
      sample_size: 8,
    },
    {
      ...sample,
      id: "franchise_run:1",
      label: "Resident Evil: 5 games between Aug 2016 and Feb 2017",
      value: 5,
      unit: "games",
      source: "trajectory",
      source_class: "observed",
      sample_size: 5,
    },
    {
      ...sample,
      id: "mode_lift:online-competitive",
      label: "Online competitive trophies: share earned vs share available",
      value: 2.1,
      unit: "ratio",
      source: "playstation_trophy",
      source_class: "observed",
      sample_size: 40,
    },
    {
      ...sample,
      id: "first_plays:2018:playstation",
      label: "New games started in 2018 on playstation",
      value: 9,
      unit: "games",
      source: "trajectory",
      source_class: "observed",
      sample_size: 9,
    },
    {
      ...sample,
      id: "first_plays:2018:steam",
      label: "New games started in 2018 on steam",
      value: 2,
      unit: "games",
      source: "trajectory",
      source_class: "observed",
      sample_size: 2,
    },
  );
  return p;
}

describe("play patterns stay on the server", () => {
  it("does not render trajectory analytics on the profile page", () => {
    render(<ProfileEvidence profile={trajectoryProfile()} />);
    expect(screen.queryByRole("region", { name: "How you play" })).toBeNull();
    expect(screen.queryByText(/Typical PlayStation session/)).toBeNull();
    expect(screen.queryByText(/your share of what's available/)).toBeNull();
  });
  it("accepts the measured source class", () => {
    const p = trajectoryProfile();
    expect(
      validateEvidenceProfile(p).evidence.observations.some((o) => o.source_class === "measured"),
    ).toBe(true);
  });
});
