"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { assertAccountScope, type AccountRequestScope } from "@/lib/api";
import { fetchSyncStatus, startSync, type SyncStage, type SyncStatus } from "@/lib/sync-api";
import { notifyConnectedHistoryChanged } from "@/lib/connected-history";
import { useAccountScope } from "./account-shell";
import { ActionableError } from "./actionable-error";
import { ConnectorCard, type ConnectorStatus } from "./connector-card";
import { formatWhen } from "./profile-evidence";
const active = (s: string) => s === "queued" || s === "running";
type StageName = keyof SyncStatus["stages"];
const stageOrder: readonly StageName[] = ["library", "recent", "achievements", "profile"];
const stageNames: Record<StageName, string> = {
  library: "Game library",
  recent: "Recent activity",
  achievements: "Achievements",
  profile: "Your profile",
};
function headline(status: SyncStatus): string {
  switch (status.status) {
    case "never_synced":
      return "Your library hasn't been synced yet";
    case "queued":
      return "Sync starting…";
    case "running":
      return "Syncing your Steam library…";
    case "succeeded":
      return status.freshness === "stale" ? "Synced, but now out of date" : "Up to date";
    case "partial":
      return "Partly updated";
    case "blocked":
      return "Couldn't read your Steam data";
    case "failed":
      return "Couldn't update";
    default:
      return "Sync status unavailable";
  }
}
function stageSummary(name: StageName, stage: SyncStage): string {
  const when = stage.last_success_at ? formatWhen(stage.last_success_at) : null;
  const last = when ? ` · last updated ${when}` : "";
  switch (stage.status) {
    case "running":
      if (name === "profile") return "Updating…";
      return stage.total_count > 0
        ? `Syncing… ${stage.completed_count} of ${stage.total_count} ${
            name === "achievements" ? "achievement checks" : "checks"
          }`
        : "Syncing…";
    case "partial":
      return `Partly updated${last}`;
    case "blocked":
      return `Couldn't read from Steam${last}`;
    case "failed":
      return `Couldn't update${last}`;
  }
  if (!when) return "Not synced yet";
  const stale = Date.now() - Date.parse(stage.last_success_at!) > 24 * 60 * 60 * 1000;
  return stale ? `Out of date · last updated ${when}` : `Up to date · ${when}`;
}
function connectorStatus(status: SyncStatus | null, failed: boolean): ConnectorStatus {
  if (failed) return { kind: "unavailable" };
  if (!status || status.status === "never_synced") return { kind: "loading" };
  if (active(status.status)) return { kind: "importing" };
  if (status.status === "succeeded")
    return status.freshness === "stale"
      ? { kind: "stale", at: status.last_success_at }
      : { kind: "up_to_date", at: status.last_success_at };
  if (status.status === "partial") return { kind: "partial" };
  return { kind: "attention" };
}
function stageList(names: StageName[]): string {
  const words = names.map((n, i) => (i === 0 ? stageNames[n] : stageNames[n].toLowerCase()));
  return words.length > 1 ? `${words.slice(0, -1).join(", ")} and ${words.at(-1)}` : words[0];
}
const errorCopy: Record<string, string> = {
  private_or_unavailable:
    "Some Steam data is private or temporarily unavailable. Check that your game details and playtime are public in Steam, then try again.",
  malformed_response: "Steam sent incomplete data. Please try sync again.",
  provider_rate_limited: "Steam is busy right now. Wait a few minutes, then try sync again.",
  provider_unavailable: "Steam is temporarily unavailable. Please try sync again later.",
  credentials_unavailable: "Steam sync is unavailable right now. Please try again later.",
  worker_lease_expired: "Sync was interrupted. You can try sync again.",
  profile_build_failed: "We couldn't update your profile. You can try sync again.",
};
const fallbackErrorCopy = "Something went wrong while updating from Steam. You can try sync again.";
const focusRing =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-950";
const linkClass = `rounded text-indigo-300 underline underline-offset-4 hover:text-indigo-200 ${focusRing}`;
function keepSuccess(previous: SyncStatus | null, next: SyncStatus): SyncStatus {
  if (!previous) return next;
  const stages = { ...next.stages };
  for (const key of Object.keys(stages) as (keyof typeof stages)[])
    stages[key] = {
      ...stages[key],
      last_success_at: stages[key].last_success_at ?? previous.stages[key].last_success_at,
    };
  return {
    ...next,
    stages,
    last_success_at: next.last_success_at ?? previous.last_success_at,
    profile_version: next.profile_version ?? previous.profile_version,
  };
}
// `context` only changes presentation: "profile" is the compact variant shown on
// the profile page, which already links to itself.
export function SyncPanel({
  onReady,
  context = "home",
}: {
  onReady?: () => void;
  context?: "home" | "profile";
}) {
  const account = useAccountScope();
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const starting = useRef(false);
  const readyVersion = useRef<string | null>(null);
  const readyCallback = useRef(onReady);
  readyCallback.current = onReady;
  const latest = useRef<SyncStatus | null>(null);
  useEffect(() => {
    latest.current = null;
    readyVersion.current = null;
    setStatus(null);
    setError(null);
  }, [account.accountIncarnation, account.epoch]);
  useEffect(() => {
    if (!account.accountIncarnation || account.checking) return;
    const scope: AccountRequestScope = {
      accountIncarnation: account.accountIncarnation,
      epoch: account.epoch,
    };
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | undefined;
    let began: number | null = null;
    async function load() {
      if (!alive || document.visibilityState === "hidden") return;
      controller?.abort();
      const ownController = new AbortController();
      controller = ownController;
      try {
        const next = await fetchSyncStatus(scope, ownController.signal);
        assertAccountScope(scope);
        if (!alive || ownController.signal.aborted) return;
        const merged = keepSuccess(latest.current, next);
        latest.current = merged;
        setStatus(merged);
        setError(null);
        if (
          next.profile_version &&
          next.stages.profile.status === "succeeded" &&
          next.profile_version !== readyVersion.current
        ) {
          readyVersion.current = next.profile_version;
          readyCallback.current?.();
          // A finished Steam sync adds data, so the profile stays visible while it refreshes.
          notifyConnectedHistoryChanged(scope, { quiet: true });
        }
        if (active(next.status)) {
          began ??= Date.now();
          timer = setTimeout(() => void load(), Date.now() - began < 60_000 ? 2000 : 5000);
        }
      } catch (failure) {
        if (!alive || ownController.signal.aborted) return;
        try {
          assertAccountScope(scope);
        } catch {
          return;
        }
        setError("We could not load sync status. Check your connection and try again.");
      }
    }
    function visibility() {
      clearTimeout(timer);
      controller?.abort();
      if (
        document.visibilityState !== "hidden" &&
        (!latest.current || active(latest.current.status))
      )
        void load();
    }
    void load();
    document.addEventListener("visibilitychange", visibility);
    return () => {
      alive = false;
      clearTimeout(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [account.accountIncarnation, account.epoch, account.checking, revision]);
  async function sync() {
    if (starting.current || account.checking || !account.accountIncarnation) return;
    const scope = { accountIncarnation: account.accountIncarnation, epoch: account.epoch };
    starting.current = true;
    setBusy(true);
    setError(null);
    const requestId = crypto.randomUUID();
    try {
      const accepted = await startSync(scope, requestId);
      assertAccountScope(scope);
      setStatus((old) =>
        old ? { ...old, status: accepted.status, job_id: accepted.job_id } : old,
      );
      setRevision((n) => n + 1);
    } catch {
      try {
        assertAccountScope(scope);
        setError("We could not start sync. Please try again.");
      } catch {
        /* Obsolete account intent is discarded. */
      }
    } finally {
      starting.current = false;
      setBusy(false);
    }
  }
  if (!account.accountIncarnation) return null;
  const isActive = status && active(status.status);
  const usable = Boolean(status?.profile_version);
  const stageErrors = status
    ? Array.from(
        new Set(
          Object.values(status.stages)
            .map((s) => s.error_code)
            .filter((v): v is NonNullable<typeof v> => v !== null),
        ),
      )
    : [];
  const limited =
    status &&
    !isActive &&
    (!usable ||
      status.status === "blocked" ||
      (status.stages.library.status === "succeeded" &&
        status.stages.library.last_success_at &&
        status.stages.library.total_count === 0));
  const statusBlock = (
    <div role="status" aria-live="polite" className="space-y-3">
      {context === "profile" && <p className="text-slate-300">Your library and playtime.</p>}
      <p className="font-medium text-slate-100">
        {status ? headline(status) : "Loading sync status…"}
      </p>
      {status && (
        <>
          {status.last_success_at && (
            <p className="text-sm text-slate-400">
              Last successful sync: {formatWhen(status.last_success_at)}.
            </p>
          )}
          {usable &&
            (status.freshness !== "fresh" ||
              status.status === "failed" ||
              status.status === "blocked") && (
              <p className="text-sm text-slate-300">
                Your saved profile is still available, but some of it may be out of date or
                incomplete.
              </p>
            )}
        </>
      )}
    </div>
  );
  const actions = (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
      {!isActive && (
        <button
          type="button"
          disabled={busy || account.checking || !status}
          onClick={() => void sync()}
          className={`rounded-full bg-indigo-600 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-50 ${focusRing}`}
        >
          {busy
            ? "Starting sync…"
            : status?.status === "never_synced"
              ? "Sync my library"
              : status?.status === "succeeded"
                ? "Sync my library again"
                : "Try sync again"}
        </button>
      )}
      {usable && (
        <>
          {context !== "profile" && (
            <Link href="/dna" className={`text-sm ${linkClass}`}>
              Review my profile
            </Link>
          )}
          <Link href="/decision-report" className={`text-sm ${linkClass}`}>
            Help me choose
          </Link>
        </>
      )}
      {limited && (
        <Link href="/dna#preferences" className={`text-sm ${linkClass}`}>
          Continue with preferences
        </Link>
      )}
    </div>
  );
  const notes = (
    <>
      {stageErrors.map((code) => (
        <p key={code} className="max-w-[70ch] text-sm text-amber-200">
          {stageList(stageOrder.filter((name) => status!.stages[name].error_code === code))}:{" "}
          {errorCopy[code] ?? fallbackErrorCopy}
        </p>
      ))}
      {stageErrors.includes("private_or_unavailable") && (
        <a
          href="https://steamcommunity.com/my/edit/settings"
          target="_blank"
          rel="noopener noreferrer"
          className={`inline-block text-sm ${linkClass}`}
        >
          Steam privacy settings
        </a>
      )}
      {error && <ActionableError message={error} onRetry={() => setRevision((n) => n + 1)} />}
    </>
  );
  const details = status && (
    <>
      {limited && (
        <p className="max-w-[70ch] text-sm text-slate-400">
          You can set your interests and continue with limited data. Until a full import finishes,
          Hyperion may not know which games you own.
        </p>
      )}
      {status && (
        <details className="text-xs text-slate-500">
          <summary className={`cursor-pointer rounded ${focusRing}`}>Advanced details</summary>
          <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-[max-content_1fr]">
            {stageOrder.map((name) => (
              <div key={name} className="contents">
                <dt className="text-slate-400">{stageNames[name]}</dt>
                <dd className="mb-2 text-slate-200 sm:mb-0">
                  {stageSummary(name, status.stages[name])}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 break-all">
            Status: {status.status} ·{" "}
            {stageOrder
              .map((name) => {
                const stage = status.stages[name];
                return `${name}: ${stage.status}${stage.error_code ? ` (${stage.error_code})` : ""}`;
              })
              .join(" · ")}{" "}
            · Profile version: {status.profile_version ?? "none"}
          </p>
        </details>
      )}
    </>
  );
  if (context === "profile")
    return (
      <ConnectorCard
        id="steam"
        tone="steam"
        title="Steam"
        status={connectorStatus(status, Boolean(error))}
        body={statusBlock}
        action={actions}
      >
        <div className="mt-4 space-y-4">
          {notes}
          {details}
        </div>
      </ConnectorCard>
    );
  return (
    <section
      aria-labelledby="sync-title"
      className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:p-6"
    >
      <h2 id="sync-title" className="text-xl font-semibold text-slate-100">
        Your Steam library
      </h2>
      {statusBlock}
      {notes}
      {actions}
      {details}
    </section>
  );
}
