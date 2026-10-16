import { expect, it, vi } from "vitest";
const redirect = vi.hoisted(() =>
  vi.fn((path: string) => {
    throw new Error(`redirect:${path}`);
  }),
);
vi.mock("next/navigation", () => ({ redirect }));
import RecommendPage from "./page";
it("converges the legacy entry to canonical current without carrying old settings", async () => {
  await expect(
    RecommendPage({
      searchParams: Promise.resolve({
        mode: "mood",
        scope: "discovery",
        next: "https://evil.test",
      }),
    }),
  ).rejects.toThrow("redirect:/decision-report");
});
it("preserves only a validated historical run UUID", async () => {
  await expect(
    RecommendPage({
      searchParams: Promise.resolve({ run: "00000000-0000-0000-0000-000000000002", mode: "mood" }),
    }),
  ).rejects.toThrow("redirect:/decision-report?run=00000000-0000-0000-0000-000000000002");
  await expect(
    RecommendPage({ searchParams: Promise.resolve({ run: "../../me/export" }) }),
  ).rejects.toThrow("redirect:/decision-report");
});
