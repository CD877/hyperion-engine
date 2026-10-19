"use client";
import Link from "next/link";
import type { EvidenceProfile, Interest, Observation } from "@/lib/profile-api";
import { FACETS } from "@/lib/preferences-api";

const sourceLabels: Record<Observation["source_class"], string> = {
  observed: "Observed",
  declared: "You told us",
  inferred: "Estimated",
  unknown: "Not known",
  measured: "Measured",
};
const sourceNames: Record<string, string> = {
  steam_library: "Steam library and playtime",
  steam_unlock: "Steam achievement unlock times",
  steam_achievement: "Steam achievements",
  steam_global_achievement_percent: "Steam global achievement rates",
  steam_activity: "Steam playtime changes between syncs",
  connected_unlock: "Steam and PlayStation unlock times",
  playstation_history: "PlayStation played-game history",
  playstation_play_history: "PlayStation play counts and durations",
  playstation_trophy: "PlayStation trophies",
  trajectory: "Patterns across your unlock history",
  user_report: "Your answers",
  none: "No source available",
};
// Stable server codes for evidence Hyperion deliberately does not claim.
const unavailableNames: Record<string, string> = {
  session_duration: "how long you usually play at a time",
  difficulty_preference: "what difficulty you prefer",
};
const freshnessCopy: Record<EvidenceProfile["freshness"], string | null> = {
  fresh: null,
  stale: "Some of this is out of date. Check your connected account syncs to refresh it.",
  partial: "Some connected data is missing, so this picture is incomplete.",
  missing:
    "Steam coverage is not available yet. Other connected history may still contribute below.",
};
const link =
  "rounded text-indigo-300 underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400";

function validZone(timeZone: string | undefined): string | undefined {
  if (timeZone === undefined) return undefined;
  try {
    new Intl.DateTimeFormat("en-GB", { timeZone });
    return timeZone;
  } catch {
    return "UTC";
  }
}
// Human date for display only, e.g. "today, 14:05" or "16 Oct, 14:05".
// An undefined timeZone uses the viewer's local zone.
export function formatWhen(value: string, timeZone?: string, now: number = Date.now()): string {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "Not known";
  const zone = validZone(timeZone);
  const day = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  const time = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone,
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
  const key = day.format(date);
  if (key === day.format(new Date(now))) return `today, ${time}`;
  if (key === day.format(new Date(now - 86_400_000))) return `yesterday, ${time}`;
  const year = new Intl.DateTimeFormat("en-GB", { timeZone: zone, year: "numeric" });
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: zone,
    day: "numeric",
    month: "short",
    ...(year.format(date) === year.format(new Date(now)) ? {} : { year: "numeric" }),
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}
export function evidenceDate(value: string | null, timezone: string | null = null): string {
  return value ? formatWhen(value, timezone ?? "UTC") : "Not known";
}
const number = (v: number) => v.toLocaleString("en-GB", { maximumFractionDigits: 1 });
function percent(ratio: number): string {
  const p = ratio * 100;
  return `${p === 0 || p >= 10 ? Math.round(p) : number(p)}%`;
}
const plural = (v: number, one: string, many: string) => `${number(v)} ${v === 1 ? one : many}`;
function formatValue(o: Observation): string {
  const v = o.value;
  if (v === null) return "Not known";
  if (typeof v === "string") return o.unit ? `${v} ${o.unit}` : v;
  switch (o.unit) {
    case "ratio":
      return percent(v);
    case "percent":
      return `${number(v)}%`;
    case "minutes":
      return plural(v, "minute", "minutes");
    case "hours":
      return plural(v, "hour", "hours");
    default:
      return o.unit ? `${number(v)} ${o.unit}` : number(v);
  }
}
const sourceName = (source: string) =>
  sourceNames[source] ?? (source.startsWith("steam") ? "Steam data" : "Other source");
const facetName = (facet: string) => FACETS[facet as keyof typeof FACETS] ?? facet;

function Badge({ children, tone }: { children: string; tone: "known" | "unknown" }) {
  return (
    <span
      className={
        tone === "known"
          ? "ml-2 inline-block rounded-full bg-indigo-500/15 px-2 py-0.5 align-middle text-xs font-medium text-indigo-200"
          : "ml-2 inline-block rounded-full bg-slate-800 px-2 py-0.5 align-middle text-xs font-medium text-slate-300"
      }
    >
      {children}
    </span>
  );
}
function ObservationCard({ o, timezone }: { o: Observation; timezone: string | null }) {
  const known = o.value !== null && o.source_class !== "unknown";
  const badge = known ? sourceLabels[o.source_class] : "Not known";
  const { from, to } = o.time_coverage;
  return (
    <article className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/40 p-4">
      <h3 aria-label={`${o.label} · ${badge}`} className="font-medium text-slate-100">
        {o.label}
        <Badge tone={known ? "known" : "unknown"}>{badge}</Badge>
      </h3>
      {known && <p className="text-lg font-semibold text-slate-100">{formatValue(o)}</p>}
      {known && o.source_class === "inferred" && o.source === "steam_unlock" && (
        <p className="text-sm text-slate-300">
          Estimated from achievement unlock times. Unlock bursts are not play sessions.
        </p>
      )}
      {known && o.source_class === "inferred" && o.source.includes("achievement") && (
        <p className="text-sm text-slate-300">
          Estimated from your achievements, with the limits below.
        </p>
      )}
      {o.limitations.length > 0 && (
        <ul className="list-inside list-disc space-y-1 text-sm text-slate-400">
          {o.limitations.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      )}
      {known && (
        <details className="text-sm text-slate-400">
          <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400">
            How this was measured
          </summary>
          <div className="mt-2 space-y-1">
            <p>
              Sample: {o.sample_size} · Eligible: {o.eligible_count ?? "Not known"} · Coverage:{" "}
              {o.coverage === null ? "Not known" : percent(o.coverage)}
            </p>
            <p>
              Source: {sourceName(o.source)} · Recorded {evidenceDate(o.observed_at, timezone)}
            </p>
            <p>
              Time span:{" "}
              {from || to
                ? `${evidenceDate(from, timezone)} to ${evidenceDate(to, timezone)}`
                : "Not known"}
            </p>
          </div>
        </details>
      )}
    </article>
  );
}
const summaryLabels: Record<string, string> = {
  steam_games_played: "Steam games played",
  steam_playtime_hours: "Steam reported playtime",
  steam_achievements_unlocked: "Steam achievements unlocked",
  playstation_games_played: "PlayStation games played",
  playstation_playtime_hours: "PlayStation reported playtime",
  playstation_trophies_earned: "PlayStation trophies earned",
};
const broadFeatures = new Set([
  "singleplayer",
  "multiplayer",
  "co-op",
  "coop",
  "online co-op",
  "local co-op",
  "online pvp",
  "pvp",
  "controller",
  "full controller support",
  "steam achievements",
  "steam cloud",
]);
function InterestList({ label, interests }: { label: string; interests: Interest[] }) {
  return (
    <section aria-label={label} className="space-y-2">
      <h3 className="font-medium text-slate-100">{label}</h3>
      <ul className="space-y-1 text-sm text-slate-300">
        {interests.map((i) => (
          <li key={`${i.source}:${i.facet}`}>
            {facetName(i.facet)}
            {i.source === "observed_play" &&
              ` · ${plural(i.supporting_title_count, "game", "games")}`}
          </li>
        ))}
      </ul>
    </section>
  );
}
// Platform tokens the backend may use in first_plays:<year>:<source> ids.
const playstationTokens = new Set(["psn", "playstation"]);
function HowYouPlay({ observations }: { observations: Observation[] }) {
  const byId = new Map(observations.map((o) => [o.id, o]));
  const rows: { key: string; text: string }[] = [];
  const session = byId.get("measured_mean_session_minutes");
  if (session && typeof session.value === "number") {
    const duration =
      session.value >= 60
        ? `${number(session.value / 60)} hours`
        : `${number(session.value)} minutes`;
    rows.push({
      key: session.id,
      text: `Typical PlayStation session: ${duration} (${plural(session.sample_size, "game", "games")})`,
    });
  }
  const sessions = byId.get("measured_session_count");
  if (sessions && typeof sessions.value === "number") {
    rows.push({
      key: sessions.id,
      text: `PlayStation sessions recorded: ${number(sessions.value)}`,
    });
  }
  const windowMedian = byId.get("steam_play_window_median_minutes");
  if (windowMedian && typeof windowMedian.value === "number") {
    rows.push({
      key: windowMedian.id,
      text: `Steam play between syncs (median): ${number(windowMedian.value)} minutes`,
    });
  }
  const bestByFacet = new Map<string, Observation>();
  for (const o of observations) {
    const match = /^archetype_mix:(.+):([^:]+)$/.exec(o.id);
    if (!match || match[1] === "all" || typeof o.value !== "number") continue;
    const current = bestByFacet.get(match[1]);
    if (!current || o.value > (current.value as number)) bestByFacet.set(match[1], o);
  }
  [...bestByFacet.values()]
    .sort((a, b) => (b.value as number) - (a.value as number))
    .slice(0, 6)
    .forEach((o) =>
      rows.push({ key: o.id, text: `${o.label} (${plural(o.value as number, "game", "games")})` }),
    );
  observations
    .filter((o) => o.id.startsWith("franchise_run:") && o.value !== null)
    .slice(0, 4)
    .forEach((o) => rows.push({ key: o.id, text: o.label }));
  observations
    .filter(
      (o) =>
        o.id.startsWith("mode_lift:") &&
        typeof o.value === "number" &&
        o.value >= 1.5 &&
        o.sample_size >= 10,
    )
    .forEach((o) =>
      rows.push({
        key: o.id,
        text: `${o.label.split(":")[0]}: ${number(o.value as number)}× your share of what's available`,
      }),
    );
  const years = new Map<number, { steam: number; playstation: number }>();
  for (const o of observations) {
    const match = /^first_plays:(\d{4}):(\w+)$/.exec(o.id);
    if (!match || typeof o.value !== "number") continue;
    const year = Number(match[1]);
    const entry = years.get(year) ?? { steam: 0, playstation: 0 };
    if (match[2] === "steam") entry.steam += o.value;
    else if (playstationTokens.has(match[2])) entry.playstation += o.value;
    else continue;
    years.set(year, entry);
  }
  const timeline = [...years.entries()].sort((a, b) => b[0] - a[0]).slice(0, 12);
  if (rows.length === 0 && timeline.length === 0) return null;
  return (
    <section aria-label="How you play" className="space-y-3">
      <h2 className="text-lg font-semibold text-slate-100">How you play</h2>
      {rows.length > 0 && (
        <ul className="space-y-1 text-slate-200">
          {rows.map((row) => (
            <li key={row.key}>{row.text}</li>
          ))}
        </ul>
      )}
      {timeline.length > 0 && (
        <table className="text-sm text-slate-300">
          <caption className="sr-only">New games started per year</caption>
          <thead>
            <tr className="text-left text-xs text-slate-400">
              <th scope="col" className="pr-4">
                Year
              </th>
              <th scope="col" className="pr-4">
                Steam
              </th>
              <th scope="col">PlayStation</th>
            </tr>
          </thead>
          <tbody>
            {timeline.map(([year, counts]) => (
              <tr key={year}>
                <td className="pr-4">{year}</td>
                <td className="pr-4">{counts.steam}</td>
                <td>{counts.playstation}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
export function ProfileEvidence({
  profile,
  timezone = null,
}: {
  profile: EvidenceProfile;
  timezone?: string | null;
}) {
  const { evidence } = profile;
  const known = evidence.observations.filter(
    (o) => o.value !== null && o.source_class !== "unknown",
  );
  const summary = known
    .filter((o) => Object.hasOwn(summaryLabels, o.id))
    .sort(
      (a, b) =>
        Number(b.source === "playstation_history") - Number(a.source === "playstation_history"),
    );
  const interests = evidence.interests.filter((i) => i.source === "observed_play");
  const strongest = [...interests]
    .filter((i) => i.supporting_title_count > 0 && !broadFeatures.has(i.facet.toLowerCase()))
    .slice(0, 6);
  const declared = evidence.interests.filter((i) => i.source === "explicit");
  const last =
    evidence.observations
      .map((o) => o.observed_at)
      .filter((s): s is string => s !== null)
      .sort((a, b) => Date.parse(b) - Date.parse(a))[0] ?? null;
  const unavailable = evidence.unavailable.map((code) => unavailableNames[code]).filter(Boolean);
  const hasHistory = summary.length > 0 || interests.length > 0;
  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-400">
        Updated {evidenceDate(profile.computed_at, timezone)}
      </p>
      {!hasHistory && (
        <p className="max-w-[70ch] text-slate-200">
          No usable connected history is available yet. Connect or update an account below, or add a
          few preferences to get started.
        </p>
      )}
      {summary.length > 0 && (
        <section aria-label="Your gaming history" className="space-y-3">
          <h2 className="text-lg font-semibold text-slate-100">Your gaming history</h2>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {summary.map((o) => (
              <div key={o.id} className="rounded-xl bg-slate-950/60 p-4">
                <dt className="text-xs text-slate-400">{summaryLabels[o.id]}</dt>
                <dd className="mt-1 text-lg font-semibold text-slate-100">{formatValue(o)}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      <HowYouPlay observations={known} />
      <section aria-label="Strongest interests" className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-100">Strongest interests</h2>
        {strongest.length > 0 ? (
          <>
            <p className="text-sm text-slate-400">Patterns in the games you’ve played.</p>
            <ul className="grid gap-3 sm:grid-cols-2">
              {strongest.map((i) => (
                <li key={i.facet} className="rounded-xl border border-slate-800 p-4">
                  <p className="font-medium text-slate-100">{facetName(i.facet)}</p>
                  {i.title_examples?.length ? (
                    <p className="mt-1 text-sm text-slate-400">
                      {i.title_examples.slice(0, 3).join(" · ")}
                    </p>
                  ) : (
                    <p className="mt-1 text-sm text-slate-400">
                      Across {plural(i.supporting_title_count, "game", "games")}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-sm text-slate-400">
            Your interests will appear as more game history becomes available.
          </p>
        )}
      </section>
      {declared.length > 0 && <InterestList label="You told us" interests={declared} />}
      {!hasHistory && (
        <div className="flex flex-wrap gap-5 text-sm">
          <a
            href="#preferences"
            className={link}
            onClick={() => {
              const panel = document.getElementById("preferences")?.closest("details");
              if (panel) panel.open = true;
            }}
          >
            Add preferences
          </a>
          <Link href="/decision-report" className={link}>
            Explore with limited data
          </Link>
        </div>
      )}
      <details className="border-t border-slate-800 pt-4 text-sm text-slate-400">
        <summary className="cursor-pointer rounded text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400">
          Advanced details
        </summary>
        <div className="mt-4 space-y-5">
          <p>
            Latest connected data: {evidenceDate(last, timezone)}.{" "}
            {timezone
              ? `Times shown in ${timezone}.`
              : "Timezone not confirmed; times shown in UTC."}
          </p>
          {freshnessCopy[profile.freshness] && <p>{freshnessCopy[profile.freshness]}</p>}
          <p>
            Play history shows activity, not whether you enjoyed a game or can still access it.
            Platform totals are separate and may include the same game on more than one platform.
          </p>
          {interests.length > 0 && (
            <InterestList label="All recorded interests" interests={interests} />
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            {evidence.observations.map((o) => (
              <ObservationCard key={o.id} o={o} timezone={timezone} />
            ))}
          </div>
          {unavailable.length > 0 && <p>Also not known: {unavailable.join(", ")}.</p>}
          <p className="break-all text-xs text-slate-500">
            Profile version: {profile.profile_version} · Evidence version:{" "}
            {evidence.profile_version} · Schema: {evidence.schema_version}
          </p>
        </div>
      </details>
    </div>
  );
}
