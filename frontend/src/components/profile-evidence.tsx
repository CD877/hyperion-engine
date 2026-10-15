"use client";
import Link from "next/link";
import type { EvidenceProfile } from "@/lib/profile-api";
const sourceLabels = {
  observed: "Observed",
  declared: "You told us",
  inferred: "Inferred",
  unknown: "Not known",
};
export function evidenceDate(value: string | null, timezone: string | null = null): string {
  if (!value) return "Not known";
  const date = new Date(value);
  if (!timezone) return date.toISOString().replace("T", " ").replace(".000Z", " UTC");
  return `${new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "long", timeZone: timezone }).format(date)} (${timezone})`;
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
  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold">Your evidence profile</h1>
        <p>What your Steam history and declarations currently support.</p>
        <p className="text-sm text-slate-400">
          Computed: {evidenceDate(profile.computed_at, timezone)} · Freshness: {profile.freshness}
        </p>
        <p className="text-sm text-slate-400">
          Last source observation: {evidenceDate(last, timezone)}
        </p>
        <p className="break-all text-xs text-slate-400">
          Profile version: {profile.profile_version} · Evidence version: {evidence.profile_version}{" "}
          · Schema: {evidence.schema_version}
        </p>
        {!timezone && (
          <p className="text-sm">
            Timezone not confirmed. Dates use UTC; no local activity pattern is assumed.
          </p>
        )}
        {profile.freshness !== "fresh" && (
          <p className="text-sm">
            Evidence is {profile.freshness}. Check the source dates and limitations before using it.
          </p>
        )}
      </header>
      {evidence.observations.length === 0 && (
        <p>
          No observations are available yet. You can still add preferences or explore with limited
          data.
        </p>
      )}
      <div className="space-y-4">
        {evidence.observations.map((o) => (
          <article key={o.id} className="space-y-2 rounded-xl border border-slate-700 p-4">
            <h2 className="font-semibold">
              {o.label} · {o.value === null ? "Not known" : sourceLabels[o.source_class]}
            </h2>
            {o.value !== null && (
              <p>
                {o.value}
                {o.unit ? ` ${o.unit}` : ""}
              </p>
            )}
            {o.source_class === "inferred" && o.source.includes("achievement") && (
              <p>Inferred from achievements; this is an estimate with the limitations below.</p>
            )}
            {o.source_class === "inferred" && o.source === "steam_unlock" && (
              <p>Inferred from achievements; unlock bursts do not establish play sessions.</p>
            )}
            <p className="text-sm text-slate-400">
              Sample: {o.sample_size} · Eligible: {o.eligible_count ?? "Not known"} · Coverage:{" "}
              {o.coverage === null ? "Not known" : o.coverage}
            </p>
            <p className="text-sm text-slate-400">
              Source: {o.source} · Observed: {evidenceDate(o.observed_at, timezone)}
            </p>
            <p className="text-sm text-slate-400">
              Time coverage: {evidenceDate(o.time_coverage.from, timezone)} →{" "}
              {evidenceDate(o.time_coverage.to, timezone)} · Computation: {o.computation_version}
            </p>
            {o.limitations.length > 0 && (
              <ul className="list-inside list-disc text-sm text-slate-300">
                {o.limitations.map((l, i) => (
                  <li key={i}>{l}</li>
                ))}
              </ul>
            )}
          </article>
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {(
          [
            ["explicit", "You told us"],
            ["observed_play", "Observed play"],
          ] as const
        ).map(([source, label]) => (
          <section
            key={source}
            aria-label={label}
            className="space-y-2 rounded-xl border border-slate-700 p-4"
          >
            <h2 className="font-semibold">{label}</h2>
            {evidence.interests.filter((i) => i.source === source).length === 0 && (
              <p className="text-sm">No interests recorded from this source.</p>
            )}
            <ul className="space-y-2 text-sm">
              {evidence.interests
                .filter((i) => i.source === source)
                .map((i) => (
                  <li key={i.facet}>
                    <p>
                      {i.facet} · {i.supporting_title_count} supporting titles
                    </p>
                    <p className="break-all text-xs text-slate-400">
                      Evidence references: {i.evidence_ids.join(", ") || "None"}
                    </p>
                  </li>
                ))}
            </ul>
            {source === "observed_play" && (
              <p className="text-xs text-slate-400">
                Play support is recorded history; it does not prove enjoyment.
              </p>
            )}
          </section>
        ))}
      </div>
      {evidence.unavailable.length > 0 && (
        <p className="text-sm">
          Not known: {evidence.unavailable.map((s) => s.replaceAll("_", " ")).join(", ")}.
        </p>
      )}
      <div className="flex flex-wrap gap-4 text-sm text-indigo-300">
        <a href="#preferences">Add preferences</a>
        <Link href="/decision-report">Explore with limited data</Link>
      </div>
      <p className="text-sm text-slate-400">
        You can skip declarations. Choose your scope on the decision page; availability and
        ownership may still be unknown.
      </p>
    </div>
  );
}
