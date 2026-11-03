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
  fireEvent.change(screen.getByLabelText("Playing with others"), { target: { value: "solo" } });
  expect(apply).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Update suggestions" }));
  expect(apply).toHaveBeenCalledWith({ ...context, social: "solo" });
  expect(screen.queryByLabelText("Time available")).not.toBeInTheDocument();
  expect(screen.queryByLabelText(/energy/i)).not.toBeInTheDocument();
  // The unsupported declaration must not look like a filter.
  expect(screen.getByLabelText("Playing with others")).toHaveAccessibleDescription(
    /doesn't filter suggestions/i,
  );
});
const assessments = [
  {
    field: "social" as const,
    requested_value: "coop",
    status: "not_assessed" as const,
    reason: "No reliable mode evidence.",
    evidence_ids: [],
  },
  {
    field: "discovery" as const,
    requested_value: "familiar",
    status: "conflict" as const,
    reason: "No familiar candidates.",
    evidence_ids: [],
  },
];
it("shows only conflicts by default, with deliberate choices", () => {
  render(<ContextAssessments assessments={assessments} onChangeContext={() => {}} />);
  expect(screen.getByText(/Adventurousness conflict: No familiar candidates/)).toBeVisible();
  expect(screen.queryByText(/Playing with others/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Change filters" })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Show anyway" }));
  expect(screen.getByText(/can't confirm they fit your filters/)).toBeVisible();
});
it("renders nothing when nothing conflicts", () => {
  const { container } = render(<ContextAssessments assessments={[assessments[0]]} />);
  expect(container).toBeEmptyDOMElement();
});
it("lists every assessment in plain language for report details, never as fit", () => {
  render(<ContextAssessments assessments={assessments} showAll />);
  expect(screen.getByText(/Playing with others: not checked/)).toBeVisible();
  expect(screen.queryByText(/not_assessed|versioned|quota/i)).not.toBeInTheDocument();
});

it("stages a platform filter with all connected history retained and defaults old context to all", () => {
  const apply = vi.fn();
  render(<DecisionContextControls context={context} onApply={apply} />);
  expect(screen.getByLabelText("Platform")).toHaveValue("all");
  expect(screen.getByLabelText("Platform")).toHaveAccessibleDescription(/all connected.*history/i);
  fireEvent.change(screen.getByLabelText("Platform"), { target: { value: "playstation" } });
  expect(apply).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Update suggestions" }));
  expect(apply).toHaveBeenCalledWith({ ...context, platform: "playstation" });
});
