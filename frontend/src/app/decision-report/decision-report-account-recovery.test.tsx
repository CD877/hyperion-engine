import { beforeEach, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { identityFixture, runFixture } from "@/test-fixtures/private-api";
import wire from "../../../../docs/contracts/fixtures/private-api-v1.json";
import { invalidateClientSession } from "@/lib/api";
import type { CreateRunRequest, RunEnvelope } from "@/lib/decision-api";
import { AccountShell } from "@/components/account-shell";
import { DecisionReportClient } from "./decision-report-client";
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
const nextId = "00000000-0000-0000-0000-000000000088";
let current: () => Promise<Response>;
let me: () => Promise<Response>;
let generate: (body: CreateRunRequest) => Promise<Response>;
let posts: { body: CreateRunRequest; json: string; incarnation: string | null }[];
let gets: number;
function saved(body?: CreateRunRequest): RunEnvelope {
  const envelope = runFixture() as RunEnvelope;
  if (body)
    envelope.run = {
      ...envelope.run,
      run_id: nextId,
      mode: body.mode,
      scope: body.scope,
      context: body.context,
    };
  return envelope;
}
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (failure: Error) => void;
  const promise = new Promise<T>((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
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
  posts = [];
  gets = 0;
  me = async () => response(identityFixture());
  current = async () => response(saved());
  generate = async () => {
    throw new TypeError("offline");
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = new URL(String(input)).pathname;
    if (path === "/me") return me();
    if (path === "/api/csrf") return response({ token: "synthetic-token" });
    if (path.endsWith("/events")) return response(wire.event_summary);
    if (path === "/recommend/runs/current") {
      gets++;
      return current();
    }
    if (path === "/recommend/runs" && init?.method === "POST") {
      const json = String(init.body);
      const body = JSON.parse(json) as CreateRunRequest;
      posts.push({
        body,
        json,
        incarnation: new Headers(init.headers).get("X-Account-Incarnation"),
      });
      return generate(body);
    }
    throw new Error(`Unexpected route ${path}`);
  });
});
it.each(["scope", "context", "mode"] as const)(
  "preserves failed applied %s through real same-account focus while refreshing live quota",
  async (field) => {
    mount();
    await screen.findByRole("heading", { name: "Synthetic Example" });
    if (field === "scope")
      await userEvent.selectOptions(screen.getByLabelText("Choose from"), "discovery");
    if (field === "context") {
      await userEvent.selectOptions(screen.getByLabelText("Social preference"), "coop");
      await userEvent.click(screen.getByRole("button", { name: "Apply context" }));
    }
    if (field === "mode") {
      await userEvent.click(screen.getByText("How suggestions are ranked"));
      await userEvent.click(screen.getByRole("button", { name: "Recent games" }));
    }
    await screen.findByRole("alert");
    const original = posts[0];
    const live = saved();
    live.quota = { ...live.quota, used: 2, remaining: 1 };
    current = async () => response(live);
    fireEvent.focus(window);
    await screen.findByText(/1 refresh remaining/);
    if (field === "scope") expect(screen.getByLabelText("Choose from")).toHaveValue("discovery");
    if (field === "context") expect(screen.getByLabelText("Social preference")).toHaveValue("coop");
    if (field === "mode")
      expect(screen.getByRole("button", { name: "Recent games" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    expect(screen.getByText(/Showing your previous report/)).toBeVisible();
    expect(posts).toHaveLength(1);
    generate = async (body) => response(saved(body));
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(posts).toHaveLength(2));
    expect(posts[1].json).toBe(original.json);
    await waitFor(() =>
      expect(screen.queryByText(/Showing your previous report/)).not.toBeInTheDocument(),
    );
  },
);
it("recovers a failed refresh after real checking and retries the exact scoped body before another paid operation", async () => {
  const post = deferred<Response>();
  generate = () => post.promise;
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  const original = posts[0];
  const bootstrap = deferred<Response>();
  me = () => bootstrap.promise;
  fireEvent.focus(window);
  await screen.findByText("Checking Steam connection…");
  await act(async () => {
    post.reject(new TypeError("offline"));
  });
  expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  expect(posts).toHaveLength(1);
  await act(async () => {
    bootstrap.resolve(response(identityFixture()));
  });
  await waitFor(() => expect(gets).toBeGreaterThan(1));
  expect(await screen.findByRole("button", { name: "Retry" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  expect(posts).toHaveLength(1);
  generate = async (body) => response(saved(body));
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1]).toEqual(original);
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
  );
});
it("recovers a successful but fenced refresh during checking using the same operation ID without consuming its late response", async () => {
  const post = deferred<Response>();
  generate = () => post.promise;
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  const original = posts[0];
  const bootstrap = deferred<Response>();
  me = () => bootstrap.promise;
  fireEvent.focus(window);
  await screen.findByText("Checking Steam connection…");
  const committed = saved(original.body);
  committed.quota = { ...committed.quota, used: 2, remaining: 1 };
  await act(async () => {
    post.resolve(response(committed));
  });
  current = async () => response(committed);
  await act(async () => {
    bootstrap.resolve(response(identityFixture()));
  });
  await screen.findByRole("button", { name: "Retry" });
  expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeDisabled();
  expect(posts).toHaveLength(1);
  generate = async () => response(committed);
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1]).toEqual(original);
  await screen.findByText(/1 refresh remaining/);
  expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId);
});
it("does not replay an old paid operation or consume its late response after account incarnation replacement", async () => {
  const post = deferred<Response>();
  generate = () => post.promise;
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  const original = posts[0];
  const replacement = identityFixture({
    account_incarnation: "00000000-0000-0000-0000-000000000099",
  });
  me = async () => response(replacement);
  fireEvent.focus(window);
  await waitFor(() => expect(gets).toBeGreaterThan(1));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
  );
  expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  generate = async (body) => response(saved(body));
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1].body.request_id).not.toBe(original.body.request_id);
  expect(posts.map((p) => p.incarnation)).toEqual([
    identityFixture().account_incarnation,
    replacement.account_incarnation,
  ]);
  await waitFor(() =>
    expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId),
  );
  await act(async () => {
    post.resolve(response(saved()));
  });
  expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId);
  expect(posts).toHaveLength(2);
});
it("adopts a genuine server current selection on same-account focus when no unresolved local intent exists", async () => {
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const latest = saved();
  latest.run.scope = "either";
  latest.run.mode = "mood";
  latest.run.context.social = "solo";
  current = async () => response(latest);
  fireEvent.focus(window);
  await waitFor(() => expect(screen.getByLabelText("Choose from")).toHaveValue("either"));
  await waitFor(() => expect(screen.getByLabelText("Social preference")).toHaveValue("solo"));
  await userEvent.click(screen.getByText("How suggestions are ranked"));
  expect(screen.getByRole("button", { name: "Recent games" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(posts).toHaveLength(0);
});

it("keeps free scope correction available after a definitive quota429 and same-account recheck", async () => {
  generate = async () => response({ detail: wire.errors.quota }, 429);
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await screen.findByRole("alert");
  fireEvent.focus(window);
  await waitFor(() => expect(gets).toBeGreaterThan(1));
  await waitFor(() => expect(screen.getByRole("button", { name: "Retry" })).toBeVisible());
  expect(screen.getByLabelText("Choose from")).toBeEnabled();
  generate = async (body) => response(saved(body));
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "either");
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1].body.force_refresh).toBe(false);
});
