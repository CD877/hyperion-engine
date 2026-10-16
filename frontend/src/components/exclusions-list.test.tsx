import { beforeEach, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AccountShell } from "./account-shell";
import { ExclusionsList } from "./exclusions-list";
import { invalidateClientSession } from "@/lib/api";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
const response = (x: unknown, status = 200) => new Response(JSON.stringify(x), { status });
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
});
it("lists exclusions with explicit account scope and corrects D2 state without deleting other reports", async () => {
  let excluded = true;
  const patches: Record<string, unknown>[] = [];
  const fetcher = vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    const path = new URL(String(url)).pathname;
    if (path === "/me") return response(wire.identity);
    if (path === "/api/csrf") return response({ token: "a" });
    expect(new Headers(init?.headers).get("X-Account-Incarnation")).toBe(
      wire.identity.account_incarnation,
    );
    if (path === "/exclusions")
      return response({
        exclusions: excluded
          ? [{ app_id: 10, name: "Synthetic Exclusion", platform: "Other" }]
          : [],
      });
    if (path === "/library/games/10/state") {
      if (init?.method === "PATCH") {
        patches.push(JSON.parse(String(init.body)));
        excluded = false;
        return response({ ...wire.game_state, ...patches[0], revision: 4 });
      }
      return response({
        ...wire.game_state,
        status: "played_elsewhere",
        excluded: true,
        enjoyment: "enjoyed",
        platform: "Other",
        note: "Preserved",
        revision: 3,
      });
    }
    throw new Error(path);
  });
  render(
    <AccountShell>
      <ExclusionsList />
    </AccountShell>,
  );
  await screen.findByText("Synthetic Exclusion");
  await userEvent.click(
    screen.getByRole("button", { name: "Review correction for Synthetic Exclusion" }),
  );
  await screen.findByLabelText("Game status");
  await userEvent.click(screen.getByLabelText("Exclude from future suggestions"));
  await userEvent.click(screen.getByRole("button", { name: "Save game correction" }));
  await screen.findByText("No games are explicitly excluded.");
  expect(patches).toEqual([
    {
      expected_revision: 3,
      status: "played_elsewhere",
      excluded: false,
      enjoyment: "enjoyed",
      platform: "Other",
      note: "Preserved",
    },
  ]);
  expect(fetcher.mock.calls.some((c) => c[1]?.method === "DELETE")).toBe(false);
});
