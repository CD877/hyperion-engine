import { expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { DecisionContextControls, ContextAssessments } from "./decision-context";
const context = {
  available_minutes: null,
  energy: "any" as const,
  social: "any" as const,
  discovery: "balanced" as const,
};
it("stages social/discovery changes and applies once without active unavailable time/energy filters", () => {
  const apply = vi.fn();
  render(<DecisionContextControls context={context} onApply={apply} />);
  fireEvent.change(screen.getByLabelText("Social preference"), { target: { value: "solo" } });
  expect(apply).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Apply context" }));
  expect(apply).toHaveBeenCalledWith({ ...context, social: "solo" });
  expect(screen.queryByLabelText("Time available")).not.toBeInTheDocument();
  expect(screen.getByText(/time and energy fit are not assessed/i)).toBeInTheDocument();
});
it("renders returned unassessed social evidence and conflict as a limitation with deliberate choices", () => {
  render(
    <ContextAssessments
      assessments={[
        {
          field: "social",
          requested_value: "coop",
          status: "not_assessed",
          reason: "No reliable mode evidence.",
          evidence_ids: [],
        },
        {
          field: "discovery",
          requested_value: "familiar",
          status: "conflict",
          reason: "No familiar candidates.",
          evidence_ids: [],
        },
      ]}
      onChangeContext={() => {}}
    />,
  );
  expect(
    screen.getByText(/Social preference not assessed: No reliable mode evidence/),
  ).toBeVisible();
  expect(screen.getByText(/Discovery conflict: No familiar candidates/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Change context" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Explore anyway" })).toBeVisible();
});
