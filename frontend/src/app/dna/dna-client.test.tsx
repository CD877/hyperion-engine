import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AccountShell } from "@/components/account-shell";
import { DnaClient } from "./dna-client";
import { preferencesFixture, profileFixture, richProfileFixture } from "@/test-fixtures/profile";
import wire from "../../../../docs/contracts/fixtures/private-api-v1.json";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => "/dna",
}));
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
  const page = screen
    .getByRole("heading", { level: 1, name: "Your evidence profile" })
    .closest("header")!.parentElement!;
  expect(page.textContent).not.toContain(me.steam_id);
  expect(screen.getByText(/Profile version:/)).not.toBeVisible();
  expect(screen.getByText(/Preference revision:/)).not.toBeVisible();
  const order = [
    screen.getByRole("region", { name: "What Hyperion understands about you" }),
    screen.getByRole("heading", { name: "Your preferences" }),
    screen.getByRole("heading", { name: "Your data" }),
  ];
  expect(
    order[0].compareDocumentPosition(order[1]) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(
    order[1].compareDocumentPosition(order[2]) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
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
  await screen.findByText(/No usable connected history is available yet/);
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
it("adopts reloaded persisted timezone and declarations in DNA without another PATCH or run", async () => {
  let stored = preferencesFixture({ revision: 3 });
  let patches = 0;
  let profileReads = 0;
  fetchMock.mockImplementation(async (url: string, init: RequestInit) => {
    if (url.endsWith("/me")) return reply(me);
    if (url.endsWith("/api/csrf")) return reply({ token: "test-token" });
    if (url.endsWith("/profile")) {
      ++profileReads;
      const profile = richProfileFixture();
      if (stored.typical_available_minutes !== null) {
        const declaration = profile.evidence.observations.find(
          (o) => o.id === "declared_typical_available_minutes",
        )!;
        declaration.value = stored.typical_available_minutes;
        declaration.source_class = "declared";
      }
      return reply(profile);
    }
    if (url.endsWith("/preferences") && init.method === "PATCH") {
      ++patches;
      return reply({ detail: { code: "revision_conflict" } }, 409);
    }
    if (url.endsWith("/preferences")) return reply(stored);
    throw new Error("Unexpected request");
  });
  render(
    <AccountShell>
      <DnaClient />
    </AccountShell>,
  );
  await screen.findByLabelText("Confirmed IANA timezone");
  await screen.findByText(/Timezone not confirmed/);
  stored = preferencesFixture({
    revision: 4,
    declared_input_revision: 1,
    timezone: "Europe/London",
    typical_available_minutes: 30,
  });
  fireEvent.change(screen.getByLabelText("Traditional 2D fighters"), { target: { value: "0.5" } });
  fireEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  fireEvent.click(await screen.findByRole("button", { name: "Reload saved preferences" }));
  expect(screen.getByLabelText("Confirmed IANA timezone")).toHaveValue("Europe/London");
  await waitFor(() => expect(screen.queryByText(/Timezone not confirmed/)).toBeNull());
  expect(
    await screen.findByRole("heading", { name: "Declared typical available time · You told us" }),
  ).toBeVisible();
  expect(screen.getByText("30 minutes", { selector: "p" })).toBeVisible();
  expect(screen.getAllByText(/Europe\/London/).length).toBeGreaterThan(0);
  expect(profileReads).toBe(2);
  expect(patches).toBe(1);
  expect(screen.queryByText(/Corrections saved/)).toBeNull();
  expect(fetchMock.mock.calls.some(([url]) => url.includes("/recommend"))).toBe(false);
});
it("offers real privacy controls alongside a zero-history preferences/skip route", async () => {
  fetchMock.mockImplementation(async (url: string) =>
    reply(
      url.endsWith("/me") ? me : url.endsWith("/profile") ? profileFixture() : preferencesFixture(),
    ),
  );
  render(
    <AccountShell>
      <DnaClient />
    </AccountShell>,
  );
  expect(await screen.findByText(/No usable connected history is available yet/)).toBeVisible();
  expect(screen.getByLabelText("Traditional 2D fighters")).toHaveValue("");
  expect(screen.getByRole("link", { name: /Skip corrections/ })).toHaveAttribute(
    "href",
    "/decision-report",
  );
  expect(screen.getByRole("link", { name: /Explore with limited data/ })).toHaveAttribute(
    "href",
    "/decision-report",
  );
  expect(screen.getByRole("button", { name: "Download my data" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Delete my Hyperion data" })).toBeVisible();
  expect(fetchMock.mock.calls.some(([url]) => url.includes("/export"))).toBe(false);
});
