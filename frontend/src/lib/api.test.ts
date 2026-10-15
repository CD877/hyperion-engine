import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, jsonRequest, setAccountSession, invalidateClientSession } from "./api";
import {
  identityFixture,
  syncFixture,
  validateIdentity,
  validateSyncStatus,
  preferencesFixture,
  gameStateFixture,
  runFixture,
} from "@/test-fixtures/private-api";
const a = { accountIncarnation: "00000000-0000-0000-0000-000000000001", epoch: 1 };
const b = { accountIncarnation: "00000000-0000-0000-0000-000000000002", epoch: 2 };
const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}
let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  invalidateClientSession();
  setAccountSession({ ...a, checking: false });
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());
describe("captured account transport", () => {
  it("retries only structured CSRF once with identical intent and transport-owned headers", async () => {
    fetchMock
      .mockResolvedValueOnce(reply({ token: "old" }))
      .mockResolvedValueOnce(reply({ detail: { code: "csrf_failed" } }, 403))
      .mockResolvedValueOnce(reply({ token: "new" }))
      .mockResolvedValueOnce(reply({ ok: true }));
    const body = JSON.stringify({ request_id: "operation-1" });
    await expect(
      jsonRequest(
        "/sync",
        {
          method: "POST",
          headers: new Headers({
            "X-Account-Incarnation": b.accountIncarnation,
            "Content-Type": "application/json",
          }),
          body,
        },
        a,
      ),
    ).resolves.toEqual({ ok: true });
    const calls = fetchMock.mock.calls;
    expect(calls).toHaveLength(4);
    for (const [, init] of calls) {
      expect(init.credentials).toBe("include");
      expect(new Headers(init.headers).get("X-Account-Incarnation")).toBe(a.accountIncarnation);
    }
    expect(calls[1][1].body).toBe(body);
    expect(calls[3][1].body).toBe(body);
    expect(calls[3][1].method).toBe(calls[1][1].method);
    expect(calls[3][0]).toBe(calls[1][0]);
  });
  it.each([401, 403, 409])("never replays a %s action", async (status) => {
    fetchMock
      .mockResolvedValueOnce(reply({ token: "t" }))
      .mockResolvedValueOnce(
        reply(
          { detail: { code: status === 409 ? "account_context_changed" : "forbidden" } },
          status,
        ),
      );
    await expect(jsonRequest("/sync", { method: "POST", body: "{}" }, a)).rejects.toBeInstanceOf(
      ApiError,
    );
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
  it("refuses an old draft handler invoked after switching account", async () => {
    const handler = () => jsonRequest("/sync", { method: "POST", body: "{}" }, a);
    setAccountSession({ ...b, checking: false });
    await expect(handler()).rejects.toMatchObject({ code: "account_context_changed" });
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("does not send after a delayed A token or corrupt B's token cache", async () => {
    const token = deferred<Response>();
    fetchMock.mockReturnValueOnce(token.promise);
    const old = jsonRequest("/sync", { method: "POST", body: "{}" }, a);
    const rejected = expect(old).rejects.toMatchObject({ code: "account_context_changed" });
    setAccountSession({ ...b, checking: false });
    fetchMock
      .mockResolvedValueOnce(reply({ token: "B" }))
      .mockResolvedValueOnce(reply({ ok: true }));
    await jsonRequest("/sync", { method: "POST", body: "{}" }, b);
    token.resolve(reply({ token: "A" }));
    await rejected;
    fetchMock.mockResolvedValueOnce(reply({ ok: true }));
    await jsonRequest("/sync", { method: "POST", body: "{}" }, b);
    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(new Headers(fetchMock.mock.calls[3][1].headers).get("X-CSRF-Token")).toBe("B");
  });
  it("a delayed A 401 cannot clear B or render A data", async () => {
    const response = deferred<Response>();
    fetchMock.mockReturnValueOnce(response.promise);
    const old = jsonRequest("/sync/status", {}, a);
    const rejected = expect(old).rejects.toMatchObject({ code: "account_context_changed" });
    setAccountSession({ ...b, checking: false });
    response.resolve(reply({}, 401));
    await rejected;
    fetchMock.mockResolvedValueOnce(reply({ ok: "B" }));
    await expect(jsonRequest("/sync/status", {}, b)).resolves.toEqual({ ok: "B" });
  });
  it("checks again after asynchronous response JSON consumption", async () => {
    const body = deferred<unknown>();
    fetchMock.mockResolvedValue({ ok: true, status: 200, json: () => body.promise });
    const old = jsonRequest("/sync/status", {}, a);
    const rejected = expect(old).rejects.toMatchObject({ code: "account_context_changed" });
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    setAccountSession({ ...b, checking: false });
    body.resolve({ old: true });
    await rejected;
  });
  it("blocks mutations during revalidation and rejects old logout epochs", async () => {
    setAccountSession({ ...a, checking: true });
    await expect(jsonRequest("/sync", { method: "POST" }, a)).rejects.toMatchObject({
      code: "account_context_changed",
    });
    setAccountSession({ ...a, epoch: 2, checking: false });
    await expect(jsonRequest("/sync", { method: "POST" }, a)).rejects.toMatchObject({
      code: "account_context_changed",
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("does not replay a stream body", async () => {
    fetchMock
      .mockResolvedValueOnce(reply({ token: "old" }))
      .mockResolvedValueOnce(reply({ detail: { code: "csrf_failed" } }, 403));
    await expect(
      jsonRequest("/sync", { method: "POST", body: new ReadableStream() }, a),
    ).rejects.toMatchObject({ code: "csrf_failed" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
describe("producer adapter", () => {
  it("keeps synthetic decimal identity and expanded versions/counts", () => {
    expect(identityFixture().steam_id).toBe("76561198000000001");
    expect(syncFixture().stages.library.completed_count).toBe(0);
    expect(syncFixture().versions).toHaveProperty("feedback_revision", 0);
  });
  it.each([76561198000000001, Number("76561198000001002")])(
    "rejects numeric identities rather than coercing %s",
    (steam_id) => expect(() => validateIdentity({ ...identityFixture(), steam_id })).toThrow(),
  );
  it("rejects incompatible producer stage counts and enums", () => {
    const fixture = syncFixture();
    expect(() => validateSyncStatus({ ...fixture, status: "invented" })).toThrow();
    expect(() =>
      validateSyncStatus({
        ...fixture,
        stages: { ...fixture.stages, library: { ...fixture.stages.library, total_count: null } },
      }),
    ).toThrow();
  });
});

it("adapter rejects incompatible preference/state/run overrides and preserves envelope", () => {
  expect(() => preferencesFixture({ timezone: 42 as never })).toThrow();
  expect(() => gameStateFixture({ status: "invented" as never })).toThrow();
  expect(() => runFixture({ run: { ...runFixture().run, scope: "invented" } })).toThrow();
  expect(runFixture()).toHaveProperty("run.run_id");
  expect(runFixture()).toHaveProperty("quota.remaining");
  expect(runFixture()).toHaveProperty("freshness.matches_current_inputs");
});
it("limits repeated structured CSRF failures to one exact retry", async () => {
  fetchMock
    .mockResolvedValueOnce(reply({ token: "old" }))
    .mockResolvedValueOnce(reply({ code: "csrf_failed" }, 403))
    .mockResolvedValueOnce(reply({ token: "new" }))
    .mockResolvedValueOnce(reply({ code: "csrf_failed" }, 403));
  await expect(jsonRequest("/sync", { method: "POST", body: "{}" }, a)).rejects.toMatchObject({
    status: 403,
    code: "csrf_failed",
  });
  expect(fetchMock).toHaveBeenCalledTimes(4);
});
it("a CSRF refresh mismatch cancels the action without a second mutation", async () => {
  fetchMock
    .mockResolvedValueOnce(reply({ token: "old" }))
    .mockResolvedValueOnce(reply({ code: "csrf_failed" }, 403))
    .mockResolvedValueOnce(reply({ code: "account_context_changed" }, 409));
  await expect(jsonRequest("/sync", { method: "POST", body: "{}" }, a)).rejects.toMatchObject({
    status: 409,
    code: "account_context_changed",
  });
  expect(fetchMock).toHaveBeenCalledTimes(3);
  expect(new Headers(fetchMock.mock.calls[2][1].headers).get("X-Account-Incarnation")).toBe(
    a.accountIncarnation,
  );
});
it("shares only same-scope in-flight token acquisition", async () => {
  const token = deferred<Response>();
  fetchMock
    .mockReturnValueOnce(token.promise)
    .mockImplementation(() => Promise.resolve(reply({ ok: true })));
  const first = jsonRequest("/one", { method: "POST", body: "{}" }, a);
  const second = jsonRequest("/two", { method: "POST", body: "{}" }, a);
  expect(fetchMock).toHaveBeenCalledTimes(1);
  token.resolve(reply({ token: "one" }));
  await Promise.all([first, second]);
  expect(fetchMock).toHaveBeenCalledTimes(3);
});
