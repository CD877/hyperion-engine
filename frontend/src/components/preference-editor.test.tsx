import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AccountShell } from "./account-shell";
import { PreferenceEditor } from "./preference-editor";
import { preferencesFixture } from "@/test-fixtures/profile";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";

const fetchMock = vi.fn();
let me = structuredClone(wire.identity);
let stored = preferencesFixture({ revision: 3 });
let failStatus = 0;
let patches: Record<string, unknown>[];
function reply(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), { status });
}
beforeEach(() => {
  me = structuredClone(wire.identity);
  stored = preferencesFixture({ revision: 3 });
  failStatus = 0;
  patches = [];
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockReset().mockImplementation(async (url: string, init: RequestInit) => {
    if (url.endsWith("/me")) return reply(me);
    if (url.endsWith("/api/csrf")) return reply({ token: "test-token" });
    if (url.endsWith("/preferences") && init.method === "PATCH") {
      const body = JSON.parse(init.body as string);
      patches.push(body);
      if (failStatus)
        return reply(
          { detail: { code: failStatus === 409 ? "revision_conflict" : "unavailable" } },
          failStatus,
        );
      stored = { ...body, revision: stored.revision + 1, declared_input_revision: 4 };
      delete (stored as unknown as Record<string, unknown>).expected_revision;
    }
    return reply(stored);
  });
});
afterEach(() => vi.unstubAllGlobals());
const mount = () =>
  render(
    <AccountShell>
      <PreferenceEditor initial={stored} />
    </AccountShell>,
  );
async function edit() {
  await screen.findByLabelText("Traditional 2D fighters");
  fireEvent.change(screen.getByLabelText("Traditional 2D fighters"), { target: { value: "0.5" } });
}
it("saves the full replacement using actual revision and reloads persisted values", async () => {
  const view = mount();
  await edit();
  expect(screen.getByLabelText("Confirmed IANA timezone")).toHaveValue("");
  fireEvent.change(screen.getByLabelText("Confirmed IANA timezone"), {
    target: { value: "Europe/London" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await screen.findByText(/Corrections saved/);
  expect(patches).toEqual([
    {
      expected_revision: 3,
      facet_weights: { traditional_2d_fighter: 0.5 },
      timezone: "Europe/London",
      typical_available_minutes: null,
    },
  ]);
  view.unmount();
  mount();
  expect(await screen.findByLabelText("Traditional 2D fighters")).toHaveValue("0.5");
  expect(screen.getByText(/Preference revision: 4 · Declaration revision: 4/)).toBeInTheDocument();
  expect(screen.getByText(/Preference revision: 4/)).not.toBeVisible();
});
it("retains the user's draft after a failed save and uses safe actionable copy", async () => {
  failStatus = 503;
  mount();
  await edit();
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/could not save.*try again/i);
  expect(screen.getByLabelText("Traditional 2D fighters")).toHaveValue("0.5");
});
it("retains conflicts and requires deliberate reapply against the newly read revision", async () => {
  failStatus = 409;
  mount();
  await edit();
  stored = preferencesFixture({ revision: 4, timezone: "UTC", facet_weights: { jrpg: 2 } });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/changed.*review/i);
  expect(screen.getByLabelText("Traditional 2D fighters")).toHaveValue("0.5");
  expect(screen.getByRole("button", { name: "Save corrections" })).toBeDisabled();
  expect(await screen.findByText(/Timezone: Not confirmed → UTC/)).toBeVisible();
  expect(screen.getByText("JRPGs: No preference → Prefer more (custom)")).toBeVisible();
  expect(
    within(screen.getByRole("region", { name: "Review revision conflict" })).queryByText(
      /revision|2/i,
    ),
  ).toBeNull();
  expect(patches).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Keep my edits" }));
  failStatus = 0;
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await screen.findByText(/Corrections saved/);
  expect(patches[1].expected_revision).toBe(4);
  expect(patches[1].facet_weights).toEqual({ traditional_2d_fighter: 0.5 });
});
it("resets facet overrides to a genuinely neutral empty map without guessing timezone", async () => {
  stored = preferencesFixture({ revision: 8, facet_weights: { jrpg: 1.6 } });
  mount();
  await screen.findByLabelText("JRPGs");
  expect(screen.getByLabelText("JRPGs")).toHaveValue("1.6");
  fireEvent.click(screen.getByRole("button", { name: "Clear all genre preferences" }));
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await screen.findByText(/Corrections saved/);
  expect(patches[0]).toMatchObject({ expected_revision: 8, facet_weights: {}, timezone: null });
});
it("disables saves during checking and discards an A save result after switching to B", async () => {
  mount();
  await edit();
  let finish!: (value: Response) => void;
  fetchMock
    .mockImplementationOnce(async () => reply({ token: "test-token" }))
    .mockImplementationOnce(
      () =>
        new Promise<Response>((r) => {
          finish = r;
        }),
    );
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await waitFor(() => expect(finish).toBeTypeOf("function"));
  me = { ...me, account_incarnation: "00000000-0000-0000-0000-000000000002" };
  fireEvent.focus(window);
  await waitFor(() => expect(screen.getByLabelText("Traditional 2D fighters")).toHaveValue(""));
  await act(async () => finish(reply(preferencesFixture({ revision: 99 }))));
  expect(screen.queryByText(/Corrections saved/)).toBeNull();
  expect(screen.getByText(/Preference revision: 3/)).toBeInTheDocument();
  expect(screen.queryByText(/revision: 99/)).toBeNull();
});
it("allows a fresh save after a pending save is cancelled during same-account checking", async () => {
  mount();
  await edit();
  let finishSave!: (value: Response) => void;
  let finishCheck!: (value: Response) => void;
  fetchMock.mockImplementation(async (url: string, init: RequestInit) => {
    if (url.endsWith("/api/csrf")) return reply({ token: "test-token" });
    if (url.endsWith("/me"))
      return new Promise<Response>((r) => {
        finishCheck = r;
      });
    if (init.method === "PATCH")
      return new Promise<Response>((r) => {
        finishSave = r;
      });
    return reply(stored);
  });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await waitFor(() => expect(finishSave).toBeTypeOf("function"));
  fireEvent.focus(window);
  expect(screen.getByRole("button", { name: "Saving corrections…", hidden: true })).toBeDisabled();
  await act(async () => finishSave(reply(preferencesFixture({ revision: 4 }))));
  await act(async () => finishCheck(reply(me)));
  expect(screen.getByRole("button", { name: "Save corrections" })).toBeEnabled();
  expect(screen.getByLabelText("Traditional 2D fighters")).toHaveValue("0.5");
});
it("keeps unknown saved facets safe and blocks silent replacement", async () => {
  stored = preferencesFixture({ facet_weights: { future_facet: 1.3 } });
  mount();
  expect(await screen.findByRole("alert")).toHaveTextContent(/future_facet.*retained/i);
  expect(screen.getByRole("button", { name: "Save corrections" })).toBeDisabled();
  expect(patches).toHaveLength(0);
});
it("reloads latest saved preferences only after deliberate conflict review", async () => {
  failStatus = 409;
  mount();
  await edit();
  stored = preferencesFixture({ revision: 4, facet_weights: { jrpg: 2 } });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  fireEvent.click(await screen.findByRole("button", { name: "Reload saved preferences" }));
  expect(screen.getByLabelText("Traditional 2D fighters")).toHaveValue("");
  expect(screen.getByLabelText("JRPGs")).toHaveValue("2");
  expect(patches).toHaveLength(1);
});
it("keeps invalid timezone drafts local and records time only as an explicit declaration", async () => {
  mount();
  await edit();
  fireEvent.change(screen.getByLabelText("Confirmed IANA timezone"), {
    target: { value: "Not/AZone" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/valid IANA/);
  expect(screen.getByLabelText("Confirmed IANA timezone")).toHaveValue("Not/AZone");
  expect(patches).toHaveLength(0);
  fireEvent.change(screen.getByLabelText("Confirmed IANA timezone"), { target: { value: "UTC" } });
  fireEvent.click(screen.getByText("How much time you usually have"));
  fireEvent.change(screen.getByLabelText("Typical time available"), { target: { value: "30" } });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await screen.findByText(/Corrections saved/);
  expect(patches[0]).toMatchObject({ timezone: "UTC", typical_available_minutes: 30 });
  expect(screen.getByText(/does not use it to filter suggestions/)).toBeVisible();
});
it("retains a latest-only unknown facet across reapply until a deliberate reset", async () => {
  failStatus = 409;
  mount();
  await edit();
  stored = preferencesFixture({ revision: 4, facet_weights: { future_facet: 1.3 } });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  fireEvent.click(await screen.findByRole("button", { name: "Keep my edits" }));
  expect(screen.getByLabelText("Traditional 2D fighters")).toHaveValue("0.5");
  expect(screen.getByRole("button", { name: "Save corrections" })).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent(/future_facet.*retained/i);
  expect(patches).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Clear all genre preferences" }));
  expect(screen.getByRole("button", { name: "Save corrections" })).toBeEnabled();
  failStatus = 0;
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await screen.findByText(/Corrections saved/);
  expect(patches).toHaveLength(2);
  expect(patches[1]).toMatchObject({ expected_revision: 4, facet_weights: {} });
});
it("retains an offset timezone draft with named-zone guidance and sends no PATCH", async () => {
  mount();
  await edit();
  fireEvent.change(screen.getByLabelText("Confirmed IANA timezone"), {
    target: { value: "+01:00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/Europe\/London or UTC/);
  expect(screen.getByLabelText("Confirmed IANA timezone")).toHaveValue("+01:00");
  expect(patches).toHaveLength(0);
});
