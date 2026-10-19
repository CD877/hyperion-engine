"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, assertAccountScope, jsonRequest, type AccountRequestScope } from "@/lib/api";
import { useAccountScope } from "./account-shell";

type Feed = {
  kind: string;
  status: string;
  error_code: string | null;
  last_success_at: string | null;
  next_attempt_at: string;
};
type Game = {
  source_key: string;
  catalog_app_id?: number | null;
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
      controller = new AbortController();
      try {
        const result = await jsonRequest<Status>(
          "/connections/playstation",
          { signal: controller.signal },
          scope,
        );
        assertAccountScope(scope);
        if (active) setStatus(result);
        const syncing = result.streams.some((s) => ["queued", "running"].includes(s.status));
        if (active) timer = setTimeout(load, syncing ? 3000 : 30000);
      } catch {
        if (active && !controller.signal.aborted)
          setError("Could not load PlayStation status. Refresh to try again.");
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
        setRenew(false);
        setStatus(null);
        setRevision((n) => n + 1);
      }
    } catch (failure) {
      if (alive.current)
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
      className="mt-8 rounded-2xl border border-blue-400/25 bg-blue-950/15 p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-blue-300">
            Connected gaming history
          </p>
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
        Bring your trophies, reported playtime and played-game history into Hyperion. Updates run
        daily while connected.
      </p>
      {error && (
        <p role="alert" className="mt-3 text-sm text-amber-200">
          {error}
        </p>
      )}
      {!status && (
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
          <div className="mt-5 grid grid-cols-3 gap-3 text-center">
            {[
              [status.counts.game_history ?? status.counts.game ?? 0, "game records"],
              [status.counts.earned ?? 0, "trophies imported"],
              [status.counts.title ?? 0, "trophy sets"],
            ].map(([value, label]) => (
              <div key={label} className="rounded-xl bg-slate-900/70 p-3">
                <p className="text-xl font-semibold text-slate-100">{value}</p>
                <p className="mt-1 text-xs text-slate-400">{label}</p>
              </div>
            ))}
          </div>
          {status.counts.matched_games !== undefined && (
            <p className="mt-4 text-sm text-slate-300">
              {status.counts.matched_games} catalog games matched from{" "}
              {status.counts.matched_game_records} of {status.counts.game_history} PlayStation game
              records. {status.counts.excluded_game_records} media or unclassified records excluded
              from recommendations.
            </p>
          )}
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
                  <p className="text-xs text-amber-200">
                    {messages[feed.error_code] ?? "Some data could not be updated."}
                  </p>
                )}
              </div>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button className={button} disabled={busy} onClick={() => void mutate("sync")}>
              Sync now
            </button>
            <button className={button} disabled={busy} onClick={() => setRenew((v) => !v)}>
              Renew connection
            </button>
            <button className={button} disabled={busy} onClick={() => void mutate("disconnect")}>
              Disconnect & remove imported PlayStation data
            </button>
          </div>
          {status.games.length > 0 && (
            <details className="mt-5" open>
              <summary className="cursor-pointer text-sm font-medium text-slate-100">
                Recently played games · up to 50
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
                          <span className="block text-xs text-slate-500">
                            {game.category?.replaceAll("_", " ")}
                          </span>
                          <span className="block text-xs text-slate-400">
                            {game.catalog_app_id
                              ? "Matched to recommendations"
                              : "No catalog match yet"}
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
          {!!status.unmatched_games?.length && (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm font-medium text-slate-100">
                Games without a catalog match
              </summary>
              <p className="mt-2 text-xs text-slate-400">
                These imports are retained, but do not influence suggestions or library filtering
                yet. Showing up to 100 records, including games outside the recent preview.
              </p>
              <ul className="mt-2 space-y-1 text-sm text-slate-300">
                {status.unmatched_games.map((game) => (
                  <li key={game.source_key}>{game.name ?? game.source_key}</li>
                ))}
              </ul>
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
          <p className="mt-4 text-xs leading-relaxed text-slate-500">
            Playtime comes from Sony and may be incomplete. Trophy dates are unlock events; they do
            not establish play sessions. This import is stored in your evidence history; matched
            game history now informs your interests and suggestions. Titles without a confident
            catalog match remain in your history. Played history does not confirm current access.
            Disconnecting removes the import from future suggestions; previously saved reports are
            retained as historical records.
          </p>
        </>
      )}
    </section>
  );
}
