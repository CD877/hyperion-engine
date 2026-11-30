import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useState } from "react";
import { AccountShell, useAccountScope } from "./account-shell";
import { identityFixture } from "@/test-fixtures/private-api";
import { invalidateClientSession, jsonRequest } from "@/lib/api";
const reply = (v: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(v), { status });
let me = identityFixture();
let signedIn = true;
let logoutStatus = 204;
let fetchMock: ReturnType<typeof vi.fn>;
function Child() {
  const scope = useAccountScope();
  const [draft, setDraft] = useState("");
  return (
    <>
      <output>
        {scope.steamId}:{scope.accountIncarnation}:{scope.epoch}
      </output>
      <input aria-label="draft" value={draft} onChange={(e) => setDraft(e.target.value)} />
    </>
  );
}
beforeEach(() => {
  invalidateClientSession();
  me = identityFixture();
  signedIn = true;
  logoutStatus = 204;
  history.replaceState({}, "", "/");
  fetchMock = vi.fn(async (url: string) =>
    url.endsWith("/me")
      ? reply(me, signedIn ? 200 : 401)
      : url.endsWith("/api/csrf")
        ? reply({ token: "t" })
        : reply({}, logoutStatus),
  );
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it("offers logged-out Steam login with generic callback failure", async () => {
  signedIn = false;
  history.replaceState({}, "", "/?error=auth_failed&secret=unsafe");
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  expect(await screen.findByRole("link", { name: /connect steam/i })).toHaveAttribute(
    "href",
    "http://localhost:8000/auth/steam/login",
  );
  expect(screen.getByText(/could not connect/i)).toBeVisible();
  expect(screen.queryByText(/unsafe/)).toBeNull();
  expect(screen.queryByLabelText("draft")).toBeNull();
  expect(new Headers(fetchMock.mock.calls[0][1]?.headers).has("X-Account-Incarnation")).toBe(false);
});
it.each(["76561198000001002", "76561198000001001"])(
  "fences adjacent huge IDs and same-ID new incarnation (%s)",
  async (next) => {
    me = { ...me, steam_id: "76561198000001001" };
    render(
      <AccountShell>
        <Child />
      </AccountShell>,
    );
    await screen.findByLabelText("draft");
    const first = screen.getByText(/76561198000001001:00000000/).textContent;
    fireEvent.change(screen.getByLabelText("draft"), { target: { value: "A draft" } });
    me = { steam_id: next, account_incarnation: "00000000-0000-0000-0000-000000000002" };
    fireEvent.focus(window);
    await waitFor(() =>
      expect(
        screen.getByText(new RegExp(`${next}:00000000-0000-0000-0000-000000000002`)),
      ).toBeVisible(),
    );
    expect(screen.getByLabelText("draft")).toHaveValue("");
    expect(
      screen.getByText(new RegExp(`${next}:00000000-0000-0000-0000-000000000002`)).textContent,
    ).not.toBe(first);
  },
);
it("successful logout clears descendants and reconnects even to same incarnation", async () => {
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  fireEvent.change(screen.getByLabelText("draft"), { target: { value: "old" } });
  fireEvent.click(screen.getByRole("button", { name: /sign out/i }));
  await screen.findByRole("link", { name: /connect steam/i });
  expect(screen.queryByLabelText("draft")).toBeNull();
  fireEvent.focus(window);
  expect(await screen.findByLabelText("draft")).toHaveValue("");
});
it("rejected logout keeps account and exposes an actionable error", async () => {
  logoutStatus = 403;
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  fireEvent.click(screen.getByRole("button", { name: /sign out/i }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/sign out/i);
  expect(screen.getByLabelText("draft")).toBeVisible();
});
it("an authenticated 401 hides old data and exposes reconnect", async () => {
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  const scope = {
    accountIncarnation: me.account_incarnation,
    epoch: Number(
      screen
        .getByText(/76561198000000001:00000000/)
        .textContent!.split(":")
        .at(-1),
    ),
  };
  fetchMock.mockResolvedValueOnce(reply({}, 401));
  await expect(jsonRequest("/private", {}, scope)).rejects.toMatchObject({ status: 401 });
  await screen.findByRole("link", { name: /connect steam/i });
  expect(screen.queryByLabelText("draft")).toBeNull();
});
it("only the newest overlapping /me bootstrap may publish identity", async () => {
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  let resolveOld!: (v: Response) => void;
  fetchMock.mockImplementationOnce(
    () =>
      new Promise<Response>((r) => {
        resolveOld = r;
      }),
  );
  fireEvent.focus(window);
  me = {
    steam_id: "76561198000001002",
    account_incarnation: "00000000-0000-0000-0000-000000000002",
  };
  fireEvent(window, new Event("pageshow"));
  await screen.findByText(/76561198000001002:00000000/);
  await act(async () => {
    resolveOld(reply(identityFixture()));
  });
  await waitFor(() => expect(screen.getByText(/76561198000001002:00000000/)).toBeVisible());
  expect(screen.queryByText(/76561198000000001:00000000/)).toBeNull();
});
it("a delayed identity revalidation cannot undo logout", async () => {
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  let resolveOld!: (v: Response) => void;
  fetchMock.mockImplementationOnce(
    () =>
      new Promise<Response>((r) => {
        resolveOld = r;
      }),
  );
  fireEvent.focus(window);
  invalidateClientSession("logout");
  await screen.findByRole("link", { name: /connect steam/i });
  await act(async () => {
    resolveOld(reply(me));
  });
  await waitFor(() => expect(screen.queryByLabelText("draft")).toBeNull());
});
it("a shell remount cannot reuse an earlier local session epoch", async () => {
  const first = render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  const oldEpoch = Number(
    screen
      .getByText(/76561198000000001:00000000/)
      .textContent!.split(":")
      .at(-1),
  );
  let resolveOld!: (v: Response) => void;
  fetchMock.mockImplementationOnce(
    () =>
      new Promise<Response>((r) => {
        resolveOld = r;
      }),
  );
  const old = jsonRequest(
    "/private",
    {},
    { accountIncarnation: me.account_incarnation, epoch: oldEpoch },
  );
  const rejected = expect(old).rejects.toMatchObject({ code: "account_context_changed" });
  first.unmount();
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  await act(async () => {
    resolveOld(reply({ old: true }));
  });
  await rejected;
});
it("a pending A logout cannot leave the new B account stuck signing out", async () => {
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  await screen.findByLabelText("draft");
  let resolveLogout!: (v: Response) => void;
  fetchMock.mockResolvedValueOnce(reply({ token: "A" })).mockImplementationOnce(
    () =>
      new Promise<Response>((r) => {
        resolveLogout = r;
      }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  me = {
    steam_id: "76561198000001002",
    account_incarnation: "00000000-0000-0000-0000-000000000002",
  };
  fireEvent.focus(window);
  await screen.findByText(/76561198000001002:00000000/);
  expect(screen.getByRole("button", { name: "Sign out" })).toBeEnabled();
  await act(async () => {
    resolveLogout(reply({}, 401));
  });
  expect(screen.getByText(/76561198000001002:00000000/)).toBeVisible();
});
it("confirms the connection without displaying the Steam identifier", async () => {
  render(
    <AccountShell>
      <p>child</p>
    </AccountShell>,
  );
  expect(await screen.findByText("Steam connected")).toBeVisible();
  expect(screen.queryByText(new RegExp(me.steam_id))).toBeNull();
  expect(document.body.textContent).not.toContain(me.steam_id);
});
it("signed out shows the landing, no private nav, and no landing while checking", async () => {
  signedIn = false;
  render(
    <AccountShell>
      <Child />
    </AccountShell>,
  );
  expect(screen.queryByRole("heading", { name: "What should you play tonight?" })).toBeNull();
  expect(screen.getByTestId("account-status")).toHaveAttribute("role", "status");
  expect(
    await screen.findByRole("heading", { name: "What should you play tonight?" }),
  ).toBeVisible();
  expect(screen.getByText("Your real history.")).toBeVisible();
  expect(screen.queryByRole("link", { name: /play next/i })).toBeNull();
  expect(screen.queryByRole("link", { name: /profile/i })).toBeNull();
  expect(screen.getByTestId("account-status")).not.toHaveAttribute("data-steam-id");
});
