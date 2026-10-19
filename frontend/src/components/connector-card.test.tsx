import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { ConnectorCard, rewardLine, statusLabel } from "./connector-card";

afterEach(cleanup);

it("uses one status vocabulary for every platform", () => {
  expect(statusLabel({ kind: "not_connected" })).toBe("Not connected");
  expect(statusLabel({ kind: "importing" })).toBe("Importing");
  expect(statusLabel({ kind: "up_to_date", at: "2026-10-19T14:05:00Z" })).toMatch(/^Up to date · /);
  expect(statusLabel({ kind: "partial" })).toBe("Partly imported");
  expect(statusLabel({ kind: "attention" })).toBe("Needs attention");
  expect(statusLabel({ kind: "loading" })).toBe("Checking…");
  expect(statusLabel({ kind: "unavailable" })).toBe("Unavailable");
});

it("writes the reward from real deltas and stays silent when nothing changed", () => {
  expect(rewardLine({ games: 112, unlocks: 1340 }, "game", "achievement")).toBe(
    "+112 games and 1,340 achievements",
  );
  expect(rewardLine({ games: 1, unlocks: 1 }, "game", "trophy")).toBe("+1 game and 1 trophy");
  expect(rewardLine({ games: 3, unlocks: 0 }, "game", "trophy")).toBe("+3 games");
  expect(rewardLine({ games: 0, unlocks: 2 }, "game", "trophy")).toBe("+2 trophies");
  expect(rewardLine({ games: 0, unlocks: 0 }, "game", "trophy")).toBeNull();
});

it("renders the frame with the pill, one action, a reward and folded details", () => {
  render(
    <ConnectorCard
      id="xbox"
      tone="xbox"
      title="Xbox"
      identity="Gamer"
      status={{ kind: "up_to_date", at: "2026-10-19T14:05:00Z" }}
      body="Adds your Xbox games and achievements to your profile."
      action={<button>Sync now</button>}
      reward={{ text: "+112 games and 1,340 achievements imported from Xbox." }}
    >
      <details>
        <summary>Advanced details</summary>
        <p>Gamertag details</p>
      </details>
    </ConnectorCard>,
  );
  const region = screen.getByRole("region", { name: "Xbox" });
  expect(region).toHaveAttribute("id", "xbox");
  expect(screen.getByText("Gamer")).toBeVisible();
  expect(screen.getByText(/^Up to date · /)).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent(/\+112 games and 1,340 achievements/);
  expect(screen.getByRole("button", { name: "Sync now" })).toBeVisible();
  expect(screen.getByText("Gamertag details")).not.toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText("Gamertag details")).toBeVisible();
});

it("shows an alert with its action when something needs attention", () => {
  render(
    <ConnectorCard
      id="psn"
      tone="psn"
      title="PlayStation"
      status={{ kind: "attention" }}
      body="Adds your PlayStation games and trophies to your profile."
      alert="Your PlayStation session needs renewing."
      action={<button>Connect again</button>}
    />,
  );
  expect(screen.getByRole("alert")).toHaveTextContent("Your PlayStation session needs renewing.");
  expect(screen.getByText("Needs attention")).toBeVisible();
  expect(screen.queryByRole("status")).toBeNull();
});
