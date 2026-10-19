import { fireEvent, render, screen, within } from "@testing-library/react";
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
  it("keeps platform totals separate and measurements behind collapsed advanced details", () => {
    render(<ProfileEvidence profile={connectedProfile()} />);
    const summary = screen.getByRole("region", { name: "Your gaming history" });
    expect(within(summary).getByText("Steam games played")).toBeVisible();
    expect(within(summary).getByText("42 games")).toBeVisible();
    expect(within(summary).getByText("99 games")).toBeVisible();
    expect(within(summary).getByText("1,200 hours")).toBeVisible();
    expect(within(summary).getByText("850 trophies")).toBeVisible();
    expect(within(summary).queryByText("141 games")).toBeNull();
    expect(screen.getByText("101 records")).not.toBeVisible();
    expect(screen.getByText("Measured session boundaries are unavailable")).not.toBeVisible();
    expect(screen.getByText(/Profile version:/)).not.toBeVisible();
    fireEvent.click(screen.getByText("Advanced details"));
    expect(screen.getByText("101 records")).toBeVisible();
    expect(screen.getByText("Measured session boundaries are unavailable")).toBeVisible();
    const breadth = screen
      .getByRole("heading", { name: /Current imported games with more than 30 minutes/ })
      .closest("article")!;
    fireEvent.click(within(breadth).getByText("How this was measured"));
    expect(within(breadth).getByText(/Sample: 2 · Eligible: 2/)).toBeVisible();
    expect(screen.queryByText(/completionist|the curator|difficulty seeker/i)).toBeNull();
  });
  it("shows strongest interests with real examples and keeps the long tail collapsed", () => {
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
    expect(within(interests).getByText("Action")).toBeVisible();
    expect(within(interests).queryByText("Singleplayer")).toBeNull();
    expect(within(interests).getByText(/Bloodborne · God of War/)).toBeVisible();
    expect(within(interests).getAllByRole("listitem").length).toBeLessThanOrEqual(6);
    expect(screen.getByText(/Small interest 9/)).not.toBeVisible();
  });
  it("keeps inferred measurements labelled and optional examples optional", () => {
    const profile = richProfileFixture();
    const burstIndex = profile.evidence.observations.findIndex(
      (o) => o.id === "unlock_burst_count",
    );
    profile.evidence.observations[burstIndex] = {
      ...profile.evidence.observations[burstIndex],
      source_class: "inferred",
      value: 2,
    };
    profile.evidence.interests.push({
      ...profile.evidence.interests[0],
      source: "explicit",
      supporting_title_count: 0,
    });
    render(<ProfileEvidence profile={profile} />);
    expect(screen.getByText(/Unlock bursts are not play sessions/)).not.toBeVisible();
    fireEvent.click(screen.getByText("Advanced details"));
    expect(
      screen.getByRole("heading", { name: "Observed unlock bursts · Estimated" }),
    ).toBeVisible();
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

describe("how you play", () => {
  it("shows measured, archetype, run, lift and timeline rows and hides unknowns", () => {
    render(<ProfileEvidence profile={trajectoryProfile()} />);
    const section = screen.getByRole("region", { name: "How you play" });
    expect(
      within(section).getByText(/Typical PlayStation session: 1.7 hours \(12 games\)/),
    ).toBeVisible();
    expect(within(section).getByText(/PlayStation sessions recorded: 2,314/)).toBeVisible();
    expect(
      within(section).getByText(
        /Traditional 2D fighters: finished the list fast, kept playing for years \(6 games\)/,
      ),
    ).toBeVisible();
    expect(within(section).queryByText(/long slow burn/)).toBeNull();
    expect(
      within(section).getByText("Resident Evil: 5 games between Aug 2016 and Feb 2017"),
    ).toBeVisible();
    expect(within(section).getByText(/Online competitive trophies: 2.1× your share/)).toBeVisible();
    expect(within(section).getByText("2018")).toBeVisible();
  });
  it("renders no section when every trajectory value is unknown", () => {
    render(<ProfileEvidence profile={richProfileFixture()} />);
    expect(screen.queryByRole("region", { name: "How you play" })).toBeNull();
  });
  it("accepts the measured source class", () => {
    const p = trajectoryProfile();
    expect(
      validateEvidenceProfile(p).evidence.observations.some((o) => o.source_class === "measured"),
    ).toBe(true);
  });
});
