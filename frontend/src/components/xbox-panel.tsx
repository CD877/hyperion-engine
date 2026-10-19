"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, assertAccountScope, jsonRequest, type AccountRequestScope } from "@/lib/api";
import { notifyConnectedHistoryChanged } from "@/lib/connected-history";
import { navigateTo } from "@/lib/navigation";
import { useAccountScope } from "./account-shell";

type Feed = {
  kind: string;
  status: string;
  error_code: string | null;
  last_success_at: string | null;
  next_attempt_at: string;
};
type Title = {
  source_key: string;
  title_id?: string;
  name?: string | null;
  platform?: string | null;
  minutes_played: number | null;
  last_unlock?: string | null;
  earned_achievements?: number | null;
  current_gamerscore?: number | null;
  max_gamerscore?: number | null;
};
type Achievement = {
  source_key: string;
  name?: string | null;
  description?: string | null;
  title_name?: string | null;
  gamerscore?: number | null;
  time_unlocked?: string | null;
  time_unlocked_quarantine?: string | null;
};
type Status = {
  connected: boolean;
  configured: boolean;
  online_id: string | null;
  counts: Record<string, number>;
  streams: Feed[];
  titles: Title[];
  recent_achievements?: Achievement[];
};

const MICROSOFT_SIGN_IN = "https://login.live.com";
const messages: Record<string, string> = {
  connector_not_configured:
    "Xbox linking needs its Microsoft app registration and server encryption key configured.",
  reauth_required: "Your Xbox sign-in needs renewing. Connect again.",
  session_required: "Your Hyperion session ended during sign-in. Sign in and connect again.",
  xbox_profile_required:
    "That Microsoft account has no Xbox profile. Sign in with the account you play on.",
  xbox_adult_account_required:
    "Xbox child accounts cannot be connected. Use an adult Microsoft account.",
  xbox_profile_unavailable: "Xbox would not authorise this account for Hyperion.",
  private_or_unavailable:
    "Xbox could not provide this data. Check your Xbox privacy settings and try again.",
  provider_rate_limited: "Xbox is limiting requests. Hyperion will retry after a pause.",
  provider_unavailable: "Xbox is temporarily unavailable. Try again shortly.",
  malformed_response:
    "Hyperion could not read Xbox’s response. The connection or update did not complete. Please try again.",
  different_xbox_account:
    "This is a different Xbox account. Disconnect the current one before switching.",
  connection_busy: "A sync is finishing. Please wait a moment, then connect again.",
  connection_changed: "The sign-in could not be matched to this session. Please try again.",
  account_context_changed: "Your account changed. Please try again from the current page.",
};
const names: Record<string, string> = {
  queued: "Waiting to sync",
  running: "Importing…",
  succeeded: "Up to date",
  partial: "Partly imported",
  blocked: "Needs attention",
  failed: "Could not update",
};
const button =
  "rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-100 hover:bg-slate-800 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-green-400";
function date(value?: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return "Unavailable";
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
function hours(minutes: number | null | undefined) {
  if (minutes == null) return "Unavailable";
  return `${(minutes / 60).toLocaleString(undefined, { maximumFractionDigits: 1 })} h`;
}
// The callback lands on this page with ?xbox=connected or ?xbox_error=<code>; read it once.
function takeSignInOutcome(): string | null {
  const params = new URLSearchParams(window.location.search);
  const error = params.get("xbox_error");
  if (!params.has("xbox") && error === null) return null;
  params.delete("xbox");
  params.delete("xbox_error");
  const query = params.toString();
  window.history.replaceState(
    window.history.state,
    "",
    `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`,
  );
  return error === null ? null : (messages[error] ?? messages.connection_changed);
}

export function XboxPanel() {
  const account = useAccountScope();
  if (account.checking || !account.accountIncarnation) return null;
  return (
    <Connection
      key={`${account.accountIncarnation}:${account.epoch}`}
      scope={{ accountIncarnation: account.accountIncarnation, epoch: account.epoch }}
    />
  );
}

function Connection({ scope: initialScope }: { scope: AccountRequestScope }) {
  const scope = useRef(initialScope).current;
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const previousData = useRef<string | null>(null);
  const statusRead = useRef(0);
  const [revision, setRevision] = useState(0);
  const alive = useRef(true);
  const starting = useRef(false);
  useEffect(() => {
    alive.current = true;
    const outcome = takeSignInOutcome();
    if (outcome) setError(outcome);
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    let controller: AbortController;
    async function load() {
      if (!active || document.visibilityState === "hidden") return;
      controller?.abort();
      const ownController = new AbortController();
      const ownRead = ++statusRead.current;
      controller = ownController;
      try {
        const result = await jsonRequest<Status>(
          "/connections/xbox",
          { signal: ownController.signal },
          scope,
        );
        assertAccountScope(scope);
        if (!active || ownController.signal.aborted || ownRead !== statusRead.current) return;
        setStatus(result);
        setLoadError(false);
        const fingerprint = JSON.stringify([
          result.connected,
          result.counts,
          result.streams.map((feed) => [feed.kind, feed.status, feed.last_success_at]),
        ]);
        if (previousData.current !== null && previousData.current !== fingerprint)
          notifyConnectedHistoryChanged(scope);
        previousData.current = fingerprint;
        const syncing = result.streams.some((s) => ["queued", "running"].includes(s.status));
        if (active) timer = setTimeout(load, syncing ? 3000 : 30000);
      } catch {
        if (!active || ownController.signal.aborted || ownRead !== statusRead.current) return;
        try {
          assertAccountScope(scope);
          setLoadError(true);
        } catch {
          /* Obsolete account. */
        }
      }
    }
    function visible() {
      clearTimeout(timer);
      controller?.abort();
      void load();
    }
    void load();
    document.addEventListener("visibilitychange", visible);
    return () => {
      active = false;
      clearTimeout(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", visible);
    };
  }, [scope, revision]); // The parent remounts this component when the account changes.

  async function mutate(action: "connect" | "sync" | "disconnect") {
    if (starting.current) return;
    starting.current = true;
    setBusy(true);
    setError(null);
    try {
      const result = await jsonRequest<{ authorize_url?: string } | undefined>(
        "/connections/xbox" + (action === "sync" ? "/sync" : ""),
        {
          method: action === "disconnect" ? "DELETE" : "POST",
          headers: { "Content-Type": "application/json" },
        },
        scope,
      );
      assertAccountScope(scope);
      if (!alive.current) return;
      if (action === "connect") {
        // Only ever leave for Microsoft's sign-in page, whatever the response says.
        const target = result?.authorize_url;
        let allowed = false;
        try {
          allowed = typeof target === "string" && new URL(target).origin === MICROSOFT_SIGN_IN;
        } catch {
          allowed = false;
        }
        if (!allowed || typeof target !== "string") {
          setError("Could not start Xbox sign-in. Please try again.");
          return;
        }
        navigateTo(target);
        return;
      }
      ++statusRead.current;
      if (action === "disconnect") setStatus(null);
      notifyConnectedHistoryChanged(scope);
      setRevision((n) => n + 1);
    } catch (failure) {
      if (!alive.current) return;
      try {
        assertAccountScope(scope);
      } catch {
        return;
      }
      setError(
        failure instanceof ApiError && failure.code && messages[failure.code]
          ? messages[failure.code]
          : "Could not update the connection. Please try again.",
      );
    } finally {
      starting.current = false;
      if (alive.current) setBusy(false);
    }
  }

  const syncing = status?.streams.some((s) => ["queued", "running"].includes(s.status)) ?? false;
  const withheld = status?.counts.quarantined_unlocks ?? 0;
  return (
    <section
      id="xbox"
      aria-labelledby="xbox-title"
      className="rounded-2xl border border-green-400/25 bg-green-950/15 p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="xbox-title" className="mt-1 text-xl font-semibold text-slate-100">
            Xbox
          </h2>
        </div>
        {status?.connected && (
          <span className="rounded-full bg-green-400/10 px-3 py-1 text-sm text-green-200">
            {status.online_id}
          </span>
        )}
      </div>
      <p className="mt-3 text-sm leading-relaxed text-slate-300">
        {status?.connected
          ? "Your Xbox game history and achievements help shape your profile and suggestions. Updates run daily."
          : "Connect your Xbox game history and achievements to improve your suggestions."}
      </p>
      {error && (
        <p role="alert" className="mt-3 text-sm text-amber-200">
          {error}
        </p>
      )}
      {loadError && (
        <div role="alert" className="mt-3 space-y-2 text-sm text-amber-200">
          <p>Could not load Xbox status. Please try again.</p>
          <button className={button} onClick={() => setRevision((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}
      {!status && !loadError && (
        <p role="status" className="mt-4 text-sm text-slate-400">
          Loading Xbox connection…
        </p>
      )}
      {status && !status.configured && (
        <p className="mt-4 text-sm text-amber-200">{messages.connector_not_configured}</p>
      )}
      {status?.configured && !status.connected && (
        <div className="mt-5 space-y-3">
          <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-300">
            <li>Press Connect Xbox. You will be sent to Microsoft’s sign-in page.</li>
            <li>Sign in with the Microsoft account you play on and allow Hyperion to read it.</li>
            <li>You will return here and the import starts automatically.</li>
          </ol>
          <p className="text-xs leading-relaxed text-slate-400">
            Hyperion never sees your Microsoft password. It stores only an encrypted, renewable Xbox
            credential and derives short-lived access on demand. Microsoft may ask you to sign in
            again later.
          </p>
          <button className={button} disabled={busy} onClick={() => void mutate("connect")}>
            {busy ? "Starting sign-in…" : "Connect Xbox"}
          </button>
        </div>
      )}
      {status?.connected && (
        <>
          <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-200">
            {status.counts.title !== undefined && (
              <p>
                {status.counts.title.toLocaleString()}{" "}
                {status.counts.title === 1 ? "game" : "games"} in your Xbox history
              </p>
            )}
            {status.counts.unlocked !== undefined && (
              <p>
                {status.counts.unlocked.toLocaleString()}{" "}
                {status.counts.unlocked === 1 ? "achievement" : "achievements"} unlocked
              </p>
            )}
          </div>
          <div aria-live="polite" className="mt-4 space-y-3 text-sm">
            {status.streams.map((feed) => (
              <div key={feed.kind}>
                <p className="text-slate-200">
                  {feed.kind === "titles" ? "Game history & playtime" : "Achievements"}:{" "}
                  {names[feed.status] ?? "Checking…"}
                </p>
                {feed.last_success_at && (
                  <p className="text-xs text-slate-400">
                    Last complete update: {date(feed.last_success_at)}
                  </p>
                )}
                {feed.error_code && (
                  <p role="alert" className="text-sm text-amber-200">
                    {messages[feed.error_code] ?? "Some data could not be updated."}
                  </p>
                )}
              </div>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              className={button}
              disabled={busy || syncing}
              onClick={() => void mutate("sync")}
            >
              {syncing ? "Updating…" : "Sync now"}
            </button>
          </div>
          {status.titles.length > 0 && (
            <details className="mt-5">
              <summary className="cursor-pointer text-sm font-medium text-slate-100">
                Recently played games
              </summary>
              <div className="mt-2 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs text-slate-400">
                    <tr>
                      <th className="py-2">Game</th>
                      <th className="px-2">Reported time</th>
                      <th className="px-2">Last unlock</th>
                    </tr>
                  </thead>
                  <tbody>
                    {status.titles.map((title) => (
                      <tr
                        key={title.source_key}
                        className="border-t border-slate-800 text-slate-300"
                      >
                        <td className="py-3">
                          {title.name ?? title.source_key}
                          {title.platform && (
                            <span className="block text-xs text-slate-400">{title.platform}</span>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-2">{hours(title.minutes_played)}</td>
                        <td className="whitespace-nowrap px-2">{date(title.last_unlock)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
          {!!status.recent_achievements?.length && (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm font-medium text-slate-100">
                Latest achievements
              </summary>
              <ul className="mt-2 divide-y divide-slate-800">
                {status.recent_achievements.map((achievement) => (
                  <li key={achievement.source_key} className="py-3 text-sm">
                    <p className="font-medium text-slate-200">
                      {achievement.name ?? "Achievement details importing…"}{" "}
                      {achievement.gamerscore != null && (
                        <span className="text-xs text-green-200">{achievement.gamerscore} G</span>
                      )}
                    </p>
                    {achievement.title_name && (
                      <p className="text-slate-400">{achievement.title_name}</p>
                    )}
                    <p className="text-xs text-slate-500">
                      {achievement.time_unlocked_quarantine
                        ? "Unlock time withheld: Xbox reported an impossible date."
                        : date(achievement.time_unlocked)}
                    </p>
                  </li>
                ))}
              </ul>
            </details>
          )}
          <details className="mt-5 border-t border-slate-800 pt-4 text-sm text-slate-400">
            <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-green-400">
              Advanced details
            </summary>
            <div className="mt-3 space-y-3">
              {status.counts.achievement !== undefined && (
                <p>
                  {status.counts.achievement} achievement records imported across{" "}
                  {status.counts.title ?? 0} games.
                </p>
              )}
              {withheld > 0 && (
                <p>
                  {withheld} unlock {withheld === 1 ? "time was" : "times were"} withheld because
                  Xbox reported an impossible date. The unlock still counts; only its timing is left
                  out of your play-rhythm profile.
                </p>
              )}
              <p>
                Playtime comes from Xbox’s MinutesPlayed statistic and is missing for many titles; a
                missing value is shown as unavailable, never as zero. Achievement dates are unlock
                events, not play sessions. Played history does not confirm current access.
              </p>
              <p>
                Catalog matching for Xbox titles arrives with the shared game-identity layer; until
                then this history is shown but not yet used for suggestions.
              </p>
            </div>
          </details>
          <details className="mt-4 border-t border-slate-800 pt-4 text-sm text-slate-400">
            <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-green-400">
              Manage connection
            </summary>
            <div className="mt-3 space-y-4">
              <button className={button} disabled={busy} onClick={() => void mutate("connect")}>
                Renew connection
              </button>
              <div className="space-y-2 border-t border-slate-800 pt-4">
                <p>
                  Disconnecting removes imported Xbox data from future suggestions. Previously saved
                  reports remain as historical records.
                </p>
                <button
                  className={`${button} border-rose-500/40 text-rose-200`}
                  disabled={busy}
                  onClick={() => void mutate("disconnect")}
                >
                  Disconnect &amp; remove imported Xbox data
                </button>
              </div>
            </div>
          </details>
        </>
      )}
    </section>
  );
}
