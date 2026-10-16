import { afterEach, beforeEach, expect, it, vi } from "vitest";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import {
  assertAccountScope,
  invalidateClientSession,
  setAccountSession,
  subscribeClientSession,
} from "./api";
import { runOperation, type RunSelection } from "./decision-api";
import { deleteMyData, exportMyData } from "./privacy-api";
const a = { accountIncarnation: wire.identity.account_incarnation, epoch: 1 };
const b = { accountIncarnation: "00000000-0000-0000-0000-000000000002", epoch: 2 };
const fetchMock = vi.fn();
const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
beforeEach(() => {
  invalidateClientSession("logout");
  setAccountSession({ ...a, checking: false });
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockReset();
});
afterEach(() => vi.unstubAllGlobals());
it("exports a complete private Blob over 25MiB without a client size refusal", async () => {
  const json = JSON.stringify({
    ...wire.privacy_export_header,
    synthetic_payload: "x".repeat(26 * 1024 * 1024),
  });
  fetchMock.mockResolvedValueOnce(
    new Response(json, {
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    }),
  );
  const blob = await exportMyData(a);
  expect(blob.size).toBe(new TextEncoder().encode(json).length);
  const [url, init] = fetchMock.mock.calls[0];
  expect(url.endsWith("/me/export")).toBe(true);
  expect(init.cache).toBe("no-store");
  expect(init.credentials).toBe("include");
  expect(new Headers(init.headers).get("X-Account-Incarnation")).toBe(a.accountIncarnation);
  expect(fetchMock).toHaveBeenCalledTimes(1);
});
it("rejects an obsolete export only after its delayed body finishes without clearing B", async () => {
  let finish!: (body: Blob) => void;
  const response = new Response("", { headers: { "Content-Type": "application/json" } });
  vi.spyOn(response, "blob").mockImplementation(
    () =>
      new Promise<Blob>((r) => {
        finish = r;
      }),
  );
  fetchMock.mockResolvedValueOnce(response);
  const exporting = exportMyData(a);
  const rejected = expect(exporting).rejects.toMatchObject({ code: "account_context_changed" });
  await vi.waitFor(() => expect(finish).toBeTypeOf("function"));
  setAccountSession({ ...b, checking: false });
  finish(new Blob([JSON.stringify(wire.privacy_export_header)]));
  await rejected;
  expect(() => assertAccountScope(b)).not.toThrow();
});
it("clears run-operation state and scope only after confirmed DELETE204, then completes synchronously", async () => {
  const selection = {
    scope: wire.run.run.scope,
    mode: wire.run.run.mode,
    context: wire.run.run.context,
  } as RunSelection;
  const oldOperation = runOperation(selection, a, "privacy-test");
  const events: string[] = [];
  const unsubscribe = subscribeClientSession(() => events.push("cleared"));
  fetchMock
    .mockResolvedValueOnce(reply({ token: "test-token" }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  await deleteMyData(a, undefined, () => events.push("home"));
  unsubscribe();
  expect(events).toEqual(["cleared", "home"]);
  expect(() => assertAccountScope(a)).toThrow();
  setAccountSession({ ...a, checking: false });
  expect(runOperation(selection, a, "privacy-test").request.request_id).not.toBe(
    oldOperation.request.request_id,
  );
  expect(fetchMock.mock.calls[1][1].method).toBe("DELETE");
});
it("never clears or navigates B after a delayed A DELETE204", async () => {
  let finish!: (response: Response) => void;
  fetchMock.mockResolvedValueOnce(reply({ token: "test-token" })).mockImplementationOnce(
    () =>
      new Promise<Response>((r) => {
        finish = r;
      }),
  );
  const navigate = vi.fn();
  const deleting = deleteMyData(a, undefined, navigate);
  const rejected = expect(deleting).rejects.toMatchObject({ code: "account_context_changed" });
  await vi.waitFor(() => expect(finish).toBeTypeOf("function"));
  setAccountSession({ ...b, checking: false });
  finish(new Response(null, { status: 204 }));
  await rejected;
  expect(navigate).not.toHaveBeenCalled();
  expect(() => assertAccountScope(b)).not.toThrow();
});
it("does not treat a successful non204 response as confirmed erasure", async () => {
  fetchMock.mockResolvedValueOnce(reply({ token: "test-token" })).mockResolvedValueOnce(reply({}));
  const navigate = vi.fn();
  await expect(deleteMyData(a, undefined, navigate)).rejects.toThrow(/not confirmed/i);
  expect(navigate).not.toHaveBeenCalled();
  expect(() => assertAccountScope(a)).not.toThrow();
});
it("preserves the exact DELETE intent through the central typed CSRF retry only", async () => {
  fetchMock
    .mockResolvedValueOnce(reply({ token: "old" }))
    .mockResolvedValueOnce(reply({ detail: { code: "csrf_failed" } }, 403))
    .mockResolvedValueOnce(reply({ token: "new" }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  await deleteMyData(a);
  const deletes = fetchMock.mock.calls.filter(([, init]) => init.method === "DELETE");
  expect(deletes).toHaveLength(2);
  expect(deletes[0][0]).toBe(deletes[1][0]);
  expect(deletes[0][1].body).toBe(deletes[1][1].body);
  for (const [, init] of deletes)
    expect(new Headers(init.headers).get("X-Account-Incarnation")).toBe(a.accountIncarnation);
});
it("retains local scope and run operations on an unconfirmed503 without claiming server activity", async () => {
  const selection = {
    scope: wire.run.run.scope,
    mode: wire.run.run.mode,
    context: wire.run.run.context,
  } as RunSelection;
  const operation = runOperation(selection, a, "uncertain-delete");
  fetchMock
    .mockResolvedValueOnce(reply({ token: "test-token" }))
    .mockResolvedValueOnce(reply({ detail: { code: "privacy_unavailable" } }, 503));
  const navigate = vi.fn();
  await expect(deleteMyData(a, undefined, navigate)).rejects.toMatchObject({ status: 503 });
  expect(navigate).not.toHaveBeenCalled();
  expect(runOperation(selection, a, "uncertain-delete")).toBe(operation);
});
it("refuses an already-aborted originating intent without a network request", async () => {
  const controller = new AbortController();
  controller.abort();
  await expect(exportMyData(a, controller.signal)).rejects.toMatchObject({ name: "AbortError" });
  await expect(deleteMyData(a, controller.signal)).rejects.toMatchObject({ name: "AbortError" });
  expect(fetchMock).not.toHaveBeenCalled();
});
