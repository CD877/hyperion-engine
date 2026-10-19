import { beforeEach, expect, it, vi } from "vitest";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import { invalidateClientSession, setAccountSession } from "./api";
import {
  submitRunEvent,
  fetchRunEvents,
  feedbackOperation,
  executeFeedbackOperation,
  expiryLabel,
  projectRun,
} from "./feedback-api";
import { runFixture } from "@/test-fixtures/private-api";
const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 71 };
const run = wire.run.run.run_id;
const response = (x: unknown, status = 200) => new Response(JSON.stringify(x), { status });
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
});
it("matches every producer event example and sends only declared user fields with exact CSRF replay", async () => {
  for (const example of wire.event_examples) {
    invalidateClientSession("logout");
    setAccountSession({ ...scope, checking: false });
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(response({ token: "a" }))
      .mockResolvedValueOnce(response(wire.errors.csrf_failed, 403))
      .mockResolvedValueOnce(response({ token: "b" }))
      .mockResolvedValueOnce(response(example.receipt));
    await submitRunEvent(run, example.request as Parameters<typeof submitRunEvent>[1], scope);
    const posts = fetcher.mock.calls.filter((c) => c[1]?.method === "POST");
    expect(posts).toHaveLength(2);
    expect(posts[0][1]?.body).toBe(posts[1][1]?.body);
    expect(JSON.parse(String(posts[0][1]?.body))).toEqual(example.request);
    expect(new Headers(posts[1][1]?.headers).get("X-Account-Incarnation")).toBe(
      scope.accountIncarnation,
    );
    fetcher.mockRestore();
  }
});
it("retains the event ID across duplicate calls and uncertain retry, with independent later outcomes", async () => {
  const fetcher = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(response({ token: "a" }))
    .mockRejectedValueOnce(new TypeError("offline"))
    .mockImplementation(async (_url, init) =>
      response({ ...wire.event_receipt, event_id: JSON.parse(String(init?.body)).event_id }),
    );
  const op = feedbackOperation(run, wire.run.run.lead.impression_id, "intended_play", scope);
  expect(feedbackOperation(run, wire.run.run.lead.impression_id, "intended_play", scope)).toBe(op);
  await expect(
    Promise.all([executeFeedbackOperation(op, scope), executeFeedbackOperation(op, scope)]),
  ).rejects.toThrow();
  await executeFeedbackOperation(op, scope);
  const posts = fetcher.mock.calls.filter((c) => c[1]?.method === "POST");
  expect(posts).toHaveLength(2);
  expect(posts[0][1]?.body).toBe(posts[1][1]?.body);
  const later = feedbackOperation(run, wire.run.run.lead.impression_id, "started_reported", scope);
  expect(later.payload.event_id).not.toBe(op.payload.event_id);
  await executeFeedbackOperation(later, scope);
});
it("rejects client ranking fields and reason or scope on any non-dismissal before transport", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  for (const extra of [
    { score: 1 },
    { rank: 1 },
    { shown_reason: "forged" },
    { reason: null },
    { scope: null },
  ])
    await expect(
      submitRunEvent(
        run,
        { ...wire.event_examples[0].request, ...extra } as Parameters<typeof submitRunEvent>[1],
        scope,
      ),
    ).rejects.toThrow();
  expect(fetcher).not.toHaveBeenCalled();
});
it("reads caller event history and projects dismissals without changing the saved report, using server expiry across DST", async () => {
  const saved = runFixture().run;
  const event = {
    ...wire.event_examples[3].request,
    run_id: run,
    app_id: 10,
    source: "client_interaction",
    note: null,
    reason: null,
    scope: "until_tomorrow",
    recorded_at: "2026-10-25T00:30:00Z",
    expires_at: "2026-10-26T00:00:00Z",
  };
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    response({ ...wire.event_summary, events: [event] }),
  );
  const events = await fetchRunEvents(run, scope);
  const original = JSON.stringify(saved);
  expect(
    projectRun(
      saved as Parameters<typeof projectRun>[0],
      events,
      Date.parse("2026-10-25T23:59:59Z"),
    ).lead,
  ).toBeNull();
  expect(
    projectRun(
      saved as Parameters<typeof projectRun>[0],
      events,
      Date.parse("2026-10-26T00:00:00Z"),
    ).lead?.app_id,
  ).toBe(10);
  expect(JSON.stringify(saved)).toBe(original);
});
it("fences an old action and late success after account replacement", async () => {
  let finish!: (r: Response) => void;
  const fetcher = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(response({ token: "a" }))
    .mockImplementationOnce(
      () =>
        new Promise((r) => {
          finish = r;
        }),
    );
  const op = feedbackOperation(run, wire.run.run.lead.impression_id, "enjoyed_reported", scope);
  const pending = executeFeedbackOperation(op, scope);
  await vi.waitFor(() => expect(finish).toBeDefined());
  setAccountSession({
    accountIncarnation: "00000000-0000-0000-0000-000000000099",
    epoch: 72,
    checking: false,
  });
  finish(response({ ...wire.event_receipt, event_id: op.payload.event_id }));
  await expect(pending).rejects.toMatchObject({ code: "account_context_changed" });
  await expect(executeFeedbackOperation(op, scope)).rejects.toMatchObject({
    code: "account_context_changed",
  });
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it("formats exact server expiry in a confirmed timezone and defaults unknown/invalid timezone to UTC", () => {
  expect(expiryLabel("2026-10-25T23:00:00Z", "Europe/London")).toBe(
    "25 Oct 2026, 23:00 (Europe/London)",
  );
  expect(expiryLabel("2026-03-29T23:00:00Z", "Europe/London")).toBe(
    "30 Mar 2026, 00:00 (Europe/London)",
  );
  expect(expiryLabel("2026-03-29T23:00:00Z", null)).toBe("29 Mar 2026, 23:00 (UTC)");
  expect(expiryLabel("2026-03-29T23:00:00Z", "invalid/zone")).toBe("29 Mar 2026, 23:00 (UTC)");
});

it("temporary expiry replay retains its server timestamp and creates a new ID only for a later genuine dismissal", async () => {
  const fetcher = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(response({ token: "a" }))
    .mockImplementation(async (_url, init) =>
      response({
        ...wire.event_receipt,
        event_id: JSON.parse(String(init?.body)).event_id,
        expires_at: "2099-01-01T00:00:00Z",
      }),
    );
  const op = feedbackOperation(run, wire.run.run.lead.impression_id, "dismissed", scope, {
    scope: "until_tomorrow",
  });
  const receipt = await executeFeedbackOperation(op, scope);
  expect(await executeFeedbackOperation(op, scope)).toEqual(receipt);
  expect(fetcher.mock.calls.filter((c) => c[1]?.method === "POST")).toHaveLength(1);
  op.receipt = { ...receipt, expires_at: "2000-01-01T00:00:00Z" };
  const later = feedbackOperation(run, wire.run.run.lead.impression_id, "dismissed", scope, {
    scope: "until_tomorrow",
  });
  expect(later.payload.event_id).not.toBe(op.payload.event_id);
});

it("replays native catalog event history against the saved native impression", async () => {
  const event = {
    ...wire.event_examples[3].request,
    ...wire.event_examples[3].receipt,
    run_id: run,
    app_id: -101,
    source: "client_interaction",
    note: null,
    reason: null,
    scope: "this_run",
    expires_at: null,
  };
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    response({ ...wire.event_summary, events: [event] }),
  );
  expect((await fetchRunEvents(run, scope))[0].app_id).toBe(-101);
});
