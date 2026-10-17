import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import userEvent from "@testing-library/user-event";
import { AccountShell } from "./account-shell";
import { PrivacyControls } from "./privacy-controls";
const router = vi.hoisted(() => ({ replace: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/dna" }));
const fetchMock = vi.fn();
let me = structuredClone(wire.identity);
let exportResponse: () => Promise<Response>;
let deletion: () => Promise<Response>;
const createUrl = vi.fn();
const revokeUrl = vi.fn();
const download = vi.fn();
const reply = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
beforeEach(() => {
  me = structuredClone(wire.identity);
  router.replace.mockReset();
  exportResponse = async () =>
    new Response(JSON.stringify(wire.privacy_export_header), {
      headers: { "Content-Type": "application/json" },
    });
  deletion = async () => new Response(null, { status: 204 });
  createUrl.mockReset().mockReturnValue("blob:private-test");
  revokeUrl.mockReset();
  download.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal(
    "URL",
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revokeUrl }),
  );
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    download({ href: this.href, filename: this.download });
  });
  fetchMock.mockReset().mockImplementation(async (url: string, init: RequestInit) => {
    if (url.endsWith("/me") && init.method === "DELETE") return deletion();
    if (url.endsWith("/me")) return reply(me);
    if (url.endsWith("/api/csrf")) return reply({ token: "synthetic-token" });
    if (url.endsWith("/me/export")) return exportResponse();
    if (url.endsWith("/auth/logout")) return new Response(null, { status: 204 });
    throw new Error("Unexpected request");
  });
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const mount = () =>
  render(
    <AccountShell>
      <PrivacyControls />
    </AccountShell>,
  );
async function confirm() {
  fireEvent.click(await screen.findByRole("button", { name: "Delete my Hyperion data" }));
  fireEvent.click(screen.getByRole("checkbox", { name: /I understand/ }));
  fireEvent.click(screen.getByRole("button", { name: "Permanently delete my Hyperion data" }));
}
it("waits for the complete export body, uses a fixed filename and revokes object URLs", async () => {
  let finish!: (blob: Blob) => void;
  exportResponse = async () => {
    const response = new Response("", { headers: { "Content-Type": "application/json" } });
    vi.spyOn(response, "blob").mockImplementation(
      () =>
        new Promise<Blob>((r) => {
          finish = r;
        }),
    );
    return response;
  };
  const view = mount();
  fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
  await waitFor(() => expect(finish).toBeTypeOf("function"));
  expect(createUrl).not.toHaveBeenCalled();
  expect(download).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: /Preparing private download/ })).toBeDisabled();
  await act(async () => finish(new Blob([JSON.stringify(wire.privacy_export_header)])));
  expect(download).toHaveBeenCalledWith({
    href: "blob:private-test",
    filename: "hyperion-owner-export.json",
  });
  expect(await screen.findByText(/Export download started/)).toBeVisible();
  view.unmount();
  expect(revokeUrl).toHaveBeenCalledWith("blob:private-test");
});
it("explains active-data, Steam, shared catalog and backup scope before explicit confirmation", async () => {
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "Delete my Hyperion data" }));
  expect(screen.getByText(/Your Steam account and games are not deleted/)).toBeVisible();
  expect(screen.getByText(/Shared game catalog/)).toBeVisible();
  expect(screen.getByText(/offline backups.*not immediately erased/i)).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Permanently delete my Hyperion data" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Cancel deletion" }));
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(fetchMock.mock.calls.some(([, init]) => init.method === "DELETE")).toBe(false);
});
it("clears account descendants and returns to signed-out home after confirmed deletion", async () => {
  mount();
  await confirm();
  await screen.findByRole("link", { name: "Connect Steam" });
  expect(screen.queryByRole("button", { name: "Download my data" })).toBeNull();
  expect(router.replace).toHaveBeenCalledWith("/");
});
it("retains confirmation and truthful uncertainty on503, with a deliberate retry", async () => {
  deletion = async () => reply({ detail: { code: "privacy_unavailable" } }, 503);
  mount();
  await confirm();
  expect(await screen.findByRole("alert")).toHaveTextContent(/may already have revoked/);
  expect(screen.queryByText(/still active|nothing was deleted/i)).toBeNull();
  expect(screen.getByRole("checkbox", { name: /I understand/ })).toBeChecked();
  expect(router.replace).not.toHaveBeenCalled();
  deletion = async () => new Response(null, { status: 204 });
  fireEvent.click(screen.getByRole("button", { name: "Permanently delete my Hyperion data" }));
  await screen.findByRole("link", { name: "Connect Steam" });
});
it.each([401, 403])(
  "handles export authorization%s through the real scoped transport",
  async (status) => {
    exportResponse = async () => reply({ detail: { code: "forbidden" } }, status);
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
    if (status === 401) await screen.findByRole("link", { name: "Connect Steam" });
    else expect(await screen.findByRole("alert")).toHaveTextContent(/could not download/i);
    expect(createUrl).not.toHaveBeenCalled();
    expect(download).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.filter(([url]) => url.endsWith("/me/export"))).toHaveLength(1);
  },
);
it("does not download a stream that fails partway through its body", async () => {
  exportResponse = async () =>
    new Response(
      new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode('{"schema_version":1'));
          controller.error(new Error("synthetic disconnect"));
        },
      }),
      { headers: { "Content-Type": "application/json" } },
    );
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/could not download/i);
  expect(download).not.toHaveBeenCalled();
  expect(createUrl).not.toHaveBeenCalled();
});
it("aborts export on sign-out and ignores its late body", async () => {
  let finish!: (blob: Blob) => void;
  let signal!: AbortSignal;
  exportResponse = async () => {
    const response = new Response("", { headers: { "Content-Type": "application/json" } });
    vi.spyOn(response, "blob").mockImplementation(
      () =>
        new Promise<Blob>((r) => {
          finish = r;
        }),
    );
    return response;
  };
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
  await waitFor(() => expect(finish).toBeTypeOf("function"));
  signal = fetchMock.mock.calls.find(([url]) => url.endsWith("/me/export"))![1].signal;
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await screen.findByRole("link", { name: "Connect Steam" });
  expect(signal.aborted).toBe(true);
  await act(async () => finish(new Blob([JSON.stringify(wire.privacy_export_header)])));
  expect(download).not.toHaveBeenCalled();
});
it.each(["export", "delete"])(
  "ignores late A%s completion after a same-ID new-incarnation switch",
  async (action) => {
    let finish!: (value: Response | Blob) => void;
    if (action === "export")
      exportResponse = async () => {
        const response = new Response("", { headers: { "Content-Type": "application/json" } });
        vi.spyOn(response, "blob").mockImplementation(
          () =>
            new Promise<Blob>((r) => {
              finish = r as typeof finish;
            }),
        );
        return response;
      };
    else
      deletion = async () =>
        new Promise<Response>((r) => {
          finish = r as typeof finish;
        });
    mount();
    if (action === "export")
      fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
    else await confirm();
    await waitFor(() => expect(finish).toBeTypeOf("function"));
    me = { ...me, account_incarnation: "00000000-0000-0000-0000-000000000002" };
    fireEvent.focus(window);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Download my data" })).toBeEnabled(),
    );
    await act(async () =>
      finish(
        action === "export"
          ? new Blob([JSON.stringify(wire.privacy_export_header)])
          : new Response(null, { status: 204 }),
      ),
    );
    expect(router.replace).not.toHaveBeenCalled();
    expect(download).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Delete my Hyperion data" })).toBeVisible();
    expect(screen.queryByRole("checkbox")).toBeNull();
  },
);
it.each([401, 403])(
  "does not announce deletion success or retry authorization%s",
  async (status) => {
    deletion = async () => reply({ detail: { code: "forbidden" } }, status);
    mount();
    await confirm();
    if (status === 401) await screen.findByRole("link", { name: "Connect Steam" });
    else expect(await screen.findByRole("alert")).toHaveTextContent(/could not be confirmed/);
    expect(router.replace).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.filter(([, init]) => init.method === "DELETE")).toHaveLength(1);
  },
);
it.each(["export", "delete"])(
  "reboots account context without replaying an old%s intent",
  async (action) => {
    const mismatch = async () => {
      me = { ...me, account_incarnation: "00000000-0000-0000-0000-000000000002" };
      return reply({ detail: { code: "account_context_changed" } }, 409);
    };
    if (action === "export") exportResponse = mismatch;
    else deletion = mismatch;
    mount();
    if (action === "export")
      fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
    else await confirm();
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.filter(
          ([url, init]) => url.endsWith("/me") && init.method !== "DELETE",
        ),
      ).toHaveLength(2),
    );
    expect(await screen.findByRole("button", { name: "Delete my Hyperion data" })).toBeVisible();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(download).not.toHaveBeenCalled();
    expect(router.replace).not.toHaveBeenCalled();
    expect(
      fetchMock.mock.calls.filter(([url, init]) =>
        action === "export" ? url.endsWith("/me/export") : init.method === "DELETE",
      ),
    ).toHaveLength(1);
  },
);
it("returns focus after keyboard cancellation and discards the acknowledgement", async () => {
  const user = userEvent.setup();
  mount();
  await user.click(await screen.findByRole("button", { name: "Delete my Hyperion data" }));
  expect(screen.getByRole("checkbox", { name: /I understand/ })).toHaveFocus();
  await user.tab();
  expect(screen.getByRole("button", { name: "Cancel deletion" })).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(screen.getByRole("button", { name: "Delete my Hyperion data" })).toHaveFocus();
  expect(screen.queryByRole("checkbox")).toBeNull();
  await user.keyboard("{Enter}");
  await user.keyboard(" ");
  expect(screen.getByRole("checkbox", { name: /I understand/ })).toBeChecked();
  await user.tab();
  expect(screen.getByRole("button", { name: "Permanently delete my Hyperion data" })).toHaveFocus();
  await user.tab();
  await user.keyboard("{Enter}");
  expect(screen.getByRole("button", { name: "Delete my Hyperion data" })).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(screen.getByRole("checkbox", { name: /I understand/ })).not.toBeChecked();
  expect(fetchMock.mock.calls.some(([, init]) => init.method === "DELETE")).toBe(false);
});
it("explains export admission busy without creating a public URL", async () => {
  exportResponse = async () => reply({ detail: { code: "export_busy" } }, 503);
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/Another private export.*wait.*try/i);
  expect(createUrl).not.toHaveBeenCalled();
  expect(download).not.toHaveBeenCalled();
});
it("disables deletion during checking and retains uncertainty if completion is fenced", async () => {
  let finishDelete!: (value: Response) => void;
  let finishCheck!: (value: Response) => void;
  deletion = async () =>
    new Promise<Response>((r) => {
      finishDelete = r;
    });
  mount();
  await confirm();
  await waitFor(() => expect(finishDelete).toBeTypeOf("function"));
  fetchMock.mockImplementationOnce(
    () =>
      new Promise<Response>((r) => {
        finishCheck = r;
      }),
  );
  fireEvent.focus(window);
  expect(
    screen.getByRole("button", { name: "Permanently delete my Hyperion data", hidden: true }),
  ).toBeDisabled();
  await act(async () => finishDelete(new Response(null, { status: 204 })));
  await act(async () => finishCheck(reply(me)));
  expect(await screen.findByRole("alert")).toHaveTextContent(/may already have revoked/);
  expect(router.replace).not.toHaveBeenCalled();
  expect(fetchMock.mock.calls.filter(([, init]) => init.method === "DELETE")).toHaveLength(1);
});
