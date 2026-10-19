import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ProfileEvidence } from "./profile-evidence";
import { profileFixture, richProfileFixture } from "@/test-fixtures/profile";

describe("server evidence", () => {
  it("renders the actual R1 fixture with unknowns, counts, dates and limitations", () => {
    render(<ProfileEvidence profile={richProfileFixture()} />);
    expect(screen.getByRole("heading", { name: "Session duration · Not known" })).toBeVisible();
    expect(screen.getByText("Measured session boundaries are unavailable")).toBeVisible();
    expect(
      screen.getByText("Engagement breadth does not measure retention or enjoyment"),
    ).toBeVisible();
    const breadth = screen
      .getByRole("heading", { name: /Current imported games with more than 30 minutes/ })
      .closest("article")!;
    expect(within(breadth).getByText("100%")).toBeVisible();
    fireEvent.click(within(breadth).getByText("How this was measured"));
    expect(within(breadth).getByText(/Sample: 2 · Eligible: 2/)).toBeVisible();
    expect(
      within(breadth).getByText(/Source: Steam library and playtime · Recorded 15 Oct/),
    ).toBeVisible();
    expect(screen.getByText(/Updated .*15 Oct/)).toBeVisible();
    expect(screen.getByText(/Action · 10 games/)).toBeVisible();
    expect(screen.getByText(/Also not known: how long you usually play at a time/)).toBeVisible();
    expect(
      screen.queryByText(/completionist|the curator|average session|difficulty seeker/i),
    ).toBeNull();
  });
  it("keeps IDs, raw codes, evidence keys and versions out of the default view", () => {
    render(<ProfileEvidence profile={richProfileFixture()} />);
    expect(screen.queryByText(/76561198000000001/)).toBeNull();
    expect(screen.queryByText(/play:\d/)).toBeNull();
    expect(
      screen.queryByText(/session_duration|difficulty_preference|steam_library|steam_unlock/),
    ).toBeNull();
    expect(screen.queryByText(/T\d\d:\d\d|UTC$|GMT/)).toBeNull();
    expect(screen.queryByText(/0\.00837/)).toBeNull();
    expect(screen.getByText("0.8%")).toBeVisible();
    expect(screen.getByText(/Profile version: synthetic-profile-v1/)).not.toBeVisible();
    expect(screen.getByText(/Timezone not confirmed/)).toBeVisible();
  });
  it("distinguishes server inference and explicit interests from observed play", () => {
    const profile = richProfileFixture();
    profile.evidence.observations[0] = {
      ...profile.evidence.observations[0],
      source_class: "inferred",
      value: 2,
    };
    profile.evidence.observations[8] = {
      ...profile.evidence.observations[8],
      source_class: "declared",
      value: 30,
    };
    profile.evidence.interests.push({
      ...profile.evidence.interests[0],
      source: "explicit",
      supporting_title_count: 0,
    });
    render(<ProfileEvidence profile={profile} />);
    expect(
      screen.getByRole("heading", { name: "Observed unlock bursts · Estimated" }),
    ).toBeVisible();
    expect(screen.getByText(/Unlock bursts are not play sessions/)).toBeVisible();
    expect(
      screen.getByRole("heading", { name: /Declared typical available time · You told us/ }),
    ).toBeVisible();
    expect(
      within(screen.getByRole("region", { name: "You told us" })).getByText(/Action/),
    ).toBeVisible();
    expect(
      within(screen.getByRole("region", { name: "Observed play" })).getByText(/Action · 10 games/),
    ).toBeVisible();
  });
  it("makes the producer's empty profile useful without generating traits", () => {
    render(<ProfileEvidence profile={profileFixture()} />);
    expect(screen.getByText(/No usable connected history is available yet/)).toBeVisible();
    expect(screen.getByRole("link", { name: /Explore with limited data/ })).toBeVisible();
    expect(screen.getByRole("link", { name: /Add preferences/ })).toHaveAttribute(
      "href",
      "#preferences",
    );
    expect(screen.getByText(/Latest connected data: Not known/)).toBeVisible();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });
});
