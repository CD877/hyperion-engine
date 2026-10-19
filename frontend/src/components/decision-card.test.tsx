import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { runFixture } from "@/test-fixtures/private-api";
import type { RunItem } from "@/lib/decision-api";
import { DecisionCard } from "./decision-card";
const item = () => runFixture().run.items[0] as RunItem;
it("labels PlayStation history without claiming Steam ownership or purchase need", () => {
  render(
    <DecisionCard
      item={{
        ...item(),
        explanation: { library_sources: ["playstation"], playstation_basis: "played_history" },
      }}
      runId="psn-run"
    />,
  );
  expect(screen.getByText("Played on PlayStation")).toBeVisible();
  expect(screen.queryByText("In your library")).not.toBeInTheDocument();
  expect(screen.getByText(/Current access on PlayStation isn't verified/)).toBeVisible();
});
it("does not claim a discovery is unowned everywhere", () => {
  render(<DecisionCard item={{ ...item(), pool: "unowned" }} runId="discovery-run" />);
  expect(screen.getByText("Not found in connected library or history")).toBeVisible();
  expect(screen.queryByText("Not in your library")).not.toBeInTheDocument();
});
it("renders persisted impression identity, plain ownership and a fixed Steam CTA without diagnostics", () => {
  const i = item();
  render(<DecisionCard item={i} runId={runFixture().run.run_id} />);
  expect(screen.getByTestId("decision-card")).toHaveAttribute(
    "data-impression-id",
    i.impression_id,
  );
  expect(screen.getByText("In connected library or history")).toBeVisible();
  expect(screen.getByRole("link", { name: "Check on Steam" })).toHaveAttribute(
    "href",
    "https://store.steampowered.com/app/10",
  );
  expect(screen.queryByText(/confidence|\d+%|HIGH/)).not.toBeInTheDocument();
  expect(screen.queryByText(/coverage|Evidence support|not assessed/i)).not.toBeInTheDocument();
});
it("keeps unknown membership separate from discovery and has a useful broken-cover fallback", () => {
  const i = { ...item(), pool: "unknown" as const, ownership_label: "Library membership unknown" };
  render(<DecisionCard item={i} runId={runFixture().run.run_id} />);
  expect(screen.getByText("Library status unknown")).toBeVisible();
  fireEvent.error(screen.getByAltText(i.name));
  expect(screen.getByText(`${i.name} · cover unavailable`)).toBeVisible();
});
it("omits external action for an invalid app ID", () => {
  render(<DecisionCard item={{ ...item(), app_id: NaN }} runId={runFixture().run.run_id} />);
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});
const overlap = (appIds: number[]): RunItem => ({
  ...item(),
  shown_reason: `Shares roguelike catalog tags or facets with played titles: ${appIds
    .map((id) => `Steam app ${id}`)
    .join(", ")}.`,
  reasons: [
    `Shares roguelike catalog tags or facets with played titles: ${appIds
      .map((id) => `Steam app ${id}`)
      .join(", ")}.`,
  ],
  explanation: {
    strength: "supported",
    facts: [
      {
        kind: "played_tag_overlap",
        source: "observed_play",
        app_ids: appIds,
        detail: { facet: "roguelike" },
      },
    ],
  },
});
it("names cited played games from verified titles instead of numeric app IDs", () => {
  render(
    <DecisionCard
      item={overlap([17460, 620])}
      runId={runFixture().run.run_id}
      citedTitles={{ "17460": "Mass Effect", "620": "Portal 2" }}
    />,
  );
  expect(
    screen.getAllByText(
      "Shares roguelike with games you've played, like Mass Effect and Portal 2.",
    )[0],
  ).toBeVisible();
  expect(document.body.textContent).not.toMatch(/Steam app \d+/);
});
it("falls back to a count, never invented names, when titles are unavailable", () => {
  render(<DecisionCard item={overlap([17460, 620, 400])} runId={runFixture().run.run_id} />);
  expect(screen.getAllByText("Shares roguelike with 3 games you've played.")[0]).toBeVisible();
  expect(document.body.textContent).not.toMatch(/Steam app \d+|17460/);
});
it("falls back from the lead portrait capsule to the header before the text placeholder", () => {
  const i = item();
  const { container } = render(
    <DecisionCard item={i} runId={runFixture().run.run_id} variant="lead" />,
  );
  expect(container.querySelector("source")?.getAttribute("srcset")).toMatch(/library_600x900/);
  fireEvent.error(screen.getByAltText(i.name));
  expect(container.querySelector("source")).toBeNull();
  expect(screen.getByAltText(i.name)).toHaveAttribute("src", expect.stringMatching(/header\.jpg$/));
  fireEvent.error(screen.getByAltText(i.name));
  expect(screen.getByText(`${i.name} · cover unavailable`)).toBeVisible();
});

it("names console-only source games without inventing a Steam link for them", () => {
  render(
    <DecisionCard
      item={{
        ...item(),
        shown_reason: "Shared interests",
        explanation: {
          facts: [
            {
              kind: "played_tag_overlap",
              app_ids: [],
              detail: { facet: "soulslike", source_titles: ["Bloodborne"] },
            },
          ],
        },
      }}
      runId="native-history"
    />,
  );
  expect(
    screen.getByText("Shares soulslike with games you've played, like Bloodborne."),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: "Bloodborne" })).toBeNull();
  fireEvent.click(screen.getByText("Why this pick"));
  expect(screen.getByText("Based on: Bloodborne.")).toBeVisible();
});
