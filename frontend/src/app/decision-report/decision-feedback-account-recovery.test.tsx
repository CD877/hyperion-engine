import { beforeEach, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AccountShell } from "@/components/account-shell";
import { DecisionReportClient } from "./decision-report-client";
import { identityFixture, runFixture } from "@/test-fixtures/private-api";
import { invalidateClientSession } from "@/lib/api";
import type { RunEnvelope } from "@/lib/decision-api";
import type { EventPayload, RunEvent } from "@/lib/feedback-api";
import wire from "../../../../docs/contracts/fixtures/private-api-v1.json";
const response = (x: unknown, status = 200) => new Response(JSON.stringify(x), { status });
function deferred<T>() {
  let resolve!: (x: T) => void;
  let reject!: (e: Error) => void;
  const promise = new Promise<T>((y, n) => {
    resolve = y;
    reject = n;
  });
  return { promise, resolve, reject };
}
let me: () => Promise<Response>;
let event: (p: EventPayload) => Promise<Response>;
let current: () => Promise<Response>;
let persisted: RunEvent[];
let posts: { json: string; incarnation: string | null }[];
let generation: number;
function saved(): RunEnvelope {
  const s = runFixture() as RunEnvelope;
  const item = {
    ...s.run.items[0],
    app_id: 20,
    impression_id: "00000000-0000-0000-0000-000000000020",
    name: "Next saved game",
    rank: 2,
  };
  s.run.items.push(item);
  s.run.alternatives = [item];
  s.run.owned.push(item);
  return s;
}
function mount() {
  return render(
    <AccountShell>
      <DecisionReportClient />
    </AccountShell>,
  );
}
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  persisted = [];
  posts = [];
  generation = 0;
  me = async () => response(identityFixture());
  current = async () => response(saved());
  event = async (p) => {
    const receipt = {
      ...wire.event_receipt,
      event_id: p.event_id,
      expires_at: p.scope === "until_tomorrow" ? "2026-10-26T00:00:00Z" : null,
    };
    persisted.push({
      ...p,
      ...receipt,
      run_id: wire.run.run.run_id,
      app_id: 10,
      source: p.kind === "dismissed" ? "client_interaction" : "user_report",
      scope: p.scope ?? null,
      reason: p.reason ?? null,
      note: null,
    });
    return response(receipt);
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = new URL(String(input)).pathname;
    if (path === "/me") return me();
    if (path === "/api/csrf") return response({ token: "a" });
    if (path === "/recommend/runs/current") return current();
    if (path === "/recommend/runs") {
      generation++;
      return response(saved());
    }
    if (path.endsWith("/events")) {
      if (init?.method === "POST") {
        posts.push({
          json: String(init.body),
          incarnation: new Headers(init.headers).get("X-Account-Incarnation"),
        });
        return event(JSON.parse(String(init.body)));
      }
      return response({ ...wire.event_summary, events: persisted });
    }
    throw new Error(path);
  });
});
it("recovers interrupted feedback through actual checking with identical event ID/body, and later reports stay independent", async () => {
  const held = deferred<Response>();
  event = () => held.promise;
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByRole("button", { name: "Playing tonight" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  const original = posts[0];
  const bootstrap = deferred<Response>();
  me = () => bootstrap.promise;
  fireEvent.focus(window);
  await screen.findByText("Checking Steam connection…");
  await act(async () => held.reject(new TypeError("uncertain")));
  await act(async () => bootstrap.resolve(response(identityFixture())));
  const retry = await screen.findByRole("button", { name: "Retry feedback" });
  event = async (p) => response({ ...wire.event_receipt, event_id: p.event_id });
  await userEvent.click(retry);
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1]).toEqual(original);
  const again = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(again.getByText("More options"));
  await userEvent.click(again.getByRole("button", { name: "I started it" }));
  expect(JSON.parse(posts[2].json).kind).toBe("started_reported");
  expect(JSON.parse(posts[2].json).event_id).not.toBe(JSON.parse(original.json).event_id);
  expect(generation).toBe(0);
});
it("does not consume late A feedback or replay it under replacement account B", async () => {
  const held = deferred<Response>();
  event = () => held.promise;
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await userEvent.click(
    within(screen.getAllByTestId("decision-card")[0]).getByRole("button", {
      name: "Playing tonight",
    }),
  );
  await waitFor(() => expect(posts).toHaveLength(1));
  me = async () =>
    response(identityFixture({ account_incarnation: "00000000-0000-0000-0000-000000000099" }));
  fireEvent.focus(window);
  await screen.findAllByRole("button", { name: "Playing tonight" });
  const p = JSON.parse(posts[0].json);
  await act(async () => held.resolve(response({ ...wire.event_receipt, event_id: p.event_id })));
  expect(screen.queryByRole("button", { name: "Retry feedback" })).not.toBeInTheDocument();
  expect(screen.queryByText(/Plan saved/)).not.toBeInTheDocument();
  event = async (q) => response({ ...wire.event_receipt, event_id: q.event_id });
  await userEvent.click(
    within(screen.getAllByTestId("decision-card")[0]).getByRole("button", {
      name: "Playing tonight",
    }),
  );
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1].incarnation).toBe("00000000-0000-0000-0000-000000000099");
  expect(JSON.parse(posts[1].json).event_id).not.toBe(p.event_id);
});
it("promotes next saved eligible item after receipt without generation and restores dismissal on reload", async () => {
  const first = mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await waitFor(() =>
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/events"),
      expect.anything(),
    ),
  );
  const card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByText("More options"));
  await userEvent.click(card.getByRole("button", { name: "Skip this pick" }));
  await waitFor(() =>
    expect(screen.getAllByTestId("decision-card")[0]).toHaveAttribute(
      "data-impression-id",
      "00000000-0000-0000-0000-000000000020",
    ),
  );
  expect(generation).toBe(0);
  expect(persisted[0]).toMatchObject({ kind: "dismissed", scope: "this_run" });
  first.unmount();
  mount();
  await waitFor(() =>
    expect(screen.getAllByTestId("decision-card")[0]).toHaveAttribute(
      "data-impression-id",
      "00000000-0000-0000-0000-000000000020",
    ),
  );
  expect(screen.queryByRole("heading", { name: "Synthetic Example" })).not.toBeInTheDocument();
  expect(generation).toBe(0);
});
it("permanent not_for_me correction triggers only free invalidation while keeping explicit exclusion independent", async () => {
  const fetcher = vi.mocked(globalThis.fetch);
  const original = fetcher.getMockImplementation()!;
  let correction: Record<string, unknown> | undefined;
  fetcher.mockImplementation(async (input, init) => {
    if (new URL(String(input)).pathname === "/library/games/10/state") {
      if (init?.method === "PATCH") {
        correction = JSON.parse(String(init.body));
        current = async () =>
          response({
            ...saved(),
            freshness: { matches_current_inputs: false, stale_reasons: ["game_state_changed"] },
          });
        return response({ ...wire.game_state, ...correction, revision: 1 });
      }
      return response(wire.game_state);
    }
    return original(input, init);
  });
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByText("Correct this game or exclude it"));
  await card.findByLabelText("Enjoyment report");
  await userEvent.selectOptions(card.getByLabelText("Enjoyment report"), "not_for_me");
  await userEvent.click(card.getByRole("button", { name: "Save game correction" }));
  await waitFor(() => expect(generation).toBe(1));
  expect(correction).toMatchObject({ enjoyment: "not_for_me", excluded: false, status: "unknown" });
  const generated = fetcher.mock.calls.find(
    (c) => new URL(String(c[0])).pathname === "/recommend/runs",
  )!;
  expect(JSON.parse(String(generated[1]?.body)).force_refresh).toBe(false);
});

it("returns keyboard focus to the promoted saved card after dismissal", async () => {
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByText("More options"));
  await userEvent.click(card.getByRole("button", { name: "Skip this pick" }));
  await waitFor(() =>
    expect(screen.getByRole("heading", { name: "Next saved game" })).toHaveFocus(),
  );
  expect(generation).toBe(0);
});

it("keeps the item until dismissal receipt, uses server temporary expiry and free invalidation", async () => {
  // The receipt below carries a fixed expiry, so pin "now" to the day before it: the client
  // drops a dismissal whose expiry has already passed, and from 26 Oct 2026 the real clock
  // would have expired this one on arrival.
  vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-10-25T12:00:00Z"));
  const fetcher = vi.mocked(globalThis.fetch);
  const original = fetcher.getMockImplementation()!;
  fetcher.mockImplementation(async (input, init) =>
    new URL(String(input)).pathname === "/preferences"
      ? response({ ...wire.preferences, timezone: "Europe/London" })
      : original(input, init),
  );
  const held = deferred<Response>();
  event = () => held.promise;
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByText("More options"));
  await userEvent.selectOptions(card.getByLabelText("Hide for"), "until_tomorrow");
  await userEvent.selectOptions(card.getByLabelText("Reason (optional)"), "not_tonight");
  await userEvent.click(card.getByRole("button", { name: "Skip this pick" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(screen.getByRole("heading", { name: "Synthetic Example" })).toBeVisible();
  expect(generation).toBe(0);
  const p = JSON.parse(posts[0].json);
  current = async () =>
    response({
      ...saved(),
      freshness: { matches_current_inputs: false, stale_reasons: ["dismissal_changed"] },
    });
  await act(async () =>
    held.resolve(
      response({ ...wire.event_receipt, event_id: p.event_id, expires_at: "2026-10-26T00:00:00Z" }),
    ),
  );
  await waitFor(() => expect(generation).toBe(1));
  expect(p).toMatchObject({ kind: "dismissed", scope: "until_tomorrow", reason: "not_tonight" });
  expect(
    screen.getByText(/skipped until tomorrow; back after 26 Oct 2026, 00:00 \(Europe\/London\)/),
  ).toBeVisible();
  const post = vi
    .mocked(globalThis.fetch)
    .mock.calls.find((c) => new URL(String(c[0])).pathname === "/recommend/runs")!;
  expect(JSON.parse(String(post[1]?.body)).force_refresh).toBe(false);
});
it("retains state draft and revision when checking interrupts a correction, then exposes conflict/reapply", async () => {
  const fetcher = vi.mocked(globalThis.fetch);
  const original = fetcher.getMockImplementation()!;
  const patch = deferred<Response>();
  let patches: Record<string, unknown>[] = [];
  fetcher.mockImplementation(async (input, init) => {
    if (new URL(String(input)).pathname === "/library/games/10/state") {
      if (init?.method === "PATCH") {
        patches.push(JSON.parse(String(init.body)));
        return patches.length === 1
          ? patch.promise
          : response({ detail: wire.errors.revision_conflict }, 409);
      }
      return response(wire.game_state);
    }
    return original(input, init);
  });
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  let card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByText("Correct this game or exclude it"));
  await card.findByLabelText("Game status");
  await userEvent.selectOptions(card.getByLabelText("Game status"), "played_elsewhere");
  await userEvent.type(card.getByLabelText("Correction note"), "Retained draft");
  await userEvent.click(card.getByRole("button", { name: "Save game correction" }));
  await waitFor(() => expect(patches).toHaveLength(1));
  const check = deferred<Response>();
  me = () => check.promise;
  fireEvent.focus(window);
  await screen.findByText("Checking Steam connection…");
  await act(async () =>
    patch.resolve(
      response({
        ...wire.game_state,
        status: "played_elsewhere",
        note: "Retained draft",
        revision: 1,
      }),
    ),
  );
  await act(async () => check.resolve(response(identityFixture())));
  await screen.findByRole("heading", { name: "Synthetic Example" });
  card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByText("Correct this game or exclude it"));
  await card.findByLabelText("Game status");
  expect(card.getByLabelText("Game status")).toHaveValue("played_elsewhere");
  expect(card.getByLabelText("Correction note")).toHaveValue("Retained draft");
  expect(card.queryByText(/Game correction saved/)).not.toBeInTheDocument();
  await userEvent.click(card.getByRole("button", { name: "Save game correction" }));
  await card.findByRole("button", { name: "Reload revision, keep draft" });
  expect(patches[1]).toEqual(patches[0]);
  expect(generation).toBe(0);
});

it("retains the server expiry notice and deadline when free invalidation replaces the dismissed run", async () => {
  const expiry = Date.now() + 3600000;
  const originalTimeout = globalThis.setTimeout;
  let expire: (() => void) | undefined;
  vi.spyOn(globalThis, "setTimeout").mockImplementation(((
    callback: () => void,
    delay?: number,
    ...args: unknown[]
  ) => {
    // Match the timer's absolute due time (the expiry plus the client's 25ms
    // margin), not its relative delay, so elapsed test time under load is irrelevant.
    if (delay && Math.abs(Date.now() + delay - (expiry + 25)) < 50) {
      expire = callback;
      return 1234567 as unknown as ReturnType<typeof setTimeout>;
    }
    return originalTimeout(callback, delay, ...args);
  }) as typeof setTimeout);
  event = async (p) =>
    response({
      ...wire.event_receipt,
      event_id: p.event_id,
      expires_at: new Date(expiry).toISOString(),
    });
  const fetcher = vi.mocked(globalThis.fetch);
  const original = fetcher.getMockImplementation()!;
  const nextId = "00000000-0000-0000-0000-000000000088";
  fetcher.mockImplementation(async (input, init) => {
    if (new URL(String(input)).pathname === "/recommend/runs" && init?.method === "POST") {
      generation++;
      const fresh = saved();
      fresh.run.run_id = nextId;
      fresh.run.items = [fresh.run.items[1]];
      fresh.run.lead = fresh.run.items[0];
      fresh.run.alternatives = [];
      fresh.run.owned = fresh.run.items;
      return response(fresh);
    }
    if (new URL(String(input)).pathname === `/recommend/runs/${nextId}/events`)
      return response({ ...wire.event_summary, run_id: nextId });
    return original(input, init);
  });
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const card = within(screen.getAllByTestId("decision-card")[0]);
  await userEvent.click(card.getByText("More options"));
  await userEvent.selectOptions(card.getByLabelText("Hide for"), "until_tomorrow");
  current = async () =>
    response({
      ...saved(),
      freshness: { matches_current_inputs: false, stale_reasons: ["dismissal_changed"] },
    });
  await userEvent.click(card.getByRole("button", { name: "Skip this pick" }));
  await waitFor(() =>
    expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId),
  );
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(
        (c) => new URL(String(c[0])).pathname === `/recommend/runs/${nextId}/events`,
      ),
    ).toBe(true),
  );
  expect(screen.getByText(/skipped until tomorrow/)).toBeVisible();
  expect(generation).toBe(1);
  expect(expire).toBeDefined();
  current = async () => {
    const expired = saved();
    expired.run.run_id = nextId;
    expired.run.versions.state_revision = 1;
    expired.freshness = { matches_current_inputs: false, stale_reasons: ["dismissal_changed"] };
    return response(expired);
  };
  vi.spyOn(Date, "now").mockReturnValue(expiry + 30);
  await act(async () => expire!());
  await waitFor(() => expect(generation).toBe(2));
  expect(screen.queryByText(/skipped until tomorrow/)).not.toBeInTheDocument();
  const requests = fetcher.mock.calls.filter(
    (c) => new URL(String(c[0])).pathname === "/recommend/runs",
  );
  expect(requests.every((c) => JSON.parse(String(c[1]?.body)).force_refresh === false)).toBe(true);
});

it.each([
  "surviving report",
  "report navigation",
  "replacement account",
  "unresolved paid operation",
] as const)(
  "propagates a late correction after its card was dismissed only to the valid %s owner",
  async (scenario) => {
    const fetcher = vi.mocked(globalThis.fetch);
    const original = fetcher.getMockImplementation()!;
    const patch = deferred<Response>();
    const paid = deferred<Response>();
    let patchBody: Record<string, unknown> | undefined;
    const generated: { json: string; body: Record<string, unknown> }[] = [];
    fetcher.mockImplementation(async (input, init) => {
      const path = new URL(String(input)).pathname;
      if (path === "/library/games/10/state") {
        if (init?.method !== "PATCH") return response(wire.game_state);
        patchBody = JSON.parse(String(init.body));
        return patch.promise;
      }
      if (path === "/recommend/runs" && init?.method === "POST") {
        generated.push({ json: String(init.body), body: JSON.parse(String(init.body)) });
        if (scenario === "unresolved paid operation" && generated.length === 1) return paid.promise;
        return response(saved());
      }
      return original(input, init);
    });
    const mounted = mount();
    await screen.findByRole("heading", { name: "Synthetic Example" });
    const card = within(screen.getAllByTestId("decision-card")[0]);
    await userEvent.click(card.getByText("Correct this game or exclude it"));
    await card.findByLabelText("Enjoyment report");
    await userEvent.selectOptions(card.getByLabelText("Enjoyment report"), "not_for_me");
    await userEvent.click(card.getByRole("button", { name: "Save game correction" }));
    await waitFor(() => expect(patchBody).toMatchObject({ enjoyment: "not_for_me" }));
    await userEvent.click(card.getByText("More options"));
    await userEvent.click(card.getByRole("button", { name: "Skip this pick" }));
    await waitFor(() =>
      expect(screen.queryByRole("heading", { name: "Synthetic Example" })).not.toBeInTheDocument(),
    );
    expect(screen.getByRole("heading", { name: "Next saved game" })).toBeVisible();
    expect(generated).toHaveLength(0);
    if (scenario === "report navigation") mounted.unmount();
    if (scenario === "replacement account") {
      me = async () =>
        response(identityFixture({ account_incarnation: "00000000-0000-0000-0000-000000000099" }));
      fireEvent.focus(window);
      await screen.findByRole("heading", { name: "Synthetic Example" });
    }
    if (scenario === "unresolved paid operation") {
      await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
      await waitFor(() => expect(generated).toHaveLength(1));
      await act(async () => paid.reject(new TypeError("uncertain paid result")));
      await screen.findByRole("button", { name: "Retry" });
    }
    const reads = () =>
      fetcher.mock.calls.filter((c) => new URL(String(c[0])).pathname === "/recommend/runs/current")
        .length;
    const before = reads();
    current = async () =>
      response({
        ...saved(),
        freshness: { matches_current_inputs: false, stale_reasons: ["game_state_changed"] },
      });
    await act(async () =>
      patch.resolve(response({ ...wire.game_state, ...patchBody, revision: 1 })),
    );
    if (scenario === "surviving report") {
      await waitFor(() => expect(generated).toHaveLength(1));
      expect(reads()).toBe(before + 1);
      expect(generated[0].body.force_refresh).toBe(false);
    } else if (scenario === "unresolved paid operation") {
      await waitFor(() => expect(reads()).toBe(before + 1));
      expect(generated).toHaveLength(1);
      expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeDisabled();
      await userEvent.click(screen.getByRole("button", { name: "Retry" }));
      await waitFor(() => expect(generated).toHaveLength(2));
      expect(generated[1].json).toBe(generated[0].json);
    } else {
      expect(reads()).toBe(before);
      expect(generated).toHaveLength(0);
    }
  },
);
