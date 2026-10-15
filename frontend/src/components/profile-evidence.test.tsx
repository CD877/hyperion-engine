import { render, screen, within } from "@testing-library/react";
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
    expect(screen.getByText(/Sample: 2 · Eligible: 2/)).toBeVisible();
    expect(screen.getAllByText(/2026-10-15/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Action · 10 supporting titles/)).toBeVisible();
    expect(
      screen.queryByText(/completionist|the curator|average session|difficulty seeker/i),
    ).toBeNull();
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
      screen.getByRole("heading", { name: "Observed unlock bursts · Inferred" }),
    ).toBeVisible();
    expect(screen.getByText(/Inferred from achievements/)).toBeVisible();
    expect(
      screen.getByRole("heading", { name: /Declared typical available time · You told us/ }),
    ).toBeVisible();
    expect(
      within(screen.getByRole("region", { name: "You told us" })).getByText(/Action/),
    ).toBeVisible();
    expect(
      within(screen.getByRole("region", { name: "Observed play" })).getByText(
        /Action · 10 supporting titles/,
      ),
    ).toBeVisible();
  });
  it("makes the producer's empty profile useful without generating traits", () => {
    render(<ProfileEvidence profile={profileFixture()} />);
    expect(screen.getByText(/No observations are available yet/)).toBeVisible();
    expect(screen.getByRole("link", { name: /Explore with limited data/ })).toBeVisible();
    expect(screen.getByRole("link", { name: /Add preferences/ })).toHaveAttribute(
      "href",
      "#preferences",
    );
    expect(screen.getByText(/Last source observation: Not known/)).toBeVisible();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });
});
