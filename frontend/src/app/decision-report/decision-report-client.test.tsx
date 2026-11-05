import { StrictMode } from "react";
import { beforeEach, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import wire from "../../../../docs/contracts/fixtures/private-api-v1.json";
import { identityFixture, runFixture } from "@/test-fixtures/private-api";
import { invalidateClientSession, setAccountSession } from "@/lib/api";
import type { CatalogIdentity, CreateRunRequest, RunEnvelope } from "@/lib/decision-api";
const view = vi.hoisted(() => ({
  accountIncarnation: "00000000-0000-0000-0000-000000000001",
  epoch: 1,
  checking: false,
  steamId: "76561198000000001",
}));
vi.mock("@/components/account-shell", () => ({ useAccountScope: () => view }));
const capturedCards = vi.hoisted(() => ({ callbacks: [] as (() => void)[] }));
vi.mock("@/components/decision-card", async (importActual) => {
  const actual = await importActual<typeof import("@/components/decision-card")>();
  return {
    ...actual,
    DecisionCard: (props: import("@/components/decision-card").DecisionCardProps) => {
      if (props.onInputsChanged) capturedCards.callbacks.push(props.onInputsChanged);
      return <actual.DecisionCard {...props} />;
    },
  };
});
import { DecisionReportClient } from "./decision-report-client";
let current: () => Promise<Response>;
let history: () => Promise<Response>;
let generate: (body: CreateRunRequest) => Promise<Response>;
let posts: CreateRunRequest[];
let gets: number;
let answers: { path: string; body: Record<string, unknown> }[];
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const nextId = "00000000-0000-0000-0000-000000000088";
const sample = (): RunEnvelope => runFixture() as RunEnvelope;
function changed() {
  const v = sample();
  v.freshness = { matches_current_inputs: false, stale_reasons: ["preferences_changed"] };
  return v;
}
beforeEach(() => {
  vi.restoreAllMocks();
  invalidateClientSession("logout");
  view.accountIncarnation = identityFixture().account_incarnation;
  view.epoch++;
  view.checking = false;
  setAccountSession({ ...view });
  window.history.replaceState({}, "", "/decision-report");
  posts = [];
  gets = 0;
  answers = [];
  capturedCards.callbacks = [];
  current = async () => response(sample());
  history = async () => response(sample());
  generate = async (body) => {
    const v = sample();
    v.run = { ...v.run, run_id: nextId, mode: body.mode, scope: body.scope, context: body.context };
    return response(v);
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = new URL(String(input)).pathname;
    if (path === "/api/csrf") return response({ token: "synthetic-token" });
    if (path === "/recommend/runs/current") {
      gets++;
      return current();
    }
    if (path === "/recommend/runs" && init?.method === "POST") {
      const b = JSON.parse(String(init.body));
      posts.push(b);
      return generate(b);
    }
    if (path.startsWith("/library/games/") && init?.method === "PATCH") {
      const body = JSON.parse(String(init.body));
      answers.push({ path, body });
      return response({ ...wire.game_state, ...body, app_id: Number(path.split("/")[3]) });
    }
    if (path.endsWith("/events")) return response(wire.event_summary);
    if (path.startsWith("/recommend/runs/")) return history();
    throw new Error(`Unexpected route ${path}`);
  });
});
it("reuses current run with truthful ownership, unknown coverage and fewer than three picks", async () => {
  render(<DecisionReportClient />);
  expect(await screen.findByRole("heading", { name: "Synthetic Example" })).toBeVisible();
  expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", wire.run.run.run_id);
  expect(screen.getAllByTestId("decision-card")).toHaveLength(1);
  expect(posts).toHaveLength(0);
  expect(screen.queryByText(/source coverage|evidence support/i)).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Check on Steam" })).toHaveAttribute(
    "href",
    "https://store.steampowered.com/app/10",
  );
  expect(screen.queryByText(/high confidence|85%|HIGH/)).not.toBeInTheDocument();
});
it("creates once for exact no_saved_run under StrictMode", async () => {
  current = async () => response({ detail: wire.errors.no_saved_run }, 404);
  render(
    <StrictMode>
      <DecisionReportClient />
    </StrictMode>,
  );
  await screen.findByRole("heading", { name: "Synthetic Example" });
  expect(posts).toHaveLength(1);
  expect(posts[0]).toMatchObject({ scope: "library", force_refresh: false });
});
it.each([403, 404, 409, 500])("does not create for unrelated GET failure %s", async (status) => {
  current = async () => response({ detail: { code: "unrelated_failure" } }, status);
  render(<DecisionReportClient />);
  await screen.findByRole("alert");
  expect(posts).toHaveLength(0);
});
it("applies social/context, scope and literal secondary modes freely; only explicit refresh forces", async () => {
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await userEvent.selectOptions(screen.getByLabelText("Playing with others"), "coop");
  expect(posts).toHaveLength(0);
  await userEvent.click(screen.getByRole("button", { name: "Update suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0]).toMatchObject({
    context: { social: "coop" },
    force_refresh: false,
    scope: "library",
  });
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "either");
  await waitFor(() => expect(posts).toHaveLength(2));
  await userEvent.click(screen.getByRole("button", { name: "Recent play" }));
  await waitFor(() => expect(posts).toHaveLength(3));
  expect(posts[2]).toMatchObject({ mode: "mood", scope: "either", force_refresh: false });
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(4));
  expect(posts[3].force_refresh).toBe(true);
  expect(screen.queryByLabelText("Time available")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Energy")).not.toBeInTheDocument();
});
it("regenerates changed inputs once and does not loop on repeated stale GETs", async () => {
  current = async () => response(changed());
  render(
    <StrictMode>
      <DecisionReportClient />
    </StrictMode>,
  );
  await waitFor(() =>
    expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId),
  );
  expect(posts).toHaveLength(1);
  fireEvent.focus(window);
  await waitFor(() => expect(gets).toBeGreaterThan(1));
  expect(posts).toHaveLength(1);
});
it("source age warning alone never regenerates and later actual input change does", async () => {
  const old = sample();
  old.run.notes = ["Library source is older than seven days. Sync Steam to update it."];
  current = async () => response(old);
  render(<DecisionReportClient />);
  await screen.findByText(/older than seven days/);
  fireEvent.focus(window);
  await waitFor(() => expect(gets).toBe(2));
  expect(posts).toHaveLength(0);
  current = async () => response(changed());
  fireEvent.focus(window);
  await waitFor(() => expect(posts).toHaveLength(1));
});
it("keeps old cards and exact operation ID through network Retry", async () => {
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  generate = async () => {
    throw new TypeError("offline");
  };
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await screen.findByRole("alert");
  expect(screen.getByRole("heading", { name: "Synthetic Example" })).toBeVisible();
  const id = posts[0].request_id;
  generate = async () => response(sample());
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1].request_id).toBe(id);
});
it("applies producer 429 live quota/reset/retry while preserving the immutable report", async () => {
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  generate = async () => response({ detail: wire.errors.quota }, 429);
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await screen.findByRole("alert");
  expect(screen.getByText(/0 refreshes remaining/)).toBeVisible();
  expect(screen.getByText(/Try again in about 12 hours/)).toBeVisible();
  expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", wire.run.run.run_id);
  expect(screen.queryByText(/upgrade/i)).not.toBeInTheDocument();
});
it("keeps history immutable through focus and only Use current profile creates a free run", async () => {
  const old = changed();
  old.run.context.social = "solo";
  history = async () => response(old);
  render(<DecisionReportClient runId={wire.run.run.run_id} />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await waitFor(() => expect(screen.getByLabelText("Playing with others")).toHaveValue("solo"));
  fireEvent.focus(window);
  await waitFor(() =>
    expect(
      vi
        .mocked(globalThis.fetch)
        .mock.calls.filter(
          (c) => new URL(String(c[0])).pathname === `/recommend/runs/${wire.run.run.run_id}`,
        ),
    ).toHaveLength(2),
  );
  expect(posts).toHaveLength(0);
  await userEvent.click(screen.getByRole("button", { name: "Use current profile" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0]).toMatchObject({ force_refresh: false, context: { social: "solo" } });
});
it("accepts live next-day quota without rewriting a historical run or generating", async () => {
  render(<DecisionReportClient runId={wire.run.run.run_id} />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const fresh = sample();
  fresh.quota = { limit: 3, used: 0, remaining: 3, resets_at: "2026-10-17T00:00:00Z" };
  history = async () => response(fresh);
  fireEvent.focus(window);
  await screen.findByText(/3 refreshes remaining/);
  expect(posts).toHaveLength(0);
  expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", wire.run.run.run_id);
});
it("ignores late current GET after a newer explicit mode selection", async () => {
  let finish!: (r: Response) => void;
  current = () =>
    new Promise((r) => {
      finish = r;
    });
  render(<DecisionReportClient />);
  await userEvent.click(screen.getByRole("button", { name: "Recent play" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await act(async () => {
    finish(response(sample()));
  });
  expect(screen.getByRole("button", { name: "Recent play" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId);
});
it("offers explicit empty-scope correction without silently changing scope", async () => {
  current = async () => response({ detail: wire.errors.no_saved_run }, 404);
  generate = async () =>
    response(
      {
        detail: {
          code: "no_eligible_candidates",
          scope: "library",
          reason_code: "empty_library",
          reason: "Your imported library is empty.",
          suggested_scope: "either",
        },
      },
      409,
    );
  render(<DecisionReportClient />);
  await screen.findByText("Your imported library is empty.");
  expect(posts).toHaveLength(1);
  expect(screen.getByLabelText("Choose from")).toHaveValue("library");
  expect(screen.getByRole("button", { name: "Try Both" })).toBeVisible();
});

it("ignores a late generation after the user applies a newer scope", async () => {
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  let finish!: (r: Response) => void;
  generate = () =>
    new Promise((r) => {
      finish = r;
    });
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "discovery");
  await waitFor(() => expect(posts).toHaveLength(1));
  generate = async (body) => {
    const v = sample();
    v.run = { ...v.run, run_id: nextId, scope: body.scope, context: body.context, mode: body.mode };
    return response(v);
  };
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "either");
  await waitFor(() =>
    expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId),
  );
  await act(async () => {
    finish(response(sample()));
  });
  expect(screen.getByLabelText("Choose from")).toHaveValue("either");
  expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId);
});
it("revalidates on navigation back after a profile correction and keeps replayed older-created current pointer", async () => {
  const first = render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  first.unmount();
  current = async () => response(changed());
  const second = render(<DecisionReportClient />);
  await waitFor(() =>
    expect(screen.getByTestId("run-provenance")).toHaveAttribute("data-run-id", nextId),
  );
  expect(posts).toHaveLength(1);
  second.unmount();
  const older = sample();
  older.run.created_at = "2026-10-14T12:00:00Z";
  older.quota = { ...older.quota, used: 2, remaining: 1 };
  current = async () => response(older);
  render(<DecisionReportClient />);
  await waitFor(() =>
    expect(screen.getByTestId("run-provenance")).toHaveAttribute(
      "data-run-id",
      wire.run.run.run_id,
    ),
  );
  expect(screen.getByText(/1 refresh remaining/)).toBeVisible();
  expect(posts).toHaveLength(1);
});
it("shows an empty lead without inventing alternatives", async () => {
  const v = sample();
  v.run = {
    ...v.run,
    items: [],
    lead: null,
    alternatives: [],
    owned: [],
    discovery: [],
    unknown: [],
  };
  current = async () => response(v);
  render(<DecisionReportClient />);
  await screen.findByText(/No supported lead yet/);
  expect(screen.queryAllByTestId("decision-card")).toHaveLength(0);
  expect(posts).toHaveLength(0);
});
it("hides account data when session expires without creating a replacement run", async () => {
  current = async () => response({ detail: "expired" }, 401);
  render(<DecisionReportClient />);
  await screen.findByText(/Checking your current account/);
  expect(posts).toHaveLength(0);
  expect(screen.queryByTestId("decision-card")).not.toBeInTheDocument();
});

it("does not rebind an old feedback correction callback to a newly authenticated scope", async () => {
  const mounted = render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  const oldCallback = capturedCards.callbacks.at(-1)!;
  view.accountIncarnation = "00000000-0000-0000-0000-000000000099";
  view.epoch++;
  setAccountSession({ ...view });
  mounted.rerender(<DecisionReportClient />);
  await waitFor(() => expect(gets).toBe(2));
  const before = gets;
  await act(async () => {
    oldCallback();
  });
  expect(gets).toBe(before);
  expect(posts).toHaveLength(0);
});
it("keeps an uncertain refresh Retry available after focus revalidation", async () => {
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  generate = async () => {
    throw new TypeError("offline");
  };
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await screen.findByRole("alert");
  const id = posts[0].request_id;
  fireEvent.focus(window);
  await waitFor(() => expect(gets).toBe(2));
  expect(screen.getByRole("button", { name: "Retry" })).toBeVisible();
  generate = async () => response(sample());
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1].request_id).toBe(id);
});
it("free-revalidates successful card input changes, while history stays immutable", async () => {
  const mounted = render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  current = async () => response(changed());
  await act(async () => {
    capturedCards.callbacks.at(-1)!();
  });
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0].force_refresh).toBe(false);
  mounted.unmount();
  const count = posts.length;
  history = async () => response(changed());
  render(<DecisionReportClient runId={wire.run.run.run_id} />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  await act(async () => {
    capturedCards.callbacks.at(-1)!();
  });
  expect(posts).toHaveLength(count);
});
it("renders supplied lead and two alternatives in producer order with separate ownership labels", async () => {
  const v = sample();
  const a = {
    ...v.run.items[0],
    app_id: 20,
    impression_id: "00000000-0000-0000-0000-000000000020",
    name: "Second synthetic",
    rank: 2,
    pool: "unowned" as const,
    ownership_label: "Not in imported library",
  };
  const b = {
    ...a,
    app_id: 30,
    impression_id: "00000000-0000-0000-0000-000000000030",
    name: "Third synthetic",
    rank: 3,
    pool: "unknown" as const,
    ownership_label: "Library membership unknown",
  };
  v.run = {
    ...v.run,
    scope: "either",
    items: [...v.run.items, a, b],
    alternatives: [a, b],
    discovery: [a],
    unknown: [b],
  };
  current = async () => response(v);
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Third synthetic" });
  expect(
    screen.getAllByTestId("decision-card").map((c) => c.getAttribute("data-impression-id")),
  ).toEqual([wire.run.run.items[0].impression_id, a.impression_id, b.impression_id]);
  expect(screen.getByText("Not sure if you have it")).toBeVisible();
});
it("labels retained cards as the previous report when a new scope cannot generate", async () => {
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  generate = async () => {
    throw new TypeError("offline");
  };
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "discovery");
  await screen.findByRole("alert");
  expect(screen.getByText(/Showing your previous report for My games/)).toBeVisible();
});

it("passes live catalog identities to cards and keeps IDs inside Advanced details", async () => {
  const run = sample();
  run.catalog_identities = { "10": structuredClone(wire.catalog_identity) as CatalogIdentity };
  current = async () => response(run);
  render(<DecisionReportClient />);
  const [heading] = await screen.findAllByRole("heading", { name: "Synthetic Example" });
  const card = heading.closest("article")!;
  const id = within(card).getByText(wire.catalog_identity.hyperion_game_id);
  expect(id).not.toBeVisible();
  expect(within(card).getByRole("link", { name: "Check on Steam" })).toBeVisible();
  fireEvent.click(within(card).getByText("Why this pick"));
  fireEvent.click(within(card).getByText("Advanced details"));
  expect(id).toBeVisible();
});

it("keeps search diagnostics collapsed while the pick and action stay visible", async () => {
  const run = sample();
  run.run.notes = [
    "familiar_retrieval_budget_exhausted",
    "verified_encoder_unavailable_tag_fallback",
  ];
  current = async () => response(run);
  render(<DecisionReportClient />);
  expect(await screen.findByRole("heading", { name: "Synthetic Example" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Check on Steam" })).toBeVisible();
  expect(screen.getByText(/Some candidate searches hit their limit/)).not.toBeVisible();
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText(/Some candidate searches hit their limit/)).toBeVisible();
  expect(screen.getByText(/Similarity matching is limited/)).toBeVisible();
});

it("keeps platform selection in requests across scope changes and refreshes", async () => {
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  expect(screen.getByLabelText("Platform")).toHaveValue("all");
  await userEvent.selectOptions(screen.getByLabelText("Platform"), "playstation");
  await userEvent.click(screen.getByRole("button", { name: "Update suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0]).toMatchObject({ context: { platform: "playstation" }, force_refresh: false });
  await userEvent.selectOptions(screen.getByLabelText("Choose from"), "discovery");
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1]).toMatchObject({ context: { platform: "playstation" }, scope: "discovery" });
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(3));
  expect(posts[2]).toMatchObject({ context: { platform: "playstation" }, force_refresh: true });
  expect(screen.getByTestId("run-provenance")).not.toHaveAttribute("open");
});

it("explains an empty platform-filtered report without promising current availability", async () => {
  const empty = sample();
  empty.run = {
    ...empty.run,
    context: { ...empty.run.context, platform: "playstation" },
    items: [],
    lead: null,
    owned: [],
    alternatives: [],
    discovery: [],
    unknown: [],
  };
  current = async () => response(empty);
  render(<DecisionReportClient />);
  expect(await screen.findByText(/No supported PlayStation picks/)).toBeVisible();
  await waitFor(() => expect(screen.getByLabelText("Platform")).toHaveValue("playstation"));
  expect(screen.getByText(/Try All platforms/)).toBeVisible();
});

it("shows unlimited testing refreshes and can refresh after the ordinary allowance is spent", async () => {
  const unlimited = () => {
    const v = sample();
    v.quota = { ...v.quota, used: 5, remaining: 0, unlimited: true };
    return v;
  };
  current = async () => response(unlimited());
  generate = async () => response(unlimited());
  render(<DecisionReportClient />);
  expect(await screen.findByText("Unlimited refreshes while testing")).toBeVisible();
  expect(
    screen.queryByText(/remaining today|Only a successful refresh uses one/),
  ).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0].force_refresh).toBe(true);
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Refresh suggestions" })).toBeEnabled(),
  );
  expect(screen.getByText("Unlimited refreshes while testing")).toBeVisible();
});

it("asks the Quick check beside the report and refreshes for free once the last answer closes it", async () => {
  const asking = (): RunEnvelope => ({
    ...sample(),
    quick_check: [{ app_id: 30, name: "Doom", hours: 1.5 }],
  });
  current = async () => response(asking());
  render(<DecisionReportClient />);
  expect(await screen.findByRole("heading", { name: "Quick check" })).toBeVisible();
  expect(screen.getByText(/You've played Doom for about 1.5 hours/)).toBeVisible();
  const quota = document.body.textContent?.match(/\d+ refreshes? remaining today/)?.[0];
  expect(quota).toBeTruthy();
  const before = gets;
  const changedAfterAnswer = { ...asking(), quick_check: [] } as RunEnvelope;
  changedAfterAnswer.freshness = {
    matches_current_inputs: false,
    stale_reasons: ["game_state_changed"],
  };
  current = async () => response(changedAfterAnswer);
  await userEvent.click(screen.getByRole("button", { name: "Skip: Doom" }));
  await waitFor(() => expect(gets).toBe(before + 1));
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(answers).toHaveLength(1);
  expect(answers[0].path).toBe("/library/games/30/state");
  expect(answers[0].body).toMatchObject({ expected_revision: 0, note: "Quick check: skipped" });
  // The refresh is the ordinary free update: never a forced run, so the allowance is untouched.
  expect(posts.every((p) => p.force_refresh === false)).toBe(true);
  await waitFor(() => expect(document.body.textContent).toContain(quota!));
  expect(screen.queryByRole("heading", { name: "Quick check" })).not.toBeInTheDocument();
});
it("shows no Quick check on a saved historical report", async () => {
  history = async () =>
    response({ ...sample(), quick_check: [{ app_id: 30, name: "Doom", hours: 1.5 }] });
  render(<DecisionReportClient runId={wire.run.run.run_id} />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  expect(screen.queryByRole("heading", { name: "Quick check" })).not.toBeInTheDocument();
});
it("does not ask about a game that is one of the report's picks", async () => {
  current = async () =>
    response({ ...sample(), quick_check: [{ app_id: 10, name: "Synthetic Example", hours: 1 }] });
  render(<DecisionReportClient />);
  await screen.findByRole("heading", { name: "Synthetic Example" });
  expect(screen.queryByRole("heading", { name: "Quick check" })).not.toBeInTheDocument();
});
