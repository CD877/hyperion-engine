import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

import type { DecisionItem, Verdict } from "@/lib/api";

// Mock `submitFeedback` so we don't hit the real API. Done via vi.mock so the
// stub installs before the component imports `@/lib/api`.
const submitFeedbackMock = vi.fn();
vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    submitFeedback: (...args: unknown[]) => submitFeedbackMock(...args),
  };
});

import { DecisionCard, FEEDBACK_BUTTONS_BY_VERDICT } from "./decision-card";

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

describe("DecisionCard — Steam CTA", () => {
  beforeEach(() => {
    submitFeedbackMock.mockReset();
    submitFeedbackMock.mockResolvedValue({ id: 1, created_at: "2026-05-14T00:00:00Z" });
  });

  it("renders a Steam store CTA when app_id is present", () => {
    render(<DecisionCard item={makeItem({ app_id: 730 })} />);
    const cta = screen.getByTestId("steam-cta");
    expect(cta).toBeInTheDocument();
    expect(cta).toHaveAttribute("href", "https://store.steampowered.com/app/730");
    expect(cta).toHaveAttribute("target", "_blank");
    expect(cta).toHaveAttribute("rel", "noopener noreferrer");
    expect(cta).toHaveTextContent(/view on steam/i);
  });

  it("makes the cover clickable to the same Steam URL", () => {
    render(<DecisionCard item={makeItem({ app_id: 730 })} />);
    const coverLink = screen.getByTestId("cover-link");
    expect(coverLink).toHaveAttribute("href", "https://store.steampowered.com/app/730");
    expect(coverLink).toHaveAttribute("target", "_blank");
    expect(coverLink).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("omits the CTA when app_id is null (e.g. IGDB-only cross-platform item)", () => {
    render(
      <DecisionCard
        item={makeItem({
          // Cast: DecisionItem.app_id is `number`; production builds the type
          // optimistic. The cross-platform path emits null when the catalog
          // row has no Steam app_id.
          app_id: null as unknown as number,
          igdb_game_id: 9999,
        })}
      />,
    );
    expect(screen.queryByTestId("steam-cta")).not.toBeInTheDocument();
    expect(screen.queryByTestId("cover-link")).not.toBeInTheDocument();
  });
});

describe("DecisionCard — verdict-specific feedback buttons", () => {
  beforeEach(() => {
    submitFeedbackMock.mockReset();
    submitFeedbackMock.mockResolvedValue({ id: 1, created_at: "2026-05-14T00:00:00Z" });
  });

  const verdictTable: Array<{ verdict: Verdict; expectedActions: string[] }> = [
    {
      verdict: "PLAY_NEXT",
      expectedActions: ["played", "not_interested"],
    },
    {
      verdict: "BUY_OR_WISHLIST",
      expectedActions: ["wishlisted", "not_interested", "already_played_elsewhere"],
    },
    {
      verdict: "WAIT_FOR_SALE",
      expectedActions: ["wishlisted", "not_interested"],
    },
    {
      verdict: "LIKELY_BOUNCE",
      expectedActions: ["good_pick", "interested"],
    },
    {
      verdict: "ALREADY_PLAYED_RISK",
      expectedActions: ["already_played_elsewhere", "interested"],
    },
  ];

  for (const { verdict, expectedActions } of verdictTable) {
    it(`renders the right actions for ${verdict}`, () => {
      render(<DecisionCard item={makeItem({ verdict })} />);
      for (const action of expectedActions) {
        expect(screen.getByTestId(`feedback-${action}`)).toBeInTheDocument();
      }
      // Sanity: no leakage of actions from other verdicts.
      const otherActions = [
        "played",
        "not_interested",
        "wishlisted",
        "already_played_elsewhere",
        "good_pick",
        "bad_pick",
        "interested",
      ].filter((a) => !expectedActions.includes(a));
      for (const action of otherActions) {
        expect(screen.queryByTestId(`feedback-${action}`)).not.toBeInTheDocument();
      }
    });
  }

  it("FEEDBACK_BUTTONS_BY_VERDICT keys cover all five verdicts", () => {
    const verdicts: Verdict[] = [
      "PLAY_NEXT",
      "BUY_OR_WISHLIST",
      "WAIT_FOR_SALE",
      "LIKELY_BOUNCE",
      "ALREADY_PLAYED_RISK",
    ];
    for (const v of verdicts) {
      expect(FEEDBACK_BUTTONS_BY_VERDICT[v]).toBeDefined();
      expect(FEEDBACK_BUTTONS_BY_VERDICT[v].length).toBeGreaterThan(0);
    }
  });

  it("submits feedback with the verdict's action when clicked", async () => {
    render(<DecisionCard item={makeItem({ verdict: "BUY_OR_WISHLIST" })} />);
    fireEvent.click(screen.getByTestId("feedback-wishlisted"));
    await waitFor(() => expect(submitFeedbackMock).toHaveBeenCalledTimes(1));
    const call = submitFeedbackMock.mock.calls[0][0];
    expect(call.user_action).toBe("wishlisted");
    expect(call.verdict).toBe("BUY_OR_WISHLIST");
    expect(call.app_id).toBe(730);
  });

  it("disables further submission after a click + shows recorded state", async () => {
    render(<DecisionCard item={makeItem({ verdict: "LIKELY_BOUNCE" })} />);
    fireEvent.click(screen.getByTestId("feedback-good_pick"));
    await waitFor(() => {
      expect(screen.getByText(/recorded:/i)).toBeInTheDocument();
    });
    // Buttons no longer visible — replaced by the "Recorded" line.
    expect(screen.queryByTestId("feedback-good_pick")).not.toBeInTheDocument();
  });
});

describe("DecisionCard — WAIT_FOR_SALE relabel", () => {
  beforeEach(() => {
    submitFeedbackMock.mockReset();
    submitFeedbackMock.mockResolvedValue({ id: 1, created_at: "2026-05-14T00:00:00Z" });
  });

  it("badge shows 'Wishlist for later' not 'Wait for sale'", () => {
    render(<DecisionCard item={makeItem({ verdict: "WAIT_FOR_SALE" })} />);
    // The badge AND the wishlist button can both say "Wishlist for later"
    // (the spec verbatim used that string for the button). Use the card
    // container so multiple matches don't fail the assertion — what we
    // care about is that the old wording is gone.
    const card = screen.getByTestId("decision-card");
    expect(card).toHaveTextContent(/wishlist for later/i);
    expect(card).not.toHaveTextContent(/wait for sale/i);
  });
});
