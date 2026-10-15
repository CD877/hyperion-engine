"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { assertAccountScope, type AccountRequestScope } from "@/lib/api";
import { fetchSyncStatus, startSync, type SyncStage, type SyncStatus } from "@/lib/sync-api";
import { useAccountScope } from "./account-shell";
import { ActionableError } from "./actionable-error";
const active = (s: string) => s === "queued" || s === "running";
function freshness(stage: SyncStage): string {
  if (!stage.last_success_at) return "not yet available";
  const stale = Date.now() - Date.parse(stage.last_success_at) > 24 * 60 * 60 * 1000;
  return `${stale ? "stale" : "updated"} · ${new Date(stage.last_success_at).toUTCString()}`;
}
const errorCopy: Record<string, string> = {
  private_or_unavailable:
    "Some Steam data is unavailable. Game details may be private or temporarily unavailable. Check that your Steam game details and playtime are visible, then try again.",
  malformed_response: "Steam returned incomplete data. Please try sync again.",
  provider_rate_limited: "Steam is busy. Please wait before trying sync again.",
  provider_unavailable: "Steam is temporarily unavailable. Please try sync again later.",
  credentials_unavailable: "Steam sync is unavailable right now. Please try again later.",
  worker_lease_expired: "Sync was interrupted. You can try sync again.",
  profile_build_failed: "We could not update your profile. You can try sync again.",
};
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
export function SyncPanel({ onReady }: { onReady?: () => void }) {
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
  return (
    <section aria-labelledby="sync-title" className="space-y-4 rounded-xl border border-border p-6">
      <h2 id="sync-title" className="text-xl font-semibold">
        Your Steam library
      </h2>
      <div role="status" aria-live="polite" className="space-y-2">
        <p>
          {status
            ? `Sync: ${status.status.replace("never_synced", "not started")}`
            : "Loading sync status…"}
        </p>
        {status && (
          <>
            <p>
              Library: {freshness(status.stages.library)} �{" "}
              {status.stages.library.status.replaceAll("_", " ")}
            </p>
            <p>
              Achievements: {freshness(status.stages.achievements)} �{" "}
              {status.stages.achievements.status.replaceAll("_", " ")}
            </p>
            <p>Profile: {status.stages.profile.status.replaceAll("_", " ")}</p>
            {Object.entries(status.stages)
              .filter(([, stage]) => stage.status === "running")
              .map(([name, stage]) => (
                <p key={name}>
                  {name}: working
                  {stage.total_count > 0
                    ? ` · ${stage.completed_count} of ${stage.total_count} checks completed`
                    : ""}
                </p>
              ))}
            {status.last_success_at && (
              <p>
                Last successful sync: {new Date(status.last_success_at).toUTCString()}. Saved data
                remains available.
              </p>
            )}
            {usable &&
              (status.freshness !== "fresh" ||
                status.status === "failed" ||
                status.status === "blocked") && (
                <p>Your saved profile is available; some evidence may be stale or incomplete.</p>
              )}
          </>
        )}
      </div>
      {stageErrors.map((code) => (
        <p key={code}>
          {Object.entries(status!.stages)
            .filter(([, stage]) => stage.error_code === code)
            .map(([name]) => (name === "recent" ? "recent games" : name))
            .join(", ")}
          : {errorCopy[code]}
        </p>
      ))}
      {stageErrors.includes("private_or_unavailable") && (
        <a
          href="https://steamcommunity.com/my/edit/settings"
          target="_blank"
          rel="noopener noreferrer"
          className="underline"
        >
          Steam privacy settings
        </a>
      )}
      {error && <ActionableError message={error} onRetry={() => setRevision((n) => n + 1)} />}
      <div className="flex flex-wrap gap-4">
        {!isActive && (
          <button
            type="button"
            disabled={busy || account.checking || !status}
            onClick={() => void sync()}
            className="rounded-full bg-indigo-600 px-5 py-2 text-white"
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
            <Link href="/dna" className="underline">
              Review my profile
            </Link>
            <Link href="/decision-report" className="underline">
              Help me choose
            </Link>
          </>
        )}
        {limited && (
          <Link href="/dna#preferences" className="underline">
            Continue with preferences
          </Link>
        )}
      </div>
      {limited && (
        <p>
          You can choose your interests and continue with limited data. Library membership may be
          unknown until a complete import.
        </p>
      )}
    </section>
  );
}
