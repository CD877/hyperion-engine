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
function mount(runId?: string) {
  return render(
    <AccountShell>
      <DecisionReportClient runId={runId} />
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
    if (path === "/recommend/runs/current" || path === `/recommend/runs/${nextId}`) {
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

it.each(["settled", "uncertain"] as const)(
  "automatically resolves an interrupted free operation (%s) then updates changed current inputs",
  async (outcome) => {
    const post = deferred<Response>();
    const stale = saved();
    stale.freshness = {
      ...stale.freshness,
      matches_current_inputs: false,
      stale_reasons: ["dismissal_changed"],
    };
    current = async () => response(stale);
    generate = () => post.promise;
    mount();
    await waitFor(() => expect(posts).toHaveLength(1));
    const original = posts[0];
    expect(original.body.force_refresh).toBe(false);
    const bootstrap = deferred<Response>();
    me = () => bootstrap.promise;
    fireEvent.focus(window);
    await screen.findByText("Checking Steam connection…");
    const changed = saved(original.body);
    changed.freshness = {
      ...changed.freshness,
      matches_current_inputs: false,
      stale_reasons: ["profile_changed", "as_of_day_changed", "dismissal_changed"],
    };
    current = async () => response(changed);
    await act(async () => {
      if (outcome === "settled") post.resolve(response(changed, 201));
      else post.reject(new TypeError("offline"));
    });
    expect(posts).toHaveLength(1);
    generate = async (body) => {
      if (body.request_id === original.body.request_id) return response(changed);
      const fresh = saved(body);
      current = async () => response(fresh);
      return response(fresh, 201);
    };
    await act(async () => bootstrap.resolve(response(identityFixture())));
    await waitFor(() => expect(posts).toHaveLength(3));
    expect(posts[1]).toEqual(original);
    expect(posts[2].body.request_id).not.toBe(original.body.request_id);
    expect(posts.every((p) => p.body.force_refresh === false)).toBe(true);
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument(),
    );
    await waitFor(() =>
      expect(screen.queryByText(/This report uses earlier inputs/)).not.toBeInTheDocument(),
    );
    me = async () => response(identityFixture());
    fireEvent.focus(window);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
    );
    expect(posts).toHaveLength(3);
  },
);

async function interruptFree() {
  const post = deferred<Response>();
  generate = () => post.promise;
  mount();
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "discovery");
  await waitFor(() => expect(posts).toHaveLength(1));
  const bootstrap = deferred<Response>();
  me = () => bootstrap.promise;
  fireEvent.focus(window);
  await screen.findByText("Checking Steam connection…");
  return { post, bootstrap, original: posts[0] };
}

it("preserves the applied selection when resolving free work before a different stale server current", async () => {
  const { post, bootstrap, original } = await interruptFree();
  await act(async () => post.resolve(response(saved(original.body), 201)));
  const old = saved();
  old.freshness = {
    ...old.freshness,
    matches_current_inputs: false,
    stale_reasons: ["as_of_day_changed"],
  };
  current = async () => response(old);
  generate = async (body) => response(saved(body));
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await waitFor(() => expect(posts).toHaveLength(3));
  expect(posts[1]).toEqual(original);
  expect(posts[2].body.scope).toBe("discovery");
  expect(posts[2].body.context).toEqual(original.body.context);
  expect(posts[2].body.mode).toBe(original.body.mode);
  expect(screen.getByLabelText("Choose from")).toHaveValue("discovery");
  old.run.scope = "discovery";
  me = async () => response(identityFixture());
  for (let i = 0; i < 3; i++) {
    const before = gets;
    fireEvent.focus(window);
    await waitFor(() => expect(gets).toBeGreaterThan(before));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
    );
  }
  // The unchanged stale snapshot cannot launch another update on every focus.
  expect(posts).toHaveLength(3);
});

it("bounds failed automatic replay across repeated checks and retains exact deliberate Retry", async () => {
  const { post, bootstrap, original } = await interruptFree();
  await act(async () => post.reject(new TypeError("offline")));
  generate = async () => {
    throw new TypeError("still offline");
  };
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1]).toEqual(original);
  await screen.findByRole("button", { name: "Retry" });
  me = async () => response(identityFixture());
  for (let i = 0; i < 3; i++) {
    const before = gets;
    fireEvent.focus(window);
    await waitFor(() => expect(gets).toBeGreaterThan(before));
    await waitFor(() => expect(screen.getByRole("button", { name: "Retry" })).toBeEnabled());
  }
  expect(posts).toHaveLength(2);
  expect(screen.getByRole("heading", { name: "Synthetic Example" })).toBeVisible();
  expect(screen.getByLabelText("Choose from")).toHaveValue("discovery");
  generate = async (body) => response(saved(body));
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(posts).toHaveLength(3));
  expect(posts[2]).toEqual(original);
});

it("replays the exact operation once more when checking fences the automatic replay", async () => {
  const { post, bootstrap, original } = await interruptFree();
  await act(async () => post.resolve(response(saved(original.body))));
  const replay = deferred<Response>();
  generate = () => replay.promise;
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await waitFor(() => expect(posts).toHaveLength(2));
  const second = deferred<Response>();
  me = () => second.promise;
  fireEvent.focus(window);
  await screen.findByText("Checking Steam connection…");
  await act(async () => replay.resolve(response(saved(original.body))));
  const stale = saved(original.body);
  stale.freshness = {
    ...stale.freshness,
    matches_current_inputs: false,
    stale_reasons: ["as_of_day_changed"],
  };
  current = async () => response(stale);
  generate = async (body) => {
    if (body.request_id === original.body.request_id) return response(stale);
    const fresh = saved(body);
    current = async () => response(fresh);
    return response(fresh);
  };
  await act(async () => second.resolve(response(identityFixture())));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
  );
  expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  expect(posts).toHaveLength(4);
  expect(posts[1]).toEqual(original);
  expect(posts[2]).toEqual(original);
  expect(posts[3].body.request_id).not.toBe(original.body.request_id);
  expect(posts[3].body.scope).toBe("discovery");
  expect(posts.every((p) => !p.body.force_refresh)).toBe(true);
  expect(screen.queryByText(/This report uses earlier inputs/)).not.toBeInTheDocument();
});

it("keeps a later deliberate selection when the old automatic replay finishes", async () => {
  const { post, bootstrap, original } = await interruptFree();
  await act(async () => post.resolve(response(saved(original.body))));
  const replay = deferred<Response>();
  generate = () => replay.promise;
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await waitFor(() => expect(posts).toHaveLength(2));
  generate = async (body) => response(saved(body));
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "either");
  await waitFor(() => expect(posts).toHaveLength(3));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
  );
  const before = gets;
  await act(async () => replay.resolve(response(saved(original.body))));
  expect(screen.getByLabelText("Choose from")).toHaveValue("either");
  expect(screen.queryByText(/Showing your previous report/)).not.toBeInTheDocument();
  expect(gets).toBe(before);
  expect(posts).toHaveLength(3);
});

it.each([false, true])(
  "never replays free A work into replacement B (same Steam: %s)",
  async (sameSteam) => {
    const { post, bootstrap } = await interruptFree();
    const replacement = identityFixture({
      account_incarnation: "00000000-0000-0000-0000-000000000099",
      ...(sameSteam ? {} : { steam_id: "76561198000000002" }),
    });
    await act(async () => bootstrap.resolve(response(replacement)));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
    );
    await act(async () => post.resolve(response(saved(posts[0].body))));
    expect(posts).toHaveLength(1);
    expect(screen.getByLabelText("Choose from")).toHaveValue("library");
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  },
);

it("does not regenerate stale history on real account checking", async () => {
  const old = saved();
  old.freshness = {
    ...old.freshness,
    matches_current_inputs: false,
    stale_reasons: ["as_of_day_changed"],
  };
  current = async () => response(old);
  mount(nextId);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const before = gets;
  fireEvent.focus(window);
  await waitFor(() => expect(gets).toBeGreaterThan(before));
  await screen.findByRole("button", { name: "Use current profile" });
  expect(posts).toHaveLength(0);
});

it("joins a still-running original free request after revalidation without another POST", async () => {
  const { post, bootstrap, original } = await interruptFree();
  const changed = saved(original.body);
  changed.freshness = {
    ...changed.freshness,
    matches_current_inputs: false,
    stale_reasons: ["as_of_day_changed"],
  };
  current = async () => response(changed);
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await screen.findByText(/Updating suggestions/);
  expect(posts).toHaveLength(1);
  generate = async (body) => response(saved(body));
  await act(async () => post.resolve(response(changed, 201)));
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1].body.request_id).not.toBe(original.body.request_id);
  expect(posts.every((p) => !p.body.force_refresh)).toBe(true);
});

it.each(["source age", "unavailable", "update failure"] as const)(
  "does not turn recovered free work into an automatic loop on %s",
  async (outcome) => {
    const { post, bootstrap, original } = await interruptFree();
    await act(async () => post.resolve(response(saved(original.body))));
    const live = saved(original.body);
    if (outcome === "update failure")
      live.freshness = {
        ...live.freshness,
        matches_current_inputs: false,
        stale_reasons: ["as_of_day_changed"],
      };
    else live.run.notes = ["Imported source observations are old."];
    current = async () =>
      outcome === "unavailable" ? response({ detail: "unavailable" }, 503) : response(live);
    generate = async (body) => {
      if (body.request_id === original.body.request_id) return response(live);
      throw new TypeError("update offline");
    };
    await act(async () => bootstrap.resolve(response(identityFixture())));
    const count = outcome === "update failure" ? 3 : 2;
    await waitFor(() => expect(posts).toHaveLength(count));
    if (outcome !== "source age") await screen.findByRole("button", { name: "Retry" });
    else
      await waitFor(() =>
        expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
      );
    me = async () => response(identityFixture());
    for (let i = 0; i < 3; i++) {
      const before = gets;
      fireEvent.focus(window);
      await waitFor(() => expect(gets).toBeGreaterThan(before));
      await waitFor(() =>
        expect(screen.queryByText(/Updating suggestions/)).not.toBeInTheDocument(),
      );
    }
    expect(posts).toHaveLength(count);
    expect(screen.getByRole("heading", { name: "Synthetic Example" })).toBeVisible();
    expect(posts.every((p) => !p.body.force_refresh)).toBe(true);
    if (outcome !== "source age")
      expect(screen.getByRole("button", { name: "Retry" })).toBeEnabled();
  },
);

it("discards interrupted free work after logout even if its old account check completes", async () => {
  const { post, bootstrap, original } = await interruptFree();
  act(() => invalidateClientSession("logout"));
  await screen.findByText("Connect Steam to get started.");
  await act(async () => {
    bootstrap.resolve(response(identityFixture()));
    post.resolve(response(saved(original.body)));
  });
  expect(posts).toHaveLength(1);
  expect(screen.queryByRole("heading", { name: "Synthetic Example" })).not.toBeInTheDocument();
});

it("caps exact free replay sends when checking repeatedly fences their responses", async () => {
  const { post, bootstrap, original } = await interruptFree();
  await act(async () => post.resolve(response(saved(original.body))));
  let replay = deferred<Response>();
  generate = () => replay.promise;
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await waitFor(() => expect(posts).toHaveLength(2));
  for (let i = 0; i < 2; i++) {
    const check = deferred<Response>();
    me = () => check.promise;
    fireEvent.focus(window);
    await screen.findByText("Checking Steam connection…");
    await act(async () => replay.resolve(response(saved(original.body))));
    replay = deferred<Response>();
    await act(async () => check.resolve(response(identityFixture())));
    if (i === 0) await waitFor(() => expect(posts).toHaveLength(3));
  }
  await screen.findByRole("button", { name: "Retry" });
  expect(posts).toHaveLength(3);
  expect(posts[1]).toEqual(original);
  expect(posts[2]).toEqual(original);
  me = async () => response(identityFixture());
  const before = gets;
  fireEvent.focus(window);
  await waitFor(() => expect(gets).toBeGreaterThan(before));
  await waitFor(() => expect(screen.getByRole("button", { name: "Retry" })).toBeEnabled());
  expect(posts).toHaveLength(3);
});

it("preserves the exact free recovery body through the one typed CSRF retry", async () => {
  const { post, bootstrap, original } = await interruptFree();
  await act(async () => post.reject(new TypeError("offline")));
  generate = async (body) =>
    posts.length === 2 ? response(wire.errors.csrf_failed, 403) : response(saved(body));
  current = async () => response(saved(original.body));
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
  );
  expect(posts).toHaveLength(3);
  expect(posts[1]).toEqual(original);
  expect(posts[2]).toEqual(original);
});

it("does not spend the checking-only replay allowance on a genuine network failure", async () => {
  const { post, bootstrap, original } = await interruptFree();
  await act(async () => post.resolve(response(saved(original.body))));
  const replay = deferred<Response>();
  generate = () => replay.promise;
  await act(async () => bootstrap.resolve(response(identityFixture())));
  await waitFor(() => expect(posts).toHaveLength(2));
  const check = deferred<Response>();
  me = () => check.promise;
  fireEvent.focus(window);
  await screen.findByText("Checking Steam connection…");
  await act(async () => replay.reject(new TypeError("offline")));
  await act(async () => check.resolve(response(identityFixture())));
  await screen.findByRole("button", { name: "Retry" });
  expect(posts).toHaveLength(2);
  expect(posts[1]).toEqual(original);
});
