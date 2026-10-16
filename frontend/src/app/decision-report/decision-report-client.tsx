"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { DecisionCard } from "@/components/decision-card";
import { useAccountScope } from "@/components/account-shell";
import { ContextAssessments, DecisionContextControls } from "@/components/decision-context";
import { CandidateDetails, DecisionOptions } from "@/components/decision-options";
import { RunProvenance } from "@/components/run-provenance";
import { fetchPreferences } from "@/lib/preferences-api";
import { ApiError, subscribeClientSession, type AccountRequestScope } from "@/lib/api";
import {
  DEFAULT_SELECTION,
  executeRunOperation,
  getCurrentRun,
  getRun,
  runOperation,
  selectionKey,
  type RunEnvelope,
  type RunOperation,
  type RunSelection,
  type QuotaOut,
} from "@/lib/decision-api";
import {
  fetchRunEvents,
  projectRun,
  expiryLabel,
  type RunEvent,
  type DismissalScope,
  type EventReceipt,
} from "@/lib/feedback-api";
const scopeLabels = { library: "My library", discovery: "Discover", either: "Either" };
const freshnessLabels = {
  account_changed: "Account changed",
  profile_changed: "Profile changed",
  catalog_changed: "Catalog changed",
  policy_changed: "Recommendation policy changed",
  preferences_changed: "Preferences changed",
  game_state_changed: "Game state changed",
  as_of_day_changed: "Evidence day changed",
  dismissal_changed: "Dismissals changed",
};
export function DecisionReportClient({ runId }: { runId?: string }) {
  const view = useAccountScope();
  const liveScope = useRef(view);
  liveScope.current = view;
  const originatingScope = view.accountIncarnation
    ? Object.freeze({ accountIncarnation: view.accountIncarnation, epoch: view.epoch })
    : null;
  const [selection, setSelection] = useState<RunSelection>(DEFAULT_SELECTION);
  const selected = useRef(selection);
  const selectionRevision = useRef(0);
  const [data, setData] = useState<RunEnvelope | null>(null);
  const [eventHistory, setEventHistory] = useState<{ runId: string; events: RunEvent[] } | null>(
    null,
  );
  const [temporaryDismissals, setTemporaryDismissals] = useState<
    { eventId: string; expiresAt: string }[]
  >([]);
  const [timezone, setTimezone] = useState<string | null>(null);
  const [eventError, setEventError] = useState(false);
  const [eventRevision, reloadEvents] = useState(0);
  const [clock, setClock] = useState(Date.now());
  const [quota, setQuota] = useState<QuotaOut | null>(null);
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [busy, setBusy] = useState(false);
  const [needsRecovery, setNeedsRecovery] = useState(false);
  const [historical, setHistorical] = useState(runId);
  const historicalRef = useRef(historical);
  historicalRef.current = historical;
  const [invalidated, setInvalidated] = useState(false);
  const sequence = useRef(0);
  const focusPromoted = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const controller = useRef<AbortController | null>(null);
  const pending = useRef<RunOperation | null>(null);
  const interrupted = useRef<RunOperation | null>(null);
  const recoveries = useRef(
    new WeakMap<
      RunOperation,
      {
        result: Promise<RunEnvelope>;
        failed: boolean;
        checkingInterrupted: boolean;
        attempts: number;
      }
    >(),
  );
  const generating = useRef(false);
  const attempted = useRef(new Set<string>());
  const readRef = useRef<() => Promise<void>>(async () => {});
  const active = (scope: AccountRequestScope) =>
    !liveScope.current.checking &&
    liveScope.current.accountIncarnation === scope.accountIncarnation &&
    liveScope.current.epoch === scope.epoch;
  const choose = useCallback((s: RunSelection) => {
    selected.current = s;
    selectionRevision.current++;
    setSelection(s);
  }, []);
  const generate = useCallback(
    async (op: RunOperation, scope: AccountRequestScope, result?: Promise<RunEnvelope>) => {
      if (!active(scope)) return false;
      const own = ++sequence.current;
      controller.current?.abort();
      pending.current = op;
      interrupted.current = null;
      setNeedsRecovery(false);
      generating.current = true;
      setBusy(true);
      setError(null);
      try {
        const envelope = await (result ?? executeRunOperation(op, scope));
        if (own !== sequence.current || !active(scope)) return false;
        setData(envelope);
        setQuota(envelope.quota);
        pending.current = null;
        interrupted.current = null;
        setNeedsRecovery(false);
        return true;
      } catch (failure) {
        if (own !== sequence.current || !active(scope)) return false;
        const e = failure instanceof Error ? failure : new Error("Could not load suggestions.");
        setError(e);
        setNeedsRecovery(!(e instanceof ApiError) || e.status >= 500);
        if (e instanceof ApiError && e.quota) setQuota(e.quota);
        return false;
      } finally {
        if (own === sequence.current && active(scope)) {
          generating.current = false;
          setBusy(false);
        }
      }
    },
    [],
  );
  const read = useCallback(
    async (scope: AccountRequestScope, preserveSelection = false) => {
      if (!active(scope) || generating.current) return;
      const own = ++sequence.current;
      const revision = selectionRevision.current;
      controller.current?.abort();
      const abort = new AbortController();
      controller.current = abort;
      setBusy(true);
      if (!pending.current) setError(null);
      try {
        const id = historicalRef.current;
        const envelope = id
          ? await getRun(id, scope, abort.signal)
          : await getCurrentRun(scope, abort.signal);
        if (own !== sequence.current || !active(scope)) return;
        setData(envelope);
        setQuota(envelope.quota);
        if (!preserveSelection && selectionRevision.current === revision && !pending.current) {
          const saved = {
            mode: envelope.run.mode,
            scope: envelope.run.scope,
            context: envelope.run.context,
          };
          selected.current = saved;
          setSelection(saved);
        }
        if (!id && !envelope.freshness.matches_current_inputs && !pending.current) {
          const signature = JSON.stringify([
            envelope.run.versions,
            envelope.freshness.stale_reasons.slice().sort(),
            selectionKey(selected.current),
            new Date().toISOString().slice(0, 10),
          ]);
          if (!attempted.current.has(signature)) {
            attempted.current.add(signature);
            await generate(
              runOperation(selected.current, scope, `invalidated:${signature}`),
              scope,
            );
          }
        }
      } catch (failure) {
        if (own !== sequence.current || !active(scope) || abort.signal.aborted) return;
        if (
          !historicalRef.current &&
          !pending.current &&
          failure instanceof ApiError &&
          failure.status === 404 &&
          failure.code === "no_saved_run"
        ) {
          await generate(runOperation(selected.current, scope, "initial"), scope);
        } else
          setError(failure instanceof Error ? failure : new Error("Could not load this report."));
      } finally {
        if (own === sequence.current && active(scope)) setBusy(false);
      }
    },
    [generate],
  );
  useEffect(() => {
    if (view.checking || !view.accountIncarnation) return;
    const scope = Object.freeze({ accountIncarnation: view.accountIncarnation, epoch: view.epoch });
    setInvalidated(false);
    let recovery: RunOperation | null = null;
    const unresolved = pending.current;
    if (unresolved) {
      if (
        unresolved.scope.accountIncarnation === scope.accountIncarnation &&
        unresolved.scope.epoch === scope.epoch
      ) {
        if (interrupted.current === unresolved) {
          // Checking fenced the old response. Resolve free work once under its
          // confirmed originating scope before considering a new current update.
          // Join the same attempt across checks. U1 may reject its response while
          // checking; allow one further exact replay, never an endless retry loop.
          // Paid or failed recovery remains an explicit exact-operation Retry.
          const previous = recoveries.current.get(unresolved);
          if (
            !historicalRef.current &&
            !unresolved.request.force_refresh &&
            (!previous?.failed || (previous.checkingInterrupted && previous.attempts < 2))
          ) {
            recovery = unresolved;
          }
          interrupted.current = null;
          setNeedsRecovery(true);
          setError((previous) => previous ?? new Error("Retry the interrupted operation."));
        }
      } else {
        pending.current = null;
        interrupted.current = null;
        setNeedsRecovery(false);
        setError(null);
      }
    }
    const revalidate = async () => {
      if (document.visibilityState !== "hidden") await read(scope);
    };
    readRef.current = () => read(scope);
    if (recovery) {
      let attempt = recoveries.current.get(recovery);
      if (!attempt || attempt.failed) {
        const started = {
          result: executeRunOperation(recovery, scope),
          failed: false,
          checkingInterrupted: false,
          attempts: (attempt?.attempts ?? 0) + 1,
        };
        recoveries.current.set(recovery, started);
        void started.result.catch((failure) => {
          started.failed = true;
          started.checkingInterrupted =
            failure instanceof ApiError &&
            failure.status === 409 &&
            failure.code === "account_context_changed" &&
            liveScope.current.checking &&
            liveScope.current.accountIncarnation === scope.accountIncarnation &&
            liveScope.current.epoch === scope.epoch;
        });
        attempt = started;
      }
      void generate(recovery, scope, attempt.result).then((resolved) => {
        if (resolved) void read(scope, true);
      });
    } else void revalidate();
    const listener = () => {
      void revalidate();
    };
    const unsubscribe = subscribeClientSession(() => {
      sequence.current++;
      controller.current?.abort();
      pending.current = null;
      interrupted.current = null;
      setNeedsRecovery(false);
      generating.current = false;
      setData(null);
      setEventHistory(null);
      setTemporaryDismissals([]);
      setTimezone(null);
      setQuota(null);
      setError(null);
      setInvalidated(true);
    });
    window.addEventListener("focus", listener);
    window.addEventListener("pageshow", listener);
    document.addEventListener("visibilitychange", listener);
    const cancel = () => {
      if (generating.current) interrupted.current = pending.current;
      sequence.current++;
      controller.current?.abort();
      generating.current = false;
    };
    return () => {
      cancel();
      unsubscribe();
      window.removeEventListener("focus", listener);
      window.removeEventListener("pageshow", listener);
      document.removeEventListener("visibilitychange", listener);
    };
  }, [view.accountIncarnation, view.epoch, view.checking, read, generate]);
  useEffect(() => {
    if (view.checking || !view.accountIncarnation) return;
    const scope = Object.freeze({ accountIncarnation: view.accountIncarnation, epoch: view.epoch });
    const abort = new AbortController();
    void fetchPreferences(scope, abort.signal)
      .then((preferences) => {
        if (!abort.signal.aborted && active(scope)) setTimezone(preferences.timezone);
      })
      .catch(() => {
        if (!abort.signal.aborted && active(scope)) setTimezone(null);
      });
    return () => abort.abort();
  }, [view.accountIncarnation, view.epoch, view.checking]);
  const savedRunId = data?.run.run_id;
  useEffect(() => {
    if (!savedRunId || view.checking || !view.accountIncarnation) return;
    const scope = Object.freeze({ accountIncarnation: view.accountIncarnation, epoch: view.epoch });
    const abort = new AbortController();
    setEventError(false);
    void fetchRunEvents(savedRunId, scope, abort.signal)
      .then((events) => {
        if (abort.signal.aborted || !active(scope)) return;
        setEventHistory((previous) => {
          const merged = new Map(
            previous?.runId === savedRunId ? previous.events.map((e) => [e.event_id, e]) : [],
          );
          for (const e of events) merged.set(e.event_id, e);
          return { runId: savedRunId, events: [...merged.values()] };
        });
        setTemporaryDismissals((previous) => {
          const deadlines = new Map(
            previous.filter((e) => Date.parse(e.expiresAt) > Date.now()).map((e) => [e.eventId, e]),
          );
          for (const e of events)
            if (
              e.scope === "until_tomorrow" &&
              e.expires_at &&
              Date.parse(e.expires_at) > Date.now()
            )
              deadlines.set(e.event_id, { eventId: e.event_id, expiresAt: e.expires_at });
          return [...deadlines.values()];
        });
        setClock(Date.now());
      })
      .catch(() => {
        if (!abort.signal.aborted && active(scope)) setEventError(true);
      });
    return () => abort.abort();
  }, [savedRunId, view.accountIncarnation, view.epoch, view.checking, eventRevision]);
  useEffect(() => {
    const expiry = temporaryDismissals
      .filter((e) => Date.parse(e.expiresAt) > clock)
      .map((e) => Date.parse(e.expiresAt))
      .sort((a, b) => a - b)[0];
    if (!expiry) return;
    const timer = setTimeout(
      () => {
        setClock(Date.now());
        void readRef.current();
      },
      Math.min(Math.max(0, expiry - Date.now() + 25), 2147483647),
    );
    return () => clearTimeout(timer);
  }, [temporaryDismissals, clock]);
  // Entitlement follows the server UTC boundary, including when the page stays open.
  useEffect(() => {
    if (!quota) return;
    const delay = Date.parse(quota.resets_at) - Date.now();
    if (delay <= 0) return;
    const timer = setTimeout(() => void readRef.current(), Math.min(delay + 100, 2147483647));
    return () => clearTimeout(timer);
  }, [quota]);
  function apply(next: RunSelection, force = false) {
    if (view.checking || !view.accountIncarnation || invalidated) return;
    const scope = originatingScope;
    if (!scope || !active(scope)) return;
    if (
      (force && pending.current) ||
      (pending.current?.request.force_refresh && (busy || needsRecovery))
    )
      return;
    choose(next);
    const op = runOperation(next, scope, `action:${crypto.randomUUID()}`, force);
    void generate(op, scope);
  }
  function useCurrentProfile() {
    if (!originatingScope || !active(originatingScope)) return;
    historicalRef.current = undefined;
    setHistorical(undefined);
    window.history.replaceState({}, "", "/decision-report");
    apply(selected.current);
  }
  function retry() {
    const op = pending.current;
    if (op) void generate(op, op.scope);
    else if (originatingScope) void read(originatingScope);
  }
  function onInputsChanged() {
    // Successful child work may outlive its card, but never this report owner.
    if (mounted.current && originatingScope) void read(originatingScope);
  }
  function onDismiss(impressionId: string, dismissalScope: DismissalScope, receipt: EventReceipt) {
    if (!originatingScope || !active(originatingScope) || !data) return;
    const item = data.run.items.find((i) => i.impression_id === impressionId);
    if (!item) return;
    const event: RunEvent = {
      ...receipt,
      run_id: data.run.run_id,
      impression_id: impressionId,
      app_id: item.app_id,
      kind: "dismissed",
      source: "client_interaction",
      scope: dismissalScope,
      reason: null,
      note: null,
    };
    focusPromoted.current = true;
    setEventHistory((previous) => ({
      runId: data.run.run_id,
      events: [
        ...(previous?.runId === data.run.run_id ? previous.events : []).filter(
          (e) => e.event_id !== event.event_id,
        ),
        event,
      ],
    }));
    setClock(Date.now());
    if (dismissalScope === "until_tomorrow" && receipt.expires_at) {
      const expiresAt = receipt.expires_at;
      setTemporaryDismissals((previous) => [
        ...previous.filter(
          (e) => e.eventId !== receipt.event_id && Date.parse(e.expiresAt) > Date.now(),
        ),
        { eventId: receipt.event_id, expiresAt },
      ]);
      onInputsChanged();
    }
  }
  const events = eventHistory?.runId === data?.run.run_id ? (eventHistory?.events ?? []) : [];
  const visibleRun = data ? projectRun(data.run, events, clock) : null;
  const promotedId = visibleRun?.lead?.impression_id;
  useEffect(() => {
    if (!focusPromoted.current || view.checking || !view.accountIncarnation) return;
    const heading = promotedId
      ? document.querySelector<HTMLElement>(`[data-impression-id="${promotedId}"] h3`)
      : document.getElementById("suggested-next-heading");
    if (heading) {
      heading.focus();
      focusPromoted.current = false;
    }
  }, [promotedId, events.length, view.checking, view.accountIncarnation]);
  const disabled = view.checking || !view.accountIncarnation || invalidated;
  if (disabled)
    return <p role="status">Checking your current account before showing saved suggestions…</p>;
  const stale = data && !data.freshness.matches_current_inputs;
  const waitingForRefresh = !!pending.current?.request.force_refresh && (busy || needsRecovery);
  return (
    <>
      <header className="space-y-3">
        <p className="text-xs uppercase tracking-widest text-indigo-400">
          Hyperion · Help me choose
        </p>
        <h1 className="text-3xl font-bold text-white">
          Choose from your Steam history and preferences
        </h1>
        <p className="text-sm text-slate-400">
          A suggested next game, with alternatives and the evidence behind them.
        </p>
      </header>
      {historical && (
        <div className="rounded-xl border border-indigo-500/30 p-4">
          <p>
            You are viewing a saved report. Its original choices, context and evidence stay as
            issued. Dismissals hide items in this view.
          </p>
          <button
            type="button"
            onClick={useCurrentProfile}
            disabled={busy}
            className="mt-2 underline"
          >
            Use current profile
          </button>
        </div>
      )}
      <label className="w-fit space-y-2 text-sm">
        Choose from
        <select
          className="block rounded bg-slate-900 p-2"
          value={selection.scope}
          disabled={!!historical || waitingForRefresh}
          onChange={(e) =>
            apply({ ...selected.current, scope: e.target.value as RunSelection["scope"] })
          }
        >
          {Object.entries(scopeLabels).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <DecisionContextControls
        context={selection.context}
        onApply={(context) => apply({ ...selected.current, context })}
        disabled={!!historical || waitingForRefresh}
      />
      <DecisionOptions
        mode={selection.mode}
        onModeChange={(mode) => apply({ ...selected.current, mode })}
        disabled={!!historical || waitingForRefresh}
      />
      <div className="flex flex-wrap items-center gap-4">
        {!historical && (
          <button
            type="button"
            disabled={busy || !!pending.current}
            onClick={() => apply(selected.current, true)}
            className="rounded-full bg-indigo-600 px-5 py-2 text-sm disabled:opacity-50"
          >
            Refresh suggestions
          </button>
        )}
        {quota && (
          <p className="text-sm text-slate-400">
            {quota.remaining} {quota.remaining === 1 ? "refresh" : "refreshes"} remaining of{" "}
            {quota.limit}. Resets at{" "}
            {new Date(quota.resets_at).toISOString().replace("T", " ").replace(".000Z", " UTC")}.
          </p>
        )}
      </div>
      <p className="text-xs text-slate-400">
        Viewing saved reports and applying corrections or context is free. Only a successful
        explicit refresh uses a refresh.
      </p>
      {busy && (
        <p role="status">
          {data
            ? "Updating suggestions… Your previous report remains below."
            : "Loading your saved suggestions…"}
        </p>
      )}
      {stale && (
        <div className="rounded-xl border border-amber-500/30 p-4 text-sm text-amber-200">
          <p>
            This report uses earlier inputs:{" "}
            {data.freshness.stale_reasons.map((reason) => freshnessLabels[reason]).join(", ")}.
          </p>
          {historical ? (
            <p>Use current profile when you want new suggestions.</p>
          ) : (
            <p>
              {busy
                ? "Updating from your current inputs…"
                : "Your previous suggestions remain visible. Retry if an update failed."}
            </p>
          )}
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="space-y-2 rounded-xl border border-rose-500/30 p-4 text-sm text-rose-200"
        >
          <p>
            {error instanceof ApiError && error.noEligible
              ? error.noEligible.reason
              : error instanceof ApiError
                ? error.message
                : "Could not load suggestions. Check your connection and retry."}
          </p>
          {error instanceof ApiError && error.retryAfterSeconds !== undefined && (
            <p>Try again after {error.retryAfterSeconds} seconds.</p>
          )}
          {error instanceof ApiError && error.status === 401 ? (
            <Link href="/">Reconnect Steam</Link>
          ) : (
            <button type="button" onClick={retry} disabled={busy} className="underline">
              Retry
            </button>
          )}
          {error instanceof ApiError && error.noEligible?.suggested_scope && (
            <button
              type="button"
              className="ml-4 underline"
              onClick={() =>
                apply({ ...selected.current, scope: error.noEligible!.suggested_scope! })
              }
            >
              Try {scopeLabels[error.noEligible.suggested_scope]}
            </button>
          )}
          <a href="/dna" className="ml-4 underline">
            Review profile and sync Steam
          </a>
        </div>
      )}
      {data && selectionKey(data.run) !== selectionKey(selection) && (
        <p role="status" className="text-sm text-amber-200">
          Showing your previous report for {scopeLabels[data.run.scope]}. The requested selection
          has not replaced it.
        </p>
      )}
      {!data && error instanceof ApiError && error.noEligible && <p>No supported lead yet.</p>}
      {eventError && (
        <p className="text-sm text-amber-200">
          Could not restore feedback history. Saved suggestions may include a dismissed game.{" "}
          <button type="button" onClick={() => reloadEvents((v) => v + 1)}>
            Retry feedback history
          </button>
        </p>
      )}
      {temporaryDismissals
        .filter((e) => Date.parse(e.expiresAt) > clock)
        .map((e) => (
          <p className="text-xs text-slate-400" key={e.eventId}>
            Temporary dismissal expires at {expiryLabel(e.expiresAt, timezone)}. The server uses
            midnight in your saved timezone, or UTC when it is unknown.
          </p>
        ))}
      {data && visibleRun && (
        <>
          {data.run.notes.length > 0 && (
            <div className="space-y-2 rounded-xl border border-amber-500/20 p-4 text-sm text-amber-200">
              <ul data-testid="notes-banner">
                {data.run.notes.map((note, index) => (
                  <li key={index}>{note}</li>
                ))}
              </ul>
              <a href="/dna" className="inline-block underline">
                Review source status and sync Steam
              </a>
            </div>
          )}
          <ContextAssessments
            key={data.run.run_id}
            assessments={data.run.context_assessments}
            onChangeContext={() => document.getElementById("decision-social")?.focus()}
          />
          <section className="space-y-4" aria-label="Suggested next">
            <h2
              id="suggested-next-heading"
              tabIndex={-1}
              className="text-xl font-semibold text-white"
            >
              Suggested next
            </h2>
            {visibleRun.lead ? (
              <DecisionCard
                key={visibleRun.lead.impression_id}
                item={visibleRun.lead}
                runId={data.run.run_id}
                scope={originatingScope!}
                events={events}
                onDismiss={onDismiss}
                onInputsChanged={onInputsChanged}
              />
            ) : (
              <p>
                No supported lead yet. Review your profile, sync Steam, or deliberately choose
                another scope.
              </p>
            )}
          </section>
          {visibleRun.alternatives.length > 0 && (
            <section className="space-y-4" aria-label="Alternatives">
              <h2 className="text-xl font-semibold text-white">Alternatives</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                {visibleRun.alternatives.slice(0, 2).map((item) => (
                  <DecisionCard
                    key={item.impression_id}
                    item={item}
                    runId={data.run.run_id}
                    scope={originatingScope!}
                    events={events}
                    onDismiss={onDismiss}
                    onInputsChanged={onInputsChanged}
                  />
                ))}
              </div>
            </section>
          )}
          <CandidateDetails
            run={visibleRun}
            renderItem={(item) => (
              <DecisionCard
                key={item.impression_id}
                item={item}
                runId={data.run.run_id}
                scope={originatingScope!}
                events={events}
                onDismiss={onDismiss}
                onInputsChanged={onInputsChanged}
              />
            )}
          />
          <RunProvenance run={data.run} historical={!!historical} />
        </>
      )}
    </>
  );
}
