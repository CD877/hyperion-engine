import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import {
  DecisionOptions,
  MODE_HINTS,
  MODE_LABELS,
  POOL_LABELS,
  SCOPE_HINTS,
  SCOPE_LABELS,
} from "./decision-options";

afterEach(cleanup);

it("shows a visible label and plain-language choices for the match mode", () => {
  const change = vi.fn();
  render(<DecisionOptions mode="similar" onModeChange={change} />);
  expect(screen.getByText("Based on")).toBeVisible();
  expect(screen.getByRole("button", { name: "Favourites" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  fireEvent.click(screen.getByRole("button", { name: "Recent play" }));
  expect(change).toHaveBeenCalledWith("mood");
});

it("tells the player what recent play means and what to expect from it", () => {
  expect(MODE_HINTS.mood).toMatch(/last 2 weeks/);
  expect(MODE_HINTS.mood).toMatch(/one genre/);
  expect(Object.values(MODE_LABELS)).not.toContain("Recent games");
});

it("explains every scope and keeps ownership wording to connected accounts", () => {
  expect(Object.keys(SCOPE_HINTS).sort()).toEqual(Object.keys(SCOPE_LABELS).sort());
  expect(SCOPE_LABELS.either).toBe("Both");
  expect(POOL_LABELS.unowned).toBe("Not in your connected accounts");
  expect(POOL_LABELS.unknown).toBe("Not sure if you have it");
});
