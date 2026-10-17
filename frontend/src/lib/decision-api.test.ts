import { beforeEach, describe, expect, it, vi } from "vitest";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import { identityFixture, runFixture } from "@/test-fixtures/private-api";
import { ApiError, invalidateClientSession, setAccountSession } from "./api";
import {
  createRun,
  executeRunOperation,
  getCurrentRun,
  getRun,
  runOperation,
  validateRunEnvelope,
} from "./decision-api";
const identity = identityFixture();
const scope = { accountIncarnation: identity.account_incarnation, epoch: 51 };
const selection = {
  mode: "similar" as const,
  scope: "library" as const,
  context: {
    available_minutes: null,
    energy: "any" as const,
    social: "any" as const,
    discovery: "balanced" as const,
  },
};
const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
beforeEach(() => {
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  vi.restoreAllMocks();
});
describe("saved decision transport", () => {
  it("uses current GET and historical GET without a POST or body identity", async () => {
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => response(runFixture()));
    expect((await getCurrentRun(scope)).run.run_id).toBe(wire.run.run.run_id);
    await getRun(wire.run.run.run_id, scope);
    expect(fetcher.mock.calls.map((c) => String(c[0]))).toEqual([
      "http://localhost:8000/recommend/runs/current",
      `http://localhost:8000/recommend/runs/${wire.run.run.run_id}`,
    ]);
    expect(new Headers(fetcher.mock.calls[0][1]?.headers).get("X-Account-Incarnation")).toBe(
      scope.accountIncarnation,
    );
  });
  it("retries CSRF with the identical request ID, scope and payload", async () => {
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(response({ token: "first" }))
      .mockResolvedValueOnce(response(wire.errors.csrf_failed, 403))
      .mockResolvedValueOnce(response({ token: "second" }))
      .mockResolvedValueOnce(response(runFixture()));
    const op = runOperation(selection, scope, "initial");
    await executeRunOperation(op, scope);
    const posts = fetcher.mock.calls.filter((c) => c[1]?.method === "POST");
    expect(posts).toHaveLength(2);
    expect(posts[0][1]?.body).toBe(posts[1][1]?.body);
    expect(JSON.parse(String(posts[0][1]?.body))).toEqual({
      ...selection,
      request_id: op.request.request_id,
      force_refresh: false,
    });
  });
  it("deduplicates initial intent and preserves the exact body on uncertain network retry", async () => {
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(response({ token: "token" }))
      .mockRejectedValueOnce(new TypeError("offline"))
      .mockImplementation(async () => response(runFixture()));
    const op = runOperation(selection, scope, "initial");
    expect(runOperation(selection, scope, "initial")).toBe(op);
    const first = executeRunOperation(op, scope);
    const duplicate = executeRunOperation(op, scope);
    await expect(first).rejects.toThrow("offline");
    await expect(duplicate).rejects.toThrow("offline");
    await executeRunOperation(op, scope);
    const posts = fetcher.mock.calls.filter((c) => c[1]?.method === "POST");
    expect(posts).toHaveLength(2);
    expect(posts[0][1]?.body).toBe(posts[1][1]?.body);
    expect(
      runOperation({ ...selection, scope: "either" }, scope, "initial").request.request_id,
    ).not.toBe(op.request.request_id);
  });
  it("rejects an originating A callback after a same-Steam incarnation/epoch replacement", async () => {
    const fetcher = vi.spyOn(globalThis, "fetch");
    const op = runOperation(selection, scope, "initial");
    setAccountSession({
      accountIncarnation: "00000000-0000-0000-0000-000000000099",
      epoch: 52,
      checking: false,
    });
    await expect(executeRunOperation(op, scope)).rejects.toMatchObject({
      code: "account_context_changed",
    });
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("retains live quota and Retry-After from the actual producer 429", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(response({ token: "token" }))
      .mockResolvedValueOnce(response({ detail: wire.errors.quota }, 429));
    await expect(
      createRun({ ...selection, request_id: crypto.randomUUID(), force_refresh: true }, scope),
    ).rejects.toMatchObject({
      status: 429,
      code: "daily_refresh_quota_exceeded",
      quota: wire.errors.quota.quota,
      retryAfterSeconds: 43200,
    });
  });
  it("accepts the producer envelope and refuses broken references and malformed live metadata", () => {
    expect(validateRunEnvelope(runFixture())).toEqual(runFixture());
    const bad = runFixture();
    bad.run.lead!.app_id = 999;
    expect(() => validateRunEnvelope(bad)).toThrow();
    expect(() => validateRunEnvelope({ ...runFixture(), quota: { remaining: -1 } })).toThrow();
    expect(() =>
      validateRunEnvelope({
        ...runFixture(),
        freshness: { matches_current_inputs: false, stale_reasons: ["source_age"] },
      }),
    ).toThrow();
  });
  it("does not transform a conflict or unrelated 404 into a create", async () => {
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(response({ detail: { code: "run_not_found" } }, 404));
    await expect(getCurrentRun(scope)).rejects.toBeInstanceOf(ApiError);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});

it("accepts equivalent referenced item JSON with a different key order", () => {
  const value = runFixture();
  value.run.lead = Object.fromEntries(
    Object.entries(value.run.lead!).reverse(),
  ) as typeof value.run.lead;
  expect(() => validateRunEnvelope(value)).not.toThrow();
});
it("accepts optional live cited titles and rejects malformed maps", () => {
  const envelope = structuredClone(wire.run) as Record<string, unknown>;
  expect(
    validateRunEnvelope({ ...envelope, cited_titles: { "17460": "Mass Effect" } }),
  ).toBeTruthy();
  const { cited_titles: _omitted, ...legacy } = envelope;
  expect(validateRunEnvelope(legacy)).toBeTruthy();
  expect(() => validateRunEnvelope({ ...envelope, cited_titles: { abc: "x" } })).toThrow();
  expect(() => validateRunEnvelope({ ...envelope, cited_titles: { "1": 5 } })).toThrow();
  expect(() => validateRunEnvelope({ ...envelope, cited_titles: ["x"] })).toThrow();
});
