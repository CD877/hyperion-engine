"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, assertAccountScope, jsonRequest, type AccountRequestScope } from "@/lib/api";
import { notifyConnectedHistoryChanged, notifyConnectorCompleted } from "@/lib/connected-history";
import { HYPERION_GAME_ID, HYPERION_RELEASE_ID, HYPERION_SOURCE_ID } from "@/lib/hyperion-ids";
import { useAccountScope } from "./account-shell";
import { ConnectorCard, type ConnectorStatus, rewardLine } from "./connector-card";

type Feed = {
  kind: string;
  status: string;
  error_code: string | null;
  last_success_at: string | null;
  next_attempt_at: string;
};
// Account-scoped Hyperion identity annotations; absent on older responses.
type RecordIdentity = {
  identity_status?: "release" | "game" | "title_match" | "uncertain" | "unmatched" | "excluded";
  hyperion_game_id?: string | null;
  hyperion_release_id?: string | null;
  hyperion_source_id?: string | null;
};
type Game = RecordIdentity & {
  source_key: string;
  catalog_app_id?: number | null;
  profile_included?: boolean;
  history_source?: string;
  name?: string;
  category?: string;
  playtime_seconds: number | null;
  playCount?: number;
  firstPlayedDateTime?: string;
  lastPlayedDateTime?: string;
};
type Trophy = {
  source_key: string;
  trophyName?: string;
  trophyType?: string;
  trophyDetail?: string;
  earnedDateTime?: string;
  trophyEarnedRate?: string;
};
type Status = {
  connected: boolean;
  configured: boolean;
  online_id: string | null;
  counts: Record<string, number>;
  streams: Feed[];
  games: Game[];
  unmatched_games?: Game[];
  recent_trophies?: Trophy[];
};

const messages: Record<string, string> = {
  invalid_npsso: "Paste only the 64-character token value from Sony’s page.",
  reauth_required: "Your PlayStation session needs renewing. Connect again with a fresh token.",
  connector_not_configured: "PlayStation linking needs its server encryption key configured.",
  private_or_unavailable:
    "Sony could not provide this data. Check your PlayStation privacy settings and try again.",
  provider_rate_limited: "Sony is limiting requests. Hyperion will retry after a pause.",
  provider_unavailable: "PlayStation is temporarily unavailable. Try again shortly.",
  malformed_response:
    "Hyperion could not read Sony’s response. The connection or update did not complete. Please try again.",
  different_psn_account:
    "This is a different PlayStation account. Disconnect the current one before switching.",
  connection_busy: "A sync is finishing. Please wait a moment, then connect again.",
  connection_changed: "The connection changed. Refresh this page before trying again.",
};
const feedNames: Record<string, string> = {
  games: "Playtime & game history",
  trophies: "Trophies & descriptions",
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
  "rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-100 hover:bg-slate-800 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-400";
const stepLink =
  "inline-block rounded-lg border border-blue-400/40 px-3 py-1.5 text-sm text-blue-200 hover:bg-blue-400/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-400";
const busyFeed = (feed: Feed) => feed.status === "queued" || feed.status === "running";
// One concise line per record. Uncertain records never show a candidate as theirs.
function identityLine(record: RecordIdentity): string | null {
  const game = HYPERION_GAME_ID.test(record.hyperion_game_id ?? "") && record.hyperion_game_id;
  const release =
    HYPERION_RELEASE_ID.test(record.hyperion_release_id ?? "") && record.hyperion_release_id;
  const source =
    HYPERION_SOURCE_ID.test(record.hyperion_source_id ?? "") && record.hyperion_source_id;
  switch (record.identity_status) {
    case "release":
      return game && release ? `Hyperion game ${game} · release ${release}` : null;
    case "game":
      return game ? `Hyperion game ${game} · edition not confirmed` : null;
    case "title_match":
      return game ? `Hyperion game ${game} · matched by title` : null;
    case "uncertain":
      return "Release not confirmed: conflicting edition or platform evidence";
    case "unmatched":
      return source ? `Hyperion source ${source} · no catalog match` : null;
    default:
      return null;
  }
}
function date(value?: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return "Unavailable";
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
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
  games: status.counts.profile_games ?? status.counts.game ?? 0,
  unlocks: status.counts.earned ?? 0,
});

export function PlaystationPanel() {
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
  const [token, setToken] = useState("");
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
          "/connections/playstation",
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
          const line = rewardLine(delta, "game", "trophy");
          if (line) {
            setReward(`${line} now shape your profile.`);
            notifyConnectorCompleted(scope, { platform: "playstation", ...delta });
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
    const body = action === "connect" ? JSON.stringify({ npsso: token.trim() }) : undefined;
    setToken("");
    try {
      await jsonRequest(
        "/connections/playstation" + (action === "sync" ? "/sync" : ""),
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
  const showForm = Boolean(status?.configured && (!status?.connected || renew));
  const alert = error ? (
    error
  ) : loadError ? (
    <>
      Could not load PlayStation status. Please try again.{" "}
      <button className={button} onClick={() => setRevision((n) => n + 1)}>
        Try again
      </button>
    </>
  ) : feedError ? (
    (messages[feedError] ?? "Some data could not be updated.")
  ) : null;
  const action =
    status?.connected && !showForm ? (
      <button className={button} disabled={busy || syncing} onClick={() => void mutate("sync")}>
        {syncing ? "Updating…" : "Sync now"}
      </button>
    ) : null;
  return (
    <ConnectorCard
      id="playstation"
      tone="psn"
      title="PlayStation"
      identity={status?.connected ? status.online_id : null}
      status={connectorStatus(status, loadError)}
      body={
        status?.connected
          ? "Your played games help shape your profile and suggestions. Updates run daily."
          : "Adds your played games and trophies to your profile. Nothing to install."
      }
      alert={alert}
      reward={
        reward ? { text: reward, link: { href: "#dna-card", label: "See what changed" } } : null
      }
      action={action}
    >
      {status && !status.configured && (
        <p className="mt-4 text-sm text-amber-200">{messages.connector_not_configured}</p>
      )}
      {showForm && (
        <form
          className="mt-5 space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void mutate("connect");
          }}
        >
          <ol className="space-y-3 text-sm text-slate-300">
            <li className="flex gap-3">
              <span className="font-mono text-xs text-blue-300">1</span>
              <span>
                <a
                  className={stepLink}
                  href="https://www.playstation.com/"
                  target="_blank"
                  rel="noreferrer"
                >
                  Open PlayStation sign-in
                </a>
                <span className="mt-1 block text-slate-400">Sign in there in your browser.</span>
              </span>
            </li>
            <li className="flex gap-3">
              <span className="font-mono text-xs text-blue-300">2</span>
              <span>
                <a
                  className={stepLink}
                  href="https://ca.account.sony.com/api/v1/ssocookie"
                  target="_blank"
                  rel="noreferrer"
                >
                  Open Sony’s session page
                </a>
                <span className="mt-1 block text-slate-400">
                  In the same browser, copy the value beside “npsso”.
                </span>
              </span>
            </li>
            <li className="flex gap-3">
              <span className="font-mono text-xs text-blue-300">3</span>
              <span className="min-w-0 flex-1 space-y-2">
                <label htmlFor="psn-token" className="block font-medium text-slate-200">
                  PlayStation session token
                </label>
                <input
                  id="psn-token"
                  type="password"
                  autoComplete="off"
                  spellCheck={false}
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  maxLength={128}
                  disabled={busy}
                  className="w-full rounded-lg border border-slate-600 bg-slate-950 px-3 py-2 text-slate-100 focus:border-blue-400 focus:outline-none"
                />
                <span className="block text-xs leading-relaxed text-slate-400">
                  Sony offers no sign-in button for apps, so this token stands in for one. Hyperion
                  exchanges it, encrypts the renewable credentials and discards what you pasted.
                  Keep it private.
                </span>
              </span>
            </li>
          </ol>
          <button className={button} disabled={busy || token.trim().length !== 64}>
            {busy ? "Connecting…" : "Connect PlayStation"}
          </button>
        </form>
      )}
      {status?.connected && (
        <>
          <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-200">
            {status.counts.profile_games !== undefined && (
              <p>
                {status.counts.profile_games.toLocaleString()}{" "}
                {status.counts.profile_games === 1 ? "game" : "games"} in your profile
              </p>
            )}
            {status.counts.earned !== undefined && (
              <p>{status.counts.earned.toLocaleString()} trophies imported</p>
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
                        <td className="py-3">
                          {game.name ?? game.source_key}
                          <span className="block text-xs text-slate-400">
                            {game.profile_included === true
                              ? "Included in your profile"
                              : game.profile_included === false
                                ? "Not included in your profile"
                                : "Imported history"}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-2">
                          {game.playtime_seconds == null
                            ? "Unavailable"
                            : `${(game.playtime_seconds / 3600).toLocaleString(undefined, { maximumFractionDigits: 1 })} h`}
                        </td>
                        <td className="whitespace-nowrap px-2">{date(game.lastPlayedDateTime)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
          {!!status.recent_trophies?.length && (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm font-medium text-slate-100">
                Latest earned trophies
              </summary>
              <ul className="mt-2 divide-y divide-slate-800">
                {status.recent_trophies.map((trophy) => (
                  <li key={trophy.source_key} className="py-3 text-sm">
                    <p className="font-medium text-slate-200">
                      {trophy.trophyName ?? "Trophy details importing…"}{" "}
                      <span className="text-xs capitalize text-amber-200">{trophy.trophyType}</span>
                    </p>
                    <p className="text-slate-400">{trophy.trophyDetail}</p>
                    <p className="text-xs text-slate-500">
                      {date(trophy.earnedDateTime)}
                      {trophy.trophyEarnedRate && ` · ${trophy.trophyEarnedRate}% earned rate`}
                    </p>
                  </li>
                ))}
              </ul>
            </details>
          )}
          <details className="mt-5 border-t border-slate-800 pt-4 text-sm text-slate-400">
            <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400">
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
              {status.counts.profile_game_records !== undefined && (
                <p>
                  {status.counts.profile_game_records} game records contribute to your profile.{" "}
                  {status.counts.native_games !== undefined &&
                    `${status.counts.native_games} games without a recommendation catalog match. `}
                  {status.counts.media_records !== undefined &&
                    `${status.counts.media_records} media records excluded.`}
                </p>
              )}
              {(status.counts.trophy_only_games ?? 0) > 0 && (
                <p>
                  {status.counts.trophy_only_games} additional{" "}
                  {status.counts.trophy_only_games === 1 ? "game" : "games"} found through trophy
                  history. These contribute without adding game records or assuming playtime.
                </p>
              )}
              {status.counts.matched_games !== undefined && (
                <p>
                  {status.counts.matched_games} games matched to the recommendation catalog from{" "}
                  {status.counts.matched_game_records} imported records.
                </p>
              )}
              <p>
                PlayStation games can be suggested from the recommendation catalog, including
                console exclusives. All connected history helps shape your picks. Available game
                descriptions and tags determine how much each title can contribute; metadata for
                unfamiliar titles may be limited.
              </p>
              <p>
                Playtime comes from Sony and may be incomplete. Trophy dates are unlock events, not
                play sessions. Played history does not confirm current access.
              </p>
              {!!status.unmatched_games?.length && (
                <div>
                  <h3 className="font-medium text-slate-200">
                    History without a recommendation catalog match
                  </h3>
                  <ul className="mt-2 space-y-1">
                    {status.unmatched_games.map((game) => (
                      <li key={game.source_key}>
                        {game.name ?? game.source_key}
                        {game.history_source === "trophies" && " · trophy history"}
                        {identityLine(game) && (
                          <span className="block text-xs text-slate-500">{identityLine(game)}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {status.games.length > 0 && (
                <details>
                  <summary className="cursor-pointer">Imported record details</summary>
                  <ul className="mt-2 space-y-1 text-xs">
                    {status.games.map((game) => (
                      <li key={game.source_key}>
                        {game.name ?? game.source_key} · Category: {game.category ?? "unknown"} ·
                        recommendation catalog: {game.catalog_app_id ?? "no match"}
                        {identityLine(game) && (
                          <span className="block text-slate-500">{identityLine(game)}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          </details>
          <details className="mt-4 border-t border-slate-800 pt-4 text-sm text-slate-400">
            <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400">
              Manage connection
            </summary>
            <div className="mt-3 space-y-4">
              <button
                className={button}
                disabled={busy}
                onClick={() => {
                  setRenew((v) => !v);
                  setTimeout(() => document.getElementById("psn-token")?.focus(), 0);
                }}
              >
                Renew connection
              </button>
              <div className="space-y-2 border-t border-slate-800 pt-4">
                <p>
                  Disconnecting removes imported PlayStation data from future suggestions.
                  Previously saved reports remain as historical records.
                </p>
                <button
                  className={`${button} border-rose-500/40 text-rose-200`}
                  disabled={busy}
                  onClick={() => void mutate("disconnect")}
                >
                  Disconnect &amp; remove imported PlayStation data
                </button>
              </div>
            </div>
          </details>
        </>
      )}
    </ConnectorCard>
  );
}
