"use client";
import Link from "next/link";
import type { EvidenceProfile, Interest, Observation } from "@/lib/profile-api";
import { FACETS } from "@/lib/preferences-api";

const sourceLabels: Record<Observation["source_class"], string> = {
  observed: "Observed",
  declared: "You told us",
  inferred: "Estimated",
  unknown: "Not known",
};
const sourceNames: Record<string, string> = {
  steam_library: "Steam library and playtime",
  steam_unlock: "Steam achievement unlock times",
  steam_achievement: "Steam achievements",
  steam_global_achievement_percent: "Steam global achievement rates",
  playstation_history: "PlayStation played-game history",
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
function InterestList({
  label,
  interests,
  note,
}: {
  label: string;
  interests: Interest[];
  note?: string;
}) {
  return (
    <section aria-label={label} className="space-y-2 rounded-xl border border-slate-800 p-4">
      <h3 className="font-medium text-slate-100">{label}</h3>
      {interests.length === 0 ? (
        <p className="text-sm text-slate-400">Nothing recorded yet.</p>
      ) : (
        <ul className="space-y-1 text-sm text-slate-200">
          {interests.map((i) => (
            <li key={i.facet}>
              {facetName(i.facet)} · {plural(i.supporting_title_count, "game", "games")}
            </li>
          ))}
        </ul>
      )}
      {note && <p className="text-xs text-slate-400">{note}</p>}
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
  const last =
    evidence.observations
      .map((o) => o.observed_at)
      .filter((s): s is string => s !== null)
      .sort((a, b) => Date.parse(b) - Date.parse(a))[0] ?? null;
  const known = evidence.observations.filter(
    (o) => o.value !== null && o.source_class !== "unknown",
  );
  const unknown = evidence.observations.filter(
    (o) => o.value === null || o.source_class === "unknown",
  );
  const alsoUnknown = evidence.unavailable.map((code) => unavailableNames[code]);
  const namedUnknown = alsoUnknown.filter((s): s is string => Boolean(s));
  const otherUnknown = alsoUnknown.length - namedUnknown.length;
  const freshness = freshnessCopy[profile.freshness];
  return (
    <div className="space-y-8">
      <div className="space-y-1 text-sm text-slate-400">
        <p>
          Updated {evidenceDate(profile.computed_at, timezone)} · Latest connected data:{" "}
          {evidenceDate(last, timezone)}
        </p>
        <p>
          {timezone
            ? `Times shown in ${timezone}.`
            : "Timezone not confirmed, so times are in UTC and no local time-of-day pattern is assumed."}
        </p>
        {freshness && <p className="text-amber-200">{freshness}</p>}
      </div>
      {evidence.observations.length === 0 && (
        <p className="max-w-[70ch] text-slate-200">
          No usable connected history is available yet. You can still add preferences or explore
          with limited data.
        </p>
      )}
      {known.length > 0 && (
        <section aria-labelledby="evidence-known" className="space-y-3">
          <h2 id="evidence-known" className="text-lg font-semibold text-slate-100">
            What your history shows
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {known.map((o) => (
              <ObservationCard key={o.id} o={o} timezone={timezone} />
            ))}
          </div>
        </section>
      )}
      <section aria-labelledby="evidence-interests" className="space-y-3">
        <h2 id="evidence-interests" className="text-lg font-semibold text-slate-100">
          Interests
        </h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <InterestList
            label="You told us"
            interests={evidence.interests.filter((i) => i.source === "explicit")}
          />
          <InterestList
            label="Observed play"
            interests={evidence.interests.filter((i) => i.source === "observed_play")}
            note="Based on what you've played. Playing a game doesn't prove you enjoyed it."
          />
        </div>
      </section>
      {(unknown.length > 0 || alsoUnknown.length > 0) && (
        <section aria-labelledby="evidence-unknown" className="space-y-3">
          <h2 id="evidence-unknown" className="text-lg font-semibold text-slate-100">
            Not known yet
          </h2>
          <p className="max-w-[70ch] text-sm text-slate-400">
            Hyperion doesn&rsquo;t guess these. They stay unknown until there is real evidence.
          </p>
          {unknown.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-2">
              {unknown.map((o) => (
                <ObservationCard key={o.id} o={o} timezone={timezone} />
              ))}
            </div>
          )}
          {alsoUnknown.length > 0 && (
            <p className="max-w-[70ch] text-sm text-slate-300">
              Also not known:{" "}
              {[
                ...namedUnknown,
                ...(otherUnknown > 0
                  ? [`${otherUnknown} other ${otherUnknown === 1 ? "detail" : "details"}`]
                  : []),
              ].join(", ")}
              .
            </p>
          )}
        </section>
      )}
      <div className="space-y-2">
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <a href="#preferences" className={link}>
            Add preferences
          </a>
          <Link href="/decision-report" className={link}>
            Explore with limited data
          </Link>
        </div>
        <p className="max-w-[70ch] text-sm text-slate-400">
          Preferences are optional. Suggestions may still not know which games you own or where they
          are available.
        </p>
      </div>
      <details className="text-xs text-slate-500">
        <summary className="cursor-pointer rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400">
          Technical details
        </summary>
        <p className="mt-2 break-all">
          Profile version: {profile.profile_version} · Evidence version: {evidence.profile_version}{" "}
          · Schema: {evidence.schema_version}
        </p>
      </details>
    </div>
  );
}
