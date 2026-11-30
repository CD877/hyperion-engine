"use client";
import Link from "next/link";
import type { EvidenceProfile, Interest, Observation } from "@/lib/profile-api";
import { FACETS } from "@/lib/preferences-api";

const freshnessCopy: Record<EvidenceProfile["freshness"], string | null> = {
  fresh: null,
  stale: "Some of this is out of date. Check your connected account syncs to refresh it.",
  partial: "Some connected data is missing, so this picture is incomplete.",
  missing:
    "Steam coverage is not available yet. Other connected history may still contribute below.",
};
const link =
  "rounded text-indigo-300 underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background";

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
const plural = (v: number, one: string, many: string) => `${number(v)} ${v === 1 ? one : many}`;
const facetName = (facet: string) => FACETS[facet as keyof typeof FACETS] ?? facet;

// One row per platform. Values come from the profile's own observations; the
// detailed evidence stays on the server, where the recommendation engine uses it.
const PLATFORMS: {
  name: string;
  games: string;
  hours?: string;
  unlocks?: string;
  unlockWord?: [string, string];
  gamesFromSample?: boolean;
}[] = [
  {
    name: "Steam",
    games: "steam_games_played",
    hours: "steam_playtime_hours",
    unlocks: "steam_achievements_unlocked",
    unlockWord: ["achievement", "achievements"],
  },
  {
    name: "PlayStation",
    games: "playstation_games_played",
    hours: "playstation_playtime_hours",
    unlocks: "playstation_trophies_earned",
    unlockWord: ["trophy", "trophies"],
  },
  {
    name: "Xbox",
    games: "xbox_catalog_matches",
    gamesFromSample: true,
    hours: "xbox_playtime_hours",
    unlocks: "xbox_achievements_earned",
    unlockWord: ["achievement", "achievements"],
  },
];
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
const numeric = (o: Observation | undefined): number | null =>
  o && typeof o.value === "number" ? o.value : null;

function Tags({ interests }: { interests: Interest[] }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {interests.map((i) => (
        <li
          key={`${i.source}:${i.facet}`}
          title={i.title_examples?.length ? i.title_examples.slice(0, 3).join(" · ") : undefined}
          className="rounded-full bg-slate-800/80 px-3.5 py-1.5 text-sm text-slate-100"
        >
          {facetName(i.facet)}
        </li>
      ))}
    </ul>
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
  const known = new Map(
    evidence.observations
      .filter((o) => o.value !== null && o.source_class !== "unknown")
      .map((o) => [o.id, o]),
  );
  const platforms = PLATFORMS.map((row) => {
    const gamesObservation = known.get(row.games);
    const games = row.gamesFromSample
      ? (gamesObservation?.sample_size ?? null)
      : numeric(gamesObservation);
    const hours = row.hours ? numeric(known.get(row.hours)) : null;
    const unlocks = row.unlocks ? numeric(known.get(row.unlocks)) : null;
    return { ...row, games, hours, unlocks };
  }).filter((row) => row.games !== null && row.games > 0);
  const interests = evidence.interests.filter((i) => i.source === "observed_play");
  const strongest = interests
    .filter((i) => i.supporting_title_count > 0 && !broadFeatures.has(i.facet.toLowerCase()))
    .slice(0, 6);
  const declared = evidence.interests.filter((i) => i.source === "explicit");
  const hasHistory = platforms.length > 0 || interests.length > 0;
  const freshness = freshnessCopy[profile.freshness];
  return (
    <div className="space-y-10">
      {!hasHistory && (
        <div className="space-y-4">
          <p className="max-w-[60ch] text-slate-200">
            No usable connected history is available yet. Connect or update an account below, or add
            a few preferences to get started.
          </p>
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
        </div>
      )}
      {platforms.length > 0 && (
        <section aria-labelledby="profile-history" className="space-y-3">
          <h2 id="profile-history" className="text-xl font-semibold text-slate-50">
            Your gaming history
          </h2>
          <dl className="divide-y divide-slate-800/80 border-y border-slate-800/80">
            {platforms.map((row) => (
              <div
                key={row.name}
                className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-4"
              >
                <dt className="font-medium text-slate-100">{row.name}</dt>
                <dd className="flex flex-wrap gap-x-5 text-sm tabular-nums text-slate-300">
                  <span>{plural(row.games!, "game", "games")}</span>
                  {row.hours !== null && (
                    <span>{plural(Math.round(row.hours), "hour", "hours")}</span>
                  )}
                  {row.unlocks !== null && row.unlockWord && (
                    <span>{plural(row.unlocks, ...row.unlockWord)}</span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      <section aria-labelledby="profile-interests" className="space-y-3">
        <h2 id="profile-interests" className="text-xl font-semibold text-slate-50">
          Strongest interests
        </h2>
        {strongest.length > 0 ? (
          <Tags interests={strongest} />
        ) : (
          <p className="text-sm text-slate-400">
            Your interests will appear as more game history becomes available.
          </p>
        )}
      </section>
      {declared.length > 0 && (
        <section aria-labelledby="profile-declared" className="space-y-3">
          <h2 id="profile-declared" className="text-xl font-semibold text-slate-50">
            You told us
          </h2>
          <Tags interests={declared} />
        </section>
      )}
      <p className="text-xs text-slate-400">
        Updated {evidenceDate(profile.computed_at, timezone)}
        {freshness ? ` · ${freshness}` : ""}
      </p>
    </div>
  );
}
