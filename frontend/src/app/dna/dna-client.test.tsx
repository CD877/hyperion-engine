import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AccountShell } from "@/components/account-shell";
import { DnaClient } from "./dna-client";
import { preferencesFixture, profileFixture, richProfileFixture } from "@/test-fixtures/profile";
import wire from "../../../../docs/contracts/fixtures/private-api-v1.json";
const fetchMock = vi.fn();
let me = structuredClone(wire.identity);
const reply = (v: unknown, status = 200) => new Response(JSON.stringify(v), { status });
beforeEach(() => {
  me = structuredClone(wire.identity);
  vi.stubGlobal("fetch", fetchMock);
  fetchMock
    .mockReset()
    .mockImplementation(async (url: string) =>
      reply(
        url.endsWith("/me")
          ? me
          : url.endsWith("/profile")
            ? richProfileFixture()
            : preferencesFixture(),
      ),
    );
});
afterEach(() => vi.unstubAllGlobals());
it("loads the strict profile envelope and the real preferences destination", async () => {
  render(
    <AccountShell>
      <DnaClient />
    </AccountShell>,
  );
  expect(
    await screen.findByRole("heading", { name: "Session duration · Not known" }),
  ).toBeVisible();
  expect(screen.getByRole("heading", { name: "Your preferences" })).toHaveAttribute(
    "id",
    "preferences",
  );
  const calls = fetchMock.mock.calls.filter(
    ([url]) => url.endsWith("/profile") || url.endsWith("/preferences"),
  );
  expect(calls).toHaveLength(2);
  for (const [, init] of calls)
    expect(new Headers(init.headers).get("X-Account-Incarnation")).toBe(me.account_incarnation);
});
it("offers corrections and skip even when profile loading fails", async () => {
  fetchMock.mockImplementation(async (url: string) =>
    url.endsWith("/profile")
      ? reply({}, 503)
      : reply(url.endsWith("/me") ? me : preferencesFixture()),
  );
  render(
    <AccountShell>
      <DnaClient />
    </AccountShell>,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(/could not load your profile/i);
  expect(await screen.findByLabelText("Traditional 2D fighters")).toBeVisible();
  expect(screen.getByRole("link", { name: /Skip corrections/ })).toBeVisible();
});
it("hides a delayed A profile read after same-ID new-incarnation switch", async () => {
  let finish!: (v: Response) => void;
  let profileCalls = 0;
  fetchMock.mockImplementation(async (url: string) => {
    if (url.endsWith("/profile") && profileCalls++ === 0)
      return new Promise<Response>((r) => {
        finish = r;
      });
    return reply(
      url.endsWith("/me") ? me : url.endsWith("/profile") ? profileFixture() : preferencesFixture(),
    );
  });
  render(
    <AccountShell>
      <DnaClient />
    </AccountShell>,
  );
  await waitFor(() => expect(finish).toBeTypeOf("function"));
  me = { ...me, account_incarnation: "00000000-0000-0000-0000-000000000002" };
  fireEvent.focus(window);
  await screen.findByText(/No observations are available yet/);
  await act(async () => finish(reply(richProfileFixture())));
  expect(screen.queryByRole("heading", { name: "Session duration · Not known" })).toBeNull();
});
it("cannot replace a saved timezone with an older same-account preference read", async () => {
  let stored = preferencesFixture();
  let preferenceReads = 0;
  let finishOld!: (v: Response) => void;
  fetchMock.mockImplementation(async (url: string, init: RequestInit) => {
    if (url.endsWith("/me")) return reply(me);
    if (url.endsWith("/profile")) return reply(richProfileFixture());
    if (url.endsWith("/api/csrf")) return reply({ token: "test-token" });
    if (init.method === "PATCH") {
      stored = preferencesFixture({ revision: 1, timezone: "Europe/London" });
      return reply(stored);
    }
    if (preferenceReads++ === 1)
      return new Promise<Response>((r) => {
        finishOld = r;
      });
    return reply(stored);
  });
  render(
    <AccountShell>
      <DnaClient />
    </AccountShell>,
  );
  await screen.findByLabelText("Confirmed IANA timezone");
  fireEvent.focus(window);
  await waitFor(() => expect(finishOld).toBeTypeOf("function"));
  fireEvent.change(screen.getByLabelText("Confirmed IANA timezone"), {
    target: { value: "Europe/London" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  await screen.findByText(/Corrections saved/);
  await act(async () => finishOld(reply(preferencesFixture())));
  await screen.findByRole("heading", { name: "Session duration · Not known" });
  expect(screen.queryByText(/Timezone not confirmed/)).toBeNull();
  expect(screen.getAllByText(/Europe\/London/).length).toBeGreaterThan(0);
});
