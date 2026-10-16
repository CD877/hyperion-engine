import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { DecisionCard } from "./decision-card";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import { runFixture } from "@/test-fixtures/private-api";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import type { RunItem } from "@/lib/decision-api";
const scope = { accountIncarnation: wire.identity.account_incarnation, epoch: 91 };
let notify: IntersectionObserverCallback;
let sent: Record<string, unknown>[];
let target: Element;
let disconnected: boolean;
const visible = (ratio: number) =>
  act(() => {
    notify(
      [
        {
          target,
          isIntersecting: ratio > 0,
          intersectionRatio: ratio,
        } as IntersectionObserverEntry,
      ],
      {} as IntersectionObserver,
    );
  });
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  setAccountSession({ ...scope, checking: false });
  sent = [];
  disconnected = false;
  vi.useFakeTimers();
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(cb: IntersectionObserverCallback) {
        notify = cb;
      }
      observe(e: Element) {
        target = e;
      }
      disconnect() {
        disconnected = true;
      }
    },
  );
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    if (String(url).endsWith("/api/csrf")) return new Response(JSON.stringify({ token: "a" }));
    const p = JSON.parse(String(init?.body));
    sent.push(p);
    return new Response(JSON.stringify({ ...wire.event_receipt, event_id: p.event_id }));
  });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
function mount() {
  return render(
    <DecisionCard
      runId={wire.run.run.run_id}
      item={runFixture().run.items[0] as RunItem}
      scope={scope}
    />,
  );
}
it("records visibility only after a continuous half-visible second, cancels hidden/unmounted timers and sends once", async () => {
  const mounted = mount();
  visible(0.49);
  await act(async () => vi.advanceTimersByTimeAsync(1100));
  expect(sent).toHaveLength(0);
  visible(0.5);
  await act(async () => vi.advanceTimersByTimeAsync(600));
  visible(0.2);
  await act(async () => vi.advanceTimersByTimeAsync(600));
  expect(sent).toHaveLength(0);
  visible(0.6);
  vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
  fireEvent(document, new Event("visibilitychange"));
  await act(async () => vi.advanceTimersByTimeAsync(1100));
  expect(sent).toHaveLength(0);
  vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
  fireEvent(document, new Event("visibilitychange"));
  await act(async () => vi.advanceTimersByTimeAsync(1000));
  expect(sent.map((e) => e.kind)).toEqual(["impression_visible"]);
  visible(1);
  await act(async () => vi.advanceTimersByTimeAsync(2000));
  expect(sent).toHaveLength(1);
  mounted.unmount();
  expect(disconnected).toBe(true);
});
it("does not infer visibility without observer support and never auto-reports outcomes", async () => {
  vi.stubGlobal("IntersectionObserver", undefined);
  mount();
  await act(async () => vi.advanceTimersByTimeAsync(5000));
  expect(sent).toHaveLength(0);
});
it("uses only explicit why/store actions, leaves Steam link usable when telemetry fails and bounds same-ID retries", async () => {
  vi.mocked(globalThis.fetch).mockImplementation(async (url, init) => {
    if (String(url).endsWith("/api/csrf")) return new Response(JSON.stringify({ token: "a" }));
    sent.push(JSON.parse(String(init?.body)));
    throw new TypeError("offline");
  });
  mount();
  expect(sent).toHaveLength(0);
  const why = screen.getByText("Why this suggestion").parentElement as HTMLDetailsElement;
  why.open = true;
  fireEvent(why, new Event("toggle"));
  await act(async () => {});
  expect(sent).toHaveLength(2);
  expect(sent[0]).toEqual(sent[1]);
  expect(sent[0].kind).toBe("why_opened");
  const link = screen.getByRole("link", { name: "Check on Steam" });
  expect(link).toHaveAttribute("href", "https://store.steampowered.com/app/10");
  fireEvent.click(link);
  await act(async () => {});
  fireEvent.click(link);
  await act(async () => {});
  expect(sent.filter((e) => e.kind === "store_opened")).toHaveLength(2);
  expect(
    sent.every((e) => !["reason", "scope", "score", "rank", "shown_reason"].some((k) => k in e)),
  ).toBe(true);
  expect(screen.getByText(/Steam links still work/)).toBeVisible();
});
it("cancels a qualifying timer on unmount", async () => {
  const mounted = mount();
  visible(1);
  await act(async () => vi.advanceTimersByTimeAsync(900));
  mounted.unmount();
  await act(async () => vi.advanceTimersByTimeAsync(1000));
  expect(sent).toHaveLength(0);
});

it("does not restart a continuous visibility interval when the ratio rises", async () => {
  mount();
  visible(0.5);
  await act(async () => vi.advanceTimersByTimeAsync(700));
  visible(1);
  await act(async () => vi.advanceTimersByTimeAsync(300));
  expect(sent.map((e) => e.kind)).toEqual(["impression_visible"]);
});
it("does not automatically replay a definitive authorization error", async () => {
  vi.mocked(globalThis.fetch).mockImplementation(async (url, init) => {
    if (String(url).endsWith("/api/csrf")) return new Response(JSON.stringify({ token: "a" }));
    sent.push(JSON.parse(String(init?.body)));
    return new Response(JSON.stringify({ detail: { code: "forbidden" } }), { status: 403 });
  });
  mount();
  fireEvent.click(screen.getByRole("link", { name: "Check on Steam" }));
  await act(async () => {});
  expect(sent).toHaveLength(1);
});
