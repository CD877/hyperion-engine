import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

import type {
  DecisionItem,
  DecisionReportResponse,
  DecisionSection,
  Verdict,
} from "@/lib/api";

// Mock the API helper so the client doesn't hit a real backend.
const fetchDecisionReportMock = vi.fn();
vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    fetchDecisionReport: (...args: unknown[]) => fetchDecisionReportMock(...args),
  };
});

import { DecisionReportClient } from "./decision-report-client";

function makeItem(overrides: Partial<DecisionItem> = {}): DecisionItem {
  return {
    app_id: 730,
    igdb_game_id: null,
    name: "Counter-Strike 2",
    cover_url: "https://cdn/730.jpg",
    score: 0.85,
    verdict: "BUY_OR_WISHLIST",
    confidence: "HIGH",
    why_this_fits: "Matches your Strategy preference",
    risk: null,
    best_time_to_play: null,
    evidence_tags: [],
    source_mode: "playstyle",
    rank: 0,
    ...overrides,
  };
}

function makeSection(
  verdict: Verdict,
  items: DecisionItem[] = [],
): DecisionSection {
  return {
    verdict,
    label: `${verdict} label`,
    description: `${verdict} description`,
    items,
  };
}

function makeReport(sections: DecisionSection[], notes: string[] = []): DecisionReportResponse {
  return {
    steam_id: 1,
    source_mode: "playstyle",
    sections,
    items: sections.flatMap((s) => s.items),
    notes,
  };
}

describe("DecisionReportClient — empty section hiding", () => {
  beforeEach(() => {
    fetchDecisionReportMock.mockReset();
  });

  it("hides sections with no items entirely (no 'No items in this bucket' copy)", async () => {
    fetchDecisionReportMock.mockResolvedValue(
      makeReport([
        makeSection("PLAY_NEXT", [makeItem({ app_id: 100, name: "Owned" })]),
        makeSection("BUY_OR_WISHLIST", []),
        makeSection("WAIT_FOR_SALE", []),
        makeSection("LIKELY_BOUNCE", []),
        makeSection("ALREADY_PLAYED_RISK", []),
      ]),
    );

    render(<DecisionReportClient />);

    // PLAY_NEXT section appears
    await waitFor(() =>
      expect(screen.getByTestId("section-PLAY_NEXT")).toBeInTheDocument(),
    );
    // Empty buckets do NOT render at all
    expect(screen.queryByTestId("section-BUY_OR_WISHLIST")).not.toBeInTheDocument();
    expect(screen.queryByTestId("section-WAIT_FOR_SALE")).not.toBeInTheDocument();
    expect(screen.queryByTestId("section-LIKELY_BOUNCE")).not.toBeInTheDocument();
    expect(screen.queryByTestId("section-ALREADY_PLAYED_RISK")).not.toBeInTheDocument();
    // And there's no placeholder copy like "No items in this bucket"
    expect(screen.queryByText(/no items in this bucket/i)).not.toBeInTheDocument();
  });

  it("shows a single empty state when every section is empty", async () => {
    fetchDecisionReportMock.mockResolvedValue(
      makeReport([
        makeSection("PLAY_NEXT", []),
        makeSection("BUY_OR_WISHLIST", []),
        makeSection("WAIT_FOR_SALE", []),
        makeSection("LIKELY_BOUNCE", []),
        makeSection("ALREADY_PLAYED_RISK", []),
      ]),
    );

    render(<DecisionReportClient />);

    await waitFor(() =>
      expect(screen.getByTestId("all-empty-state")).toBeInTheDocument(),
    );
    expect(screen.queryByTestId("sections")).not.toBeInTheDocument();
  });

  it("keeps the notes banner visible even when sections render", async () => {
    fetchDecisionReportMock.mockResolvedValue(
      makeReport(
        [makeSection("BUY_OR_WISHLIST", [makeItem()])],
        ["Cross-platform play history not available yet."],
      ),
    );

    render(<DecisionReportClient />);

    await waitFor(() =>
      expect(screen.getByTestId("notes-banner")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("notes-banner")).toHaveTextContent(/cross-platform/i);
    expect(screen.getByTestId("section-BUY_OR_WISHLIST")).toBeInTheDocument();
  });

  it("keeps the notes banner visible alongside the all-empty state", async () => {
    fetchDecisionReportMock.mockResolvedValue(
      makeReport(
        [
          makeSection("PLAY_NEXT", []),
          makeSection("BUY_OR_WISHLIST", []),
        ],
        ["Profile has no taste embedding yet — sync your Steam library."],
      ),
    );

    render(<DecisionReportClient />);

    await waitFor(() =>
      expect(screen.getByTestId("all-empty-state")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("notes-banner")).toBeInTheDocument();
  });
});
