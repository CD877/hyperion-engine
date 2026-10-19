import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { RecommendationCard } from "./recommendation-card";
it("does not present legacy ranking scores as match percentages", () => {
  render(
    <RecommendationCard
      rec={{
        app_id: 10,
        name: "Legacy synthetic",
        cover_url: "https://example.test/cover.jpg",
        score: 0.85,
        reasons: ["Declared interest"],
        hltb_main_hours: null,
        tags: [],
      }}
    />,
  );
  expect(screen.queryByText(/85% match/)).not.toBeInTheDocument();
});
it("does not present a legacy contribution fit as an enjoyment probability", () => {
  render(
    <RecommendationCard
      rec={{
        app_id: 10,
        name: "Synthetic",
        cover_url: "https://example.test/cover.jpg",
        score: 0.85,
        reasons: [],
        hltb_main_hours: null,
        tags: [],
        explanation: {
          mode: "similar",
          base_score: 0.7,
          final_score: 0.85,
          contributions: [
            {
              name: "genre",
              label: "Declared interest",
              fit: 0.73,
              weight: 1,
              weighted: 0.73,
              detail: null,
            },
          ],
          neighbours: [],
          adjustments: [],
        },
      }}
    />,
  );
  expect(screen.queryByText("73%")).not.toBeInTheDocument();
});

it("renders a native compatibility card with PlayStation availability and a title fallback", () => {
  const { container } = render(
    <RecommendationCard
      rec={{
        app_id: -101,
        catalog_id: "playstation:bloodborne",
        name: "Bloodborne",
        cover_url: null,
        steam_app_id: null,
        platforms: ["PS4"],
        store_links: [
          { provider: "playstation", url: "https://www.playstation.com/en-gb/games/bloodborne/" },
        ],
        score: 0.8,
        reasons: [],
        hltb_main_hours: null,
        tags: [],
      }}
    />,
  );
  expect(screen.getByText("PS4")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "View on PlayStation" })).toHaveAttribute(
    "href",
    "https://www.playstation.com/en-gb/games/bloodborne/",
  );
  expect(screen.getByText("Bloodborne · cover unavailable")).toBeInTheDocument();
  expect(container.querySelector("img")).toBeNull();
  expect(container.innerHTML).not.toMatch(/steamstatic|steampowered/);
});
