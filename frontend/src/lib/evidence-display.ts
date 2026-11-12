// Display-only projections of issued typed evidence. These helpers never parse
// human-readable reason strings and never invent claims: every sentence is built
// from allowlisted fact kinds, with the issued text as the fallback. Unknown
// evidence stays described as unknown.
import type { RunItem } from "./decision-api";
import { FACETS } from "./preferences-api";

export type CitedTitles = Readonly<Record<string, string>>;

interface DisplayFact {
  kind: string;
  appIds: number[];
  // The audited claim key (casefolded), kept for matching and as the last fallback.
  facet: string | null;
  // What the card prints: the subgenre's display name, else the catalog's own tag
  // casing, else the claim key. Never invented; every value comes from the fact.
  label: string | null;
  // Set only when the claim is one of the curated subgenre facets.
  subgenre: string | null;
  sourceTitles: string[];
  // A declared favourite names itself: it is a title the owner chose, never one in the
  // observed history, so it stays out of `sourceTitles` and `citedTitlesFor`.
  name: string | null;
  // "facet" or "tag"; with `facet` it identifies the one property a favourite shares.
  facetKind: string | null;
}

function text(value: unknown): string | null {
  const trimmed = typeof value === "string" ? value.trim() : "";
  return trimmed ? trimmed : null;
}

function subgenreName(id: string | null): string | null {
  return id && Object.prototype.hasOwnProperty.call(FACETS, id)
    ? FACETS[id as keyof typeof FACETS]
    : null;
}

function record(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function facts(item: RunItem): DisplayFact[] {
  const raw = item.explanation.facts;
  if (!Array.isArray(raw)) return [];
  const result: DisplayFact[] = [];
  for (const value of raw) {
    const fact = record(value);
    if (!fact || typeof fact.kind !== "string") continue;
    const detail = record(fact.detail);
    const appIds = Array.isArray(fact.app_ids)
      ? fact.app_ids.filter((id): id is number => Number.isSafeInteger(id) && id !== 0)
      : [];
    const facet = text(detail?.facet);
    const subgenre = subgenreName(text(detail?.facet_id));
    const label = subgenre ?? text(detail?.facet_label) ?? facet;
    const sourceTitles = Array.isArray(detail?.source_titles)
      ? detail.source_titles.filter(
          (name): name is string => typeof name === "string" && name.trim().length > 0,
        )
      : [];
    const name = fact.kind === "declared_favourite" ? text(detail?.name) : null;
    const facetKind = text(detail?.facet_kind);
    result.push({ kind: fact.kind, appIds, facet, label, subgenre, sourceTitles, name, facetKind });
  }
  return result;
}

export function citedTitlesFor(item: RunItem, titles: CitedTitles, limit = 5): string[] {
  const names: string[] = [];
  for (const fact of facts(item)) {
    for (const name of [...fact.appIds.map((id) => titles[String(id)]), ...fact.sourceTitles]) {
      if (name && !names.includes(name)) names.push(name);
      if (names.length >= limit) return names;
    }
  }
  return names;
}

function listNames(names: string[], total: number): string {
  const shown = names.slice(0, 2);
  const extra = total - shown.length;
  const joined = shown.length === 2 ? `${shown[0]} and ${shown[1]}` : shown[0];
  return extra > 0 ? `${joined} and ${extra} more` : joined;
}

// Favourites the owner named, never played titles. Mirrors the server's sentence: the
// property is the first labelled one, named with only the favourites that share it.
function favouriteReason(all: DisplayFact[]): string | null {
  const named = all.filter((fact) => fact.kind === "declared_favourite" && fact.name);
  if (!named.length) return null;
  const lead = named.find((fact) => fact.label);
  const group = lead
    ? named.filter((fact) => fact.facet === lead.facet && fact.facetKind === lead.facetKind)
    : named;
  const names = group.map((fact) => fact.name as string);
  const joined = listNames(names, names.length);
  const who =
    names.length === 1
      ? `${joined}, one of the favourites you named`
      : `${joined}, favourites you named`;
  return lead
    ? `Shares ${lead.label} with ${who}.`
    : `Catalog similarity to ${who}; evidence is limited.`;
}

// One friendly sentence for the card header. Falls back to the issued reason
// whenever the typed facts do not carry an allowlisted claim.
export function primaryReason(item: RunItem, titles: CitedTitles): string {
  const all = facts(item);
  for (const fact of all) {
    if (fact.kind === "declared_favourite") {
      const sentence = favouriteReason(all);
      if (sentence) return sentence;
      continue;
    }
    if (fact.kind === "explicit_interest" && fact.label)
      return `Matches your declared interest in ${fact.label}.`;
    if (fact.kind === "played_tag_overlap" && fact.label) {
      const mapped = fact.appIds
        .map((id) => titles[String(id)])
        .filter((name): name is string => !!name);
      const names = [...new Set([...mapped, ...fact.sourceTitles])];
      const total =
        fact.appIds.length + fact.sourceTitles.filter((name) => !mapped.includes(name)).length;
      const count = `${fact.appIds.length} ${fact.appIds.length === 1 ? "game" : "games"}`;
      // A curated subgenre reads as a category ("JRPGs, like ..."); a shared catalog
      // tag reads as a property ("Shares 2D Fighter with ...").
      if (fact.subgenre) {
        if (names.length) return `${fact.subgenre}, like ${listNames(names, total)} you've played.`;
        if (fact.appIds.length) return `${fact.subgenre}, like ${count} you've played.`;
        return `${fact.subgenre}, like games you've played.`;
      }
      if (names.length)
        return `Shares ${fact.label} with games you've played, like ${listNames(names, total)}.`;
      if (fact.appIds.length) return `Shares ${fact.label} with ${count} you've played.`;
      return `Shares ${fact.label} with games you've played.`;
    }
    if (fact.kind === "aggregate_similarity")
      return "Similar overall to games you've spent time in. The evidence is limited.";
  }
  return item.shown_reason;
}

const STRENGTH_LABELS: Record<string, string> = {
  supported: "Good supporting evidence from your play history.",
  limited: "Limited evidence; treat this as a lead, not a sure thing.",
  unknown: "An exploratory pick with little direct evidence.",
};

const FAVOURITE_SUPPORTED_LABEL = "Good supporting evidence from favourites you named.";
const LEADING_KINDS = new Set([
  "explicit_interest",
  "played_tag_overlap",
  "declared_favourite",
  "aggregate_similarity",
]);

export function strengthLabel(item: RunItem): string | null {
  const strength = item.explanation.strength;
  if (typeof strength !== "string") return null;
  // Supported evidence is described by the claim the card leads with: a pick led by
  // favourites the owner named is not "from your play history".
  if (
    strength === "supported" &&
    facts(item).find((f) => LEADING_KINDS.has(f.kind))?.kind === "declared_favourite"
  )
    return FAVOURITE_SUPPORTED_LABEL;
  return STRENGTH_LABELS[strength] ?? null;
}

export interface ReportedState {
  status: string;
  enjoyment: string | null;
}

export function reportedState(item: RunItem): ReportedState | null {
  const state = record(item.explanation.reported_state);
  if (!state || typeof state.status !== "string") return null;
  return {
    status: state.status,
    enjoyment: typeof state.enjoyment === "string" ? state.enjoyment : null,
  };
}

export function coveragePercent(item: RunItem): number | null {
  const coverage = item.explanation.coverage;
  return typeof coverage === "number" && Number.isFinite(coverage) && coverage >= 0 && coverage <= 1
    ? Math.round(coverage * 100)
    : null;
}

// Stable retrieval note codes → concise product language. Unknown codes collapse
// into one generic line here; the raw codes stay readable in Report details.
const NOTE_LABELS: Record<string, string> = {
  refresh_limited_alternatives:
    "There aren't enough new supported alternatives in this pool, so some previous suggestions remain. Try another scope or match setting.",
  recent_unavailable:
    "Recent-activity data isn't available, so these picks lean on your longer play history.",
  recent_stale:
    "Recent-activity data is out of date, so these picks lean on your longer play history. Sync to update it.",
  unsupported_interest_vocabulary:
    "Some of your declared interests aren't recognised yet and couldn't influence these picks.",
  verified_encoder_unavailable_tag_fallback:
    "Similarity matching is limited right now, so these picks rely on catalog tags.",
  compatible_observables_unavailable:
    "Not enough overlapping tag data was available, so broader evidence was used.",
  catalog_only_fallback:
    "There isn't enough play history yet, so these picks come from the catalog alone.",
  no_usable_evidence:
    "There isn't enough usable evidence yet. Sync your library or add interests to improve picks.",
};
const BUDGET_NOTE =
  "Some candidate searches hit their limit, so parts of the catalog weren't considered this time.";
const EMPTY_CHANNEL_NOTE = "Some suggestion sources had no eligible games this time.";
const GENERIC_NOTE = "Some data sources were limited for this report.";

export function noteMessages(notes: readonly string[]): string[] {
  const messages: string[] = [];
  const push = (text: string) => {
    if (!messages.includes(text)) messages.push(text);
  };
  for (const code of notes) {
    if (NOTE_LABELS[code]) push(NOTE_LABELS[code]);
    else if (code.endsWith("_retrieval_budget_exhausted")) push(BUDGET_NOTE);
    else if (code.endsWith("_no_candidates")) push(EMPTY_CHANNEL_NOTE);
    else push(GENERIC_NOTE);
  }
  return messages;
}

export function durationLabel(seconds: number): string {
  if (seconds < 90) return `${Math.max(1, Math.round(seconds))} seconds`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 90) return `about ${minutes} minutes`;
  const hours = Math.round(seconds / 3600);
  return `about ${hours} ${hours === 1 ? "hour" : "hours"}`;
}

// Localized boundary display only; the server's canonical accounting is unchanged.
export function timeLabel(timestamp: string, timezone: string | null): string {
  let zone = timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone ?? "UTC";
  try {
    new Intl.DateTimeFormat("en-GB", { timeZone: zone });
  } catch {
    zone = "UTC";
  }
  return `${new Intl.DateTimeFormat("en-GB", {
    timeZone: zone,
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(timestamp))} (${zone})`;
}
