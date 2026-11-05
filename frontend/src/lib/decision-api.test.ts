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
      context: { ...selection.context, platform: "all" },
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
    expect(validateRunEnvelope(runFixture())).toMatchObject(runFixture());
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

it("accepts an optional live quick check and rejects malformed or oversized lists", () => {
  const envelope = structuredClone(wire.run) as Record<string, unknown>;
  const game = { app_id: 30, name: "Doom", hours: 1.5 };
  expect(validateRunEnvelope({ ...envelope, quick_check: [game] }).quick_check).toEqual([game]);
  expect(validateRunEnvelope({ ...envelope, quick_check: [] }).quick_check).toEqual([]);
  expect(validateRunEnvelope(envelope).quick_check).toEqual([]);
  const { quick_check: _omitted, ...legacy } = envelope;
  expect(validateRunEnvelope(legacy).quick_check).toBeUndefined();
  const many = [1, 2, 3, 4].map((app_id) => ({ ...game, app_id }));
  for (const quick_check of [
    "none",
    many,
    [game, game],
    [{ ...game, hours: 0 }],
    [{ ...game, hours: "2" }],
    [{ ...game, name: 5 }],
    [{ ...game, app_id: 0 }],
  ])
    expect(() => validateRunEnvelope({ ...envelope, quick_check })).toThrow();
});

it("accepts optional live catalog identities and rejects malformed identity metadata", () => {
  const envelope = structuredClone(wire.run) as Record<string, unknown>;
  const identity = structuredClone(wire.catalog_identity);
  const accepted = validateRunEnvelope({ ...envelope, catalog_identities: { "10": identity } });
  expect(accepted.catalog_identities?.["10"].hyperion_game_id).toBe(identity.hyperion_game_id);
  const { catalog_identities: _omitted, ...legacy } = envelope;
  expect(validateRunEnvelope(legacy).catalog_identities).toBeUndefined();
  const release = identity.releases[0];
  const steam = release.provider_references[0];
  const uuid = identity.hyperion_game_id.slice("hyp_g_".length);
  const withRelease = (changes: Record<string, unknown>) => ({
    ...identity,
    releases: [{ ...release, ...changes }],
  });
  const withReference = (reference: Record<string, unknown>) =>
    withRelease({ provider_references: [reference] });
  for (const catalog_identities of [
    ["not-a-map"],
    { abc: identity },
    { "010": identity },
    { "10": { ...identity, hyperion_game_id: `hyp_r_${uuid}` } },
    { "10": { ...identity, hyperion_game_id: `hyp_s_${uuid}` } },
    { "10": { ...identity, hyperion_game_id: identity.hyperion_game_id.toUpperCase() } },
    { "10": { ...identity, hyperion_game_id: "hyp_g_123" } },
    { "10": { ...identity, legacy_app_ids: [0] } },
    { "10": { ...identity, legacy_app_ids: [11] } },
    { "10": { ...identity, releases: "none" } },
    { "10": withRelease({ hyperion_release_id: identity.hyperion_game_id }) },
    { "10": withRelease({ platforms: ["Xbox"] }) },
    { "10": withRelease({ platforms: [] }) },
    { "10": withRelease({ name: "" }) },
    { "10": withReference({ ...steam, namespace: "hyperion_catalog_alias" }) },
    { "10": withReference({ ...steam, external_id: "-10" }) },
    {
      "10": withReference({
        provider: "playstation",
        namespace: "product_id",
        external_id: "playstation:bloodborne",
      }),
    },
    {
      "10": withReference({
        provider: "playstation",
        namespace: "hyperion_catalog_alias",
        external_id: "PLAYSTATION:Bloodborne",
      }),
    },
  ])
    expect(() => validateRunEnvelope({ ...envelope, catalog_identities })).toThrow();
});

it("hydrates old contexts as all platforms and isolates platform-specific operation identity", () => {
  const legacy = runFixture();
  expect(validateRunEnvelope(legacy).run.context.platform).toBe("all");
  const old = runOperation(selection, scope, "platform");
  const all = runOperation(
    { ...selection, context: { ...selection.context, platform: "all" } },
    scope,
    "platform",
  );
  const ps = runOperation(
    { ...selection, context: { ...selection.context, platform: "playstation" } },
    scope,
    "platform",
  );
  expect(old).toBe(all);
  expect(old.request.context.platform).toBe("all");
  expect(ps.request.context.platform).toBe("playstation");
  expect(ps.request.request_id).not.toBe(old.request.request_id);
});
it("accepts signed native catalog items and signed title lookups in saved reports", () => {
  const value = runFixture();
  const native = {
    ...value.run.items[0],
    app_id: -101,
    catalog_id: "playstation:bloodborne",
    platforms: ["PS4"],
    store_links: [
      { provider: "playstation", url: "https://www.playstation.com/en-gb/games/bloodborne/" },
    ],
    steam_app_id: null,
    cover_url: null,
  };
  const run = {
    ...value.run,
    context: { ...value.run.context, platform: "playstation" },
    items: [native],
    lead: native,
    owned: [native],
    alternatives: [],
    discovery: [],
    unknown: [],
  };
  expect(
    validateRunEnvelope({ ...value, run, cited_titles: { "-101": "Bloodborne" } }).run.lead?.app_id,
  ).toBe(-101);
  expect(() =>
    validateRunEnvelope({
      ...value,
      run: { ...run, context: { ...run.context, platform: "xbox" } },
    }),
  ).toThrow();
  expect(() =>
    validateRunEnvelope({ ...value, run: { ...run, items: [{ ...native, catalog_id: null }] } }),
  ).toThrow();
});

it("accepts an explicit unlimited flag, keeps legacy quota support and rejects misleading flag values", () => {
  const sample = runFixture();
  expect(
    validateRunEnvelope({ ...sample, quota: { ...sample.quota, unlimited: true } }).quota,
  ).toMatchObject({ unlimited: true });
  expect(() =>
    validateRunEnvelope({ ...sample, quota: { ...sample.quota, unlimited: "false" } }),
  ).toThrow();
  const { unlimited: _omitted, ...legacy } = sample.quota as typeof sample.quota & {
    unlimited?: boolean;
  };
  expect(() => validateRunEnvelope({ ...sample, quota: legacy })).not.toThrow();
});
