import { beforeEach, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { GameStateEditor } from "./game-state-editor";
import { setAccountSession, invalidateClientSession } from "@/lib/api";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 75 };
let sent: Record<string, unknown>[];
let conflict: boolean;
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  sent = [];
  conflict = false;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    if (String(url).endsWith("/api/csrf")) return new Response(JSON.stringify({ token: "a" }));
    if (init?.method !== "PATCH")
      return new Response(JSON.stringify({ ...wire.game_state, revision: sent.length ? 2 : 0 }));
    const body = JSON.parse(String(init.body));
    sent.push(body);
    if (conflict)
      return new Response(JSON.stringify({ detail: wire.errors.revision_conflict }), {
        status: 409,
      });
    return new Response(JSON.stringify({ ...wire.game_state, ...body, revision: 1 }));
  });
});
it("keeps status, explicit exclusion and enjoyment independent and uses revisioned replacement", async () => {
  const changed = vi.fn();
  render(<GameStateEditor appId={10} scope={scope} onSaved={changed} />);
  await screen.findByLabelText("Game status");
  await userEvent.selectOptions(screen.getByLabelText("Game status"), "dropped");
  await userEvent.click(screen.getByLabelText("Exclude from future suggestions"));
  await userEvent.click(screen.getByRole("button", { name: "Save game correction" }));
  expect(sent[0]).toEqual({
    expected_revision: 0,
    status: "dropped",
    excluded: true,
    enjoyment: null,
    platform: null,
    note: null,
  });
  expect(changed).toHaveBeenCalledTimes(1);
});
it("retains the draft on conflict and explicitly reloads revision before reapply", async () => {
  conflict = true;
  render(<GameStateEditor appId={10} scope={scope} />);
  await screen.findByLabelText("Game status");
  await userEvent.selectOptions(screen.getByLabelText("Game status"), "played_elsewhere");
  await userEvent.type(screen.getByLabelText("Correction note"), "My draft");
  await userEvent.click(screen.getByRole("button", { name: "Save game correction" }));
  expect(await screen.findByText(/another view.*draft/i)).toBeVisible();
  expect(screen.getByLabelText("Game status")).toHaveValue("played_elsewhere");
  await userEvent.click(screen.getByRole("button", { name: "Reload revision, keep draft" }));
  conflict = false;
  await userEvent.click(screen.getByRole("button", { name: "Save game correction" }));
  expect(sent[1]).toMatchObject({
    expected_revision: 2,
    status: "played_elsewhere",
    note: "My draft",
  });
});
