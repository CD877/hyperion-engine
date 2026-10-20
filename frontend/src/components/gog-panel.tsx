"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, assertAccountScope, jsonRequest, type AccountRequestScope } from "@/lib/api";
import { notifyConnectedHistoryChanged, notifyConnectorCompleted } from "@/lib/connected-history";
import { useAccountScope } from "./account-shell";
import { ConnectorCard, type ConnectorStatus, rewardLine } from "./connector-card";

type Feed = {
  kind: string;
  status: string;
  error_code: string | null;
  last_success_at: string | null;
  next_attempt_at: string;
};
type Game = {
  source_key: string;
  game_id?: string;
  title?: string | null;
  url?: string | null;
  achievement_support?: boolean | null;
  playtime_minutes: number | null;
  last_session?: string | null;
  last_session_quarantine?: string | null;
};
type Achievement = {
  source_key: string;
  name?: string | null;
  description?: string | null;
  game_title?: string | null;
  rarity_percent?: number | null;
  unlock_time?: string | null;
  unlock_time_quarantine?: string | null;
};
type Status = {
  connected: boolean;
  configured: boolean;
  online_id: string | null;
  counts: Record<string, number>;
  streams: Feed[];
  games: Game[];
  recent_achievements?: Achievement[];
};

// Same pattern as the server: the username becomes a URL path segment, nothing else.
const USERNAME = /^[A-Za-z0-9][A-Za-z0-9_.-]{2,63}$/;
const messages: Record<string, string> = {
  invalid_username: "Enter your GOG username as it appears in your profile address (gog.com/u/…).",
  private_profile:
    "This GOG profile is not public. On gog.com open Privacy & settings and set your profile visibility to public, then connect again.",
  profile_not_found: "No GOG profile has that username. Check the spelling and try again.",
  not_connected: "Connect a GOG profile first.",
  private_or_unavailable:
    "GOG could not provide this data. Check that your profile and games are public and try again.",
  provider_rate_limited: "GOG is limiting requests. Hyperion will retry after a pause.",
  provider_unavailable: "GOG is temporarily unavailable. Try again shortly.",
  malformed_response:
    "Hyperion could not read GOG’s page. The connection or update did not complete. Please try again.",
  different_gog_account:
    "This is a different GOG profile. Disconnect the current one before switching.",
  connection_busy: "A sync is finishing. Please wait a moment, then connect again.",
  connection_changed: "The connection changed. Refresh this page before trying again.",
  account_context_changed: "Your account changed. Please try again from the current page.",
};
const feedMessages: Record<string, string> = {
  ...messages,
  private_profile:
    "Your GOG profile is no longer public, so updates stopped. Make it public on gog.com, then press Sync now.",
};
const feedNames: Record<string, string> = {
  games: "Games & playtime",
  achievements: "Achievements",
};
const feedStates: Record<string, string> = {
  queued: "Waiting to sync",
  running: "Importing…",
  succeeded: "Up to date",
  partial: "Partly imported",
  blocked: "Needs attention",
  failed: "Could not update",
};
const button =
  "rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-100 hover:bg-slate-800 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-purple-400";
const busyFeed = (feed: Feed) => feed.status === "queued" || feed.status === "running";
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
function connectorStatus(status: Status | null, failed: boolean): ConnectorStatus {
  if (failed) return { kind: "unavailable" };
  if (!status) return { kind: "loading" };
  if (!status.connected) return { kind: "not_connected" };
  if (status.streams.some(busyFeed)) return { kind: "importing" };
  if (status.streams.some((s) => s.status === "blocked" || s.status === "failed"))
    return { kind: "attention" };
  if (status.streams.some((s) => s.status === "partial")) return { kind: "partial" };
  const at = status.streams
    .map((s) => s.last_success_at)
    .filter((v): v is string => Boolean(v))
    .sort()
    .at(-1);
  return { kind: "up_to_date", at };
}
const tally = (status: Status) => ({
  games: status.counts.game ?? 0,
  unlocks: status.counts.unlocked ?? 0,
});

export function GogPanel() {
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
  const [username, setUsername] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [reward, setReward] = useState<string | null>(null);
  const previousData = useRef<string | null>(null);
  const importing = useRef(false);
  const baseline = useRef<{ games: number; unlocks: number } | null>(null);
  const statusRead = useRef(0);
  const [revision, setRevision] = useState(0);
  const [renew, setRenew] = useState(false);
  const alive = useRef(true);
  const starting = useRef(false);
  useEffect(() => {
    alive.current = true;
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
          "/connections/gog",
          { signal: ownController.signal },
          scope,
        );
        assertAccountScope(scope);
        if (!active || ownController.signal.aborted || ownRead !== statusRead.current) return;
        setStatus(result);
        setLoadError(false);
        const syncing = result.streams.some(busyFeed);
        // Counts grow on every poll during an import; refresh the profile once it settles.
        if (syncing) importing.current = true;
        else {
          const fingerprint = JSON.stringify([
            result.connected,
            result.counts,
            result.streams.map((feed) => [feed.kind, feed.status, feed.last_success_at]),
          ]);
          if (
            importing.current ||
            (previousData.current !== null && previousData.current !== fingerprint)
          )
            notifyConnectedHistoryChanged(scope, {
              quiet: result.connected && importing.current,
            });
          importing.current = false;
          previousData.current = fingerprint;
        }
        // Reward rule: counts at the first active poll, then the delta once it settles.
        if (syncing) {
          baseline.current ??= tally(result);
          setReward(null);
        } else if (baseline.current) {
          const now = tally(result);
          const delta = {
            games: Math.max(0, now.games - baseline.current.games),
            unlocks: Math.max(0, now.unlocks - baseline.current.unlocks),
          };
          baseline.current = null;
          const line = rewardLine(delta, "game", "achievement");
          if (line) {
            setReward(`${line} imported from GOG.`);
            notifyConnectorCompleted(scope, { platform: "gog", ...delta });
          }
        }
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
    const body = action === "connect" ? JSON.stringify({ username: username.trim() }) : undefined;
    if (action === "connect") setUsername("");
    try {
      await jsonRequest(
        "/connections/gog" + (action === "sync" ? "/sync" : ""),
        {
          method: action === "disconnect" ? "DELETE" : "POST",
          headers: { "Content-Type": "application/json" },
          body,
        },
        scope,
      );
      assertAccountScope(scope);
      if (alive.current) {
        ++statusRead.current;
        setRenew(false);
        setReward(null);
        baseline.current = null;
        if (action === "disconnect") setStatus(null);
        // Connect and sync only add data; a disconnect must clear the profile at once.
        notifyConnectedHistoryChanged(scope, { quiet: action !== "disconnect" });
        setRevision((n) => n + 1);
      }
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

  const syncing = status?.streams.some(busyFeed) ?? false;
  const feedError = status?.streams.find((s) => s.error_code)?.error_code ?? null;
  const withheld = status?.counts.quarantined_unlocks ?? 0;
  const showForm = Boolean(status?.configured && (!status?.connected || renew));
  const alert = error ? (
    error
  ) : loadError ? (
    <>
      Could not load GOG status. Please try again.{" "}
      <button className={button} onClick={() => setRevision((n) => n + 1)}>
        Try again
      </button>
    </>
  ) : feedError ? (
    (feedMessages[feedError] ?? "Some data could not be updated.")
  ) : null;
  const action =
    status?.connected && !showForm ? (
      <button className={button} disabled={busy || syncing} onClick={() => void mutate("sync")}>
        {syncing ? "Updating…" : "Sync now"}
      </button>
    ) : null;
  return (
    <ConnectorCard
      id="gog"
      tone="gog"
      title="GOG"
      identity={status?.connected ? status.online_id : null}
      status={connectorStatus(status, loadError)}
      body={
        status?.connected
          ? "Your GOG games, playtime and achievements are imported from your public profile. Updates run daily."
          : "Adds the games, playtime and achievements on your public GOG profile. No password, no sign-in."
      }
      alert={alert}
      reward={reward ? { text: reward } : null}
      action={action}
    >
      {showForm && (
        <form
          className="mt-5 space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void mutate("connect");
          }}
        >
          <div className="space-y-2 text-sm text-slate-300">
            <label htmlFor="gog-username" className="block font-medium text-slate-200">
              GOG username
            </label>
            <input
              id="gog-username"
              type="text"
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              maxLength={64}
              disabled={busy}
              className="w-full rounded-lg border border-slate-600 bg-slate-950 px-3 py-2 text-slate-100 focus:border-purple-400 focus:outline-none"
            />
            <span className="block text-xs leading-relaxed text-slate-400">
              The name in your profile address, gog.com/u/<em>username</em>. Your profile must be
              public (gog.com → Privacy &amp; settings → Profile visibility). Hyperion reads only
              the public pages, one at a time, and stores no credential.
            </span>
          </div>
          <button className={button} disabled={busy || !USERNAME.test(username.trim())}>
            {busy ? "Connecting…" : "Connect GOG"}
          </button>
        </form>
      )}
      {status?.connected && (
        <>
          <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-200">
            {status.counts.game !== undefined && (
              <p>
                {status.counts.game.toLocaleString()} {status.counts.game === 1 ? "game" : "games"}{" "}
                on your GOG profile
              </p>
            )}
            {status.counts.unlocked !== undefined && (
              <p>
                {status.counts.unlocked.toLocaleString()}{" "}
                {status.counts.unlocked === 1 ? "achievement" : "achievements"} unlocked
              </p>
            )}
          </div>
          {status.games.length > 0 && (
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
                      <th className="px-2">Last played</th>
                    </tr>
                  </thead>
                  <tbody>
                    {status.games.map((game) => (
                      <tr
                        key={game.source_key}
                        className="border-t border-slate-800 text-slate-300"
                      >
                        <td className="py-3">{game.title ?? game.source_key}</td>
                        <td className="whitespace-nowrap px-2">{hours(game.playtime_minutes)}</td>
                        <td className="whitespace-nowrap px-2">{date(game.last_session)}</td>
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
                      {achievement.rarity_percent != null && (
                        <span className="text-xs text-purple-200">
                          {achievement.rarity_percent.toLocaleString(undefined, {
                            maximumFractionDigits: 1,
                          })}
                          % of players
                        </span>
                      )}
                    </p>
                    {achievement.game_title && (
                      <p className="text-slate-400">{achievement.game_title}</p>
                    )}
                    <p className="text-xs text-slate-500">
                      {achievement.unlock_time_quarantine
                        ? "Unlock time withheld: GOG reported an impossible date."
                        : date(achievement.unlock_time)}
                    </p>
                  </li>
                ))}
              </ul>
            </details>
          )}
          <details className="mt-5 border-t border-slate-800 pt-4 text-sm text-slate-400">
            <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-purple-400">
              Advanced details
            </summary>
            <div className="mt-3 space-y-3">
              <div aria-live="polite" className="space-y-2">
                {status.streams.map((feed) => (
                  <p key={feed.kind} className="text-slate-300">
                    {feedNames[feed.kind] ?? feed.kind}: {feedStates[feed.status] ?? "Checking…"}
                    {feed.last_success_at && (
                      <span className="block text-xs text-slate-500">
                        Last complete update: {date(feed.last_success_at)}
                      </span>
                    )}
                  </p>
                ))}
              </div>
              {status.counts.achievement !== undefined && (
                <p>
                  {status.counts.achievement} achievement records imported across{" "}
                  {status.counts.game ?? 0} games.
                </p>
              )}
              {withheld > 0 && (
                <p>
                  {withheld} unlock {withheld === 1 ? "time was" : "times were"} withheld because
                  GOG reported an impossible date. The unlock still counts; only its timing is left
                  out of your play-rhythm profile.
                </p>
              )}
              <p>
                Playtime comes from GOG Galaxy session tracking and is missing for games played
                without it; a missing value is shown as unavailable, never as zero. Achievement
                dates are unlock events, not play sessions. A public profile does not confirm
                current ownership.
              </p>
              <p>
                Catalog matching for GOG games arrives with the shared game-identity layer; until
                then this history is shown but not yet used for suggestions.
              </p>
            </div>
          </details>
          <details className="mt-4 border-t border-slate-800 pt-4 text-sm text-slate-400">
            <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-purple-400">
              Manage connection
            </summary>
            <div className="mt-3 space-y-4">
              <button className={button} disabled={busy} onClick={() => setRenew(true)}>
                Change username
              </button>
              <div className="space-y-2 border-t border-slate-800 pt-4">
                <p>
                  Disconnecting removes imported GOG data from future suggestions. Previously saved
                  reports remain as historical records.
                </p>
                <button
                  className={`${button} border-rose-500/40 text-rose-200`}
                  disabled={busy}
                  onClick={() => void mutate("disconnect")}
                >
                  Disconnect &amp; remove imported GOG data
                </button>
              </div>
            </div>
          </details>
        </>
      )}
    </ConnectorCard>
  );
}
