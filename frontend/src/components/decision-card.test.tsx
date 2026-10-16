import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { runFixture } from "@/test-fixtures/private-api";
import type { RunItem } from "@/lib/decision-api";
import { DecisionCard } from "./decision-card";
const item = () => runFixture().run.items[0] as RunItem;
it("renders persisted impression identity and truthful source coverage with fixed Steam CTA", () => {
  const i = item();
  render(<DecisionCard item={i} runId={runFixture().run.run_id} />);
  expect(screen.getByTestId("decision-card")).toHaveAttribute(
    "data-impression-id",
    i.impression_id,
  );
  expect(screen.getByText("In imported library")).toBeVisible();
  expect(screen.getByText(/source coverage unknown/i)).toBeVisible();
  expect(screen.getByRole("link", { name: "Check on Steam" })).toHaveAttribute(
    "href",
    "https://store.steampowered.com/app/10",
  );
  expect(screen.queryByText(/confidence|\d+%|HIGH/)).not.toBeInTheDocument();
});
it("keeps unknown membership separate from discovery and has a useful broken-cover fallback", () => {
  const i = { ...item(), pool: "unknown" as const, ownership_label: "Library membership unknown" };
  render(<DecisionCard item={i} runId={runFixture().run.run_id} />);
  expect(screen.getByText("Library membership unknown")).toBeVisible();
  fireEvent.error(screen.getByAltText(i.name));
  expect(screen.getByText(`${i.name} · cover unavailable`)).toBeVisible();
});
it("omits external action for an invalid app ID", () => {
  render(<DecisionCard item={{ ...item(), app_id: NaN }} runId={runFixture().run.run_id} />);
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});
