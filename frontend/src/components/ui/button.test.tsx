import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Button, buttonClass } from "./button";

describe("buttonClass", () => {
  it("gives each variant distinct classes with the shared base", () => {
    const all = (["primary", "secondary", "quiet", "danger"] as const).map(
      (variant) => buttonClass({ variant }),
    );
    expect(new Set(all).size).toBe(4);
    for (const c of all) {
      expect(c).toContain("rounded-full");
      expect(c).toContain("focus-visible:ring-indigo-300");
    }
  });

  it("sizes differ and md is the default", () => {
    expect(buttonClass({ size: "lg" })).toContain("px-6");
    expect(buttonClass()).toBe(buttonClass({ variant: "primary", size: "md" }));
  });
});

describe("Button", () => {
  it("defaults to type button and forwards disabled", () => {
    render(<Button disabled>Go</Button>);
    const el = screen.getByRole("button", { name: "Go" });
    expect(el).toHaveAttribute("type", "button");
    expect(el).toBeDisabled();
  });

  it("lets type submit through", () => {
    render(<Button type="submit">Send</Button>);
    expect(screen.getByRole("button", { name: "Send" })).toHaveAttribute(
      "type",
      "submit",
    );
  });
});
