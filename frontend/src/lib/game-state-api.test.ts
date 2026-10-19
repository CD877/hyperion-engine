import { beforeEach, expect, it, vi } from "vitest";
import { invalidateClientSession, setAccountSession } from "./api";
import { getGameState, updateGameState, fetchExclusionEntries } from "./game-state-api";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 96 };
const response = (x: unknown, status = 200) => new Response(JSON.stringify(x), { status });
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
});
it("validates the actual D2 fixture and uses exact scoped replacement JSON on CSRF retry", async () => {
  const fetcher = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(response(wire.game_state))
    .mockResolvedValueOnce(response({ token: "a" }))
    .mockResolvedValueOnce(response(wire.errors.csrf_failed, 403))
    .mockResolvedValueOnce(response({ token: "b" }))
    .mockResolvedValueOnce(response({ ...wire.game_state, excluded: true, revision: 1 }));
  expect(await getGameState(10, scope)).toEqual(wire.game_state);
  const input = {
    expected_revision: 0,
    status: "played_elsewhere" as const,
    excluded: true,
    enjoyment: null,
    platform: "Other platform",
    note: null,
  };
  await updateGameState(10, input, scope);
  const patches = fetcher.mock.calls.filter((c) => c[1]?.method === "PATCH");
  expect(patches).toHaveLength(2);
  expect(patches[0][1]?.body).toBe(patches[1][1]?.body);
  expect(JSON.parse(String(patches[0][1]?.body))).toEqual(input);
  expect(new Headers(patches[0][1]?.headers).get("X-Account-Incarnation")).toBe(
    scope.accountIncarnation,
  );
});
it("refuses old account scope, forged source and invalid state fields before mutation", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  const input = {
    expected_revision: 0,
    status: "unknown" as const,
    excluded: false,
    enjoyment: null,
    platform: null,
    note: null,
  };
  await expect(
    updateGameState(10, { ...input, source: "steam_sync" } as typeof input, scope),
  ).rejects.toThrow();
  await expect(updateGameState(10, { ...input, note: "x".repeat(501) }, scope)).rejects.toThrow();
  setAccountSession({ ...scope, epoch: 97, checking: false });
  await expect(getGameState(10, scope)).rejects.toMatchObject({ code: "account_context_changed" });
  expect(fetcher).not.toHaveBeenCalled();
});

it("cannot consume a delayed A correction or clear the replacement B scope", async () => {
  let finish!: (r: Response) => void;
  vi.spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(response({ token: "a" }))
    .mockImplementationOnce(
      () =>
        new Promise((r) => {
          finish = r;
        }),
    );
  const input = {
    expected_revision: 0,
    status: "unknown" as const,
    excluded: true,
    enjoyment: null,
    platform: null,
    note: null,
  };
  const pending = updateGameState(10, input, scope);
  await vi.waitFor(() => expect(finish).toBeDefined());
  const replacement = { accountIncarnation: "00000000-0000-0000-0000-000000000099", epoch: 98 };
  setAccountSession({ ...replacement, checking: false });
  finish(response({ ...wire.game_state, excluded: true, revision: 1 }));
  await expect(pending).rejects.toMatchObject({ code: "account_context_changed" });
  vi.mocked(globalThis.fetch).mockResolvedValue(response(wire.game_state));
  expect(await getGameState(10, replacement)).toEqual(wire.game_state);
});

it("reads, completes and excludes native catalog keys without sending them to Steam", async () => {
  const state = { ...wire.game_state, app_id: -101 };
  const fetcher = vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    if (String(url).endsWith("/api/csrf")) return response({ token: "a" });
    if (String(url).endsWith("/exclusions"))
      return response({ exclusions: [{ app_id: -101, name: "Bloodborne", platform: "PS4" }] });
    return response({
      ...state,
      ...(init?.body ? JSON.parse(String(init.body)) : {}),
      revision: init?.method === "PATCH" ? 1 : 0,
    });
  });
  expect((await getGameState(-101, scope)).app_id).toBe(-101);
  const saved = await updateGameState(
    -101,
    {
      expected_revision: 0,
      status: "completed",
      excluded: true,
      enjoyment: "enjoyed",
      platform: "PS4",
      note: null,
    },
    scope,
  );
  expect(saved).toMatchObject({ app_id: -101, status: "completed", excluded: true });
  expect((await fetchExclusionEntries(scope))[0].app_id).toBe(-101);
  expect(fetcher.mock.calls.filter((c) => c[1]?.method === "PATCH")[0][0]).toBe(
    "http://localhost:8000/library/games/-101/state",
  );
});
