"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, assertAccountScope, jsonRequest, type AccountRequestScope } from "@/lib/api";
import { notifyConnectedHistoryChanged } from "@/lib/connected-history";
import { HYPERION_GAME_ID, HYPERION_RELEASE_ID, HYPERION_SOURCE_ID } from "@/lib/hyperion-ids";
import { useAccountScope } from "./account-shell";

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
const names: Record<string, string> = {
  queued: "Waiting to sync",
  running: "Importing…",
  succeeded: "Up to date",
  partial: "Partly imported",
  blocked: "Needs attention",
  failed: "Could not update",
};
const button =
  "rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-100 hover:bg-slate-800 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-400";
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
  const previousData = useRef<string | null>(null);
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
        if (action === "disconnect") setStatus(null);
        notifyConnectedHistoryChanged(scope);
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

  return (
    <section
      id="playstation"
      aria-labelledby="playstation-title"
      className="rounded-2xl border border-blue-400/25 bg-blue-950/15 p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="playstation-title" className="mt-1 text-xl font-semibold text-slate-100">
            PlayStation
          </h2>
        </div>
        {status?.connected && (
          <span className="rounded-full bg-blue-400/10 px-3 py-1 text-sm text-blue-200">
            {status.online_id}
          </span>
        )}
      </div>
      <p className="mt-3 text-sm leading-relaxed text-slate-300">
        {status?.connected
          ? "Your played games help shape your profile and suggestions. Updates run daily."
          : "Connect your played games and trophies to improve your suggestions."}
      </p>
      {error && (
        <p role="alert" className="mt-3 text-sm text-amber-200">
          {error}
        </p>
      )}
      {loadError && (
        <div role="alert" className="mt-3 space-y-2 text-sm text-amber-200">
          <p>Could not load PlayStation status. Please try again.</p>
          <button className={button} onClick={() => setRevision((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}
      {!status && !loadError && (
        <p role="status" className="mt-4 text-sm text-slate-400">
          Loading PlayStation connection…
        </p>
      )}
      {status && !status.configured && (
        <p className="mt-4 text-sm text-amber-200">{messages.connector_not_configured}</p>
      )}
      {status?.configured && (!status.connected || renew) && (
        <form
          className="mt-5 space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void mutate("connect");
          }}
        >
          <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-300">
            <li>
              <a
                className="text-blue-300 underline"
                href="https://www.playstation.com/"
                target="_blank"
                rel="noreferrer"
              >
                Sign in to PlayStation
              </a>{" "}
              in your browser.
            </li>
            <li>
              In that same browser,{" "}
              <a
                className="text-blue-300 underline"
                href="https://ca.account.sony.com/api/v1/ssocookie"
                target="_blank"
                rel="noreferrer"
              >
                open Sony’s session page
              </a>{" "}
              and copy the value beside “npsso”.
            </li>
            <li>
              Paste it below. It gives Hyperion access to your PlayStation data. Keep it private.
            </li>
          </ol>
          <label htmlFor="psn-token" className="block text-sm font-medium text-slate-200">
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
          <p className="text-xs leading-relaxed text-slate-400">
            This private connector uses the community PlayStation API. Hyperion exchanges the token,
            encrypts the renewable credentials and discards the token you pasted. Sony may require
            you to reconnect later.
          </p>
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
          <div aria-live="polite" className="mt-4 space-y-3 text-sm">
            {status.streams.map((feed) => (
              <div key={feed.kind}>
                <p className="text-slate-200">
                  {feed.kind === "games" ? "Playtime & game history" : "Trophies & descriptions"}:{" "}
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
              disabled={
                busy || status.streams.some((s) => ["queued", "running"].includes(s.status))
              }
              onClick={() => void mutate("sync")}
            >
              {status.streams.some((s) => ["queued", "running"].includes(s.status))
                ? "Updating…"
                : "Sync now"}
            </button>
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
    </section>
  );
}
