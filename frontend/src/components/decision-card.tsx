/* eslint-disable @next/next/no-img-element -- Catalog artwork and public Steam assets use a local fallback. */
"use client";
import { useState } from "react";
import type { AccountRequestScope } from "@/lib/api";
import type { DismissalScope, EventReceipt, RunEvent } from "@/lib/feedback-api";
import {
  citedTitlesFor,
  coveragePercent,
  primaryReason,
  reportedState,
  strengthLabel,
  type CitedTitles,
} from "@/lib/evidence-display";
import { DecisionFeedback } from "./decision-feedback";
import { GameStateEditor } from "./game-state-editor";
import { useImpressionEvents } from "./use-impression-events";
import {
  catalogArtwork,
  catalogLinks,
  catalogPlatforms,
  storeLabel,
  validCatalogKey,
} from "@/lib/catalog-display";
import type { CatalogIdentity, Platform, RunItem } from "@/lib/decision-api";
import { CatalogIdentityDetails } from "./catalog-identity";
import { ContextAssessments } from "./decision-context";
import { POOL_LABELS } from "./decision-options";
export type DecisionCardVariant = "lead" | "alternative" | "compact";
export interface DecisionCardProps {
  item: RunItem;
  runId: string;
  onInputsChanged?: () => void;
  scope?: AccountRequestScope;
  events?: readonly RunEvent[];
  onDismiss?: (impressionId: string, scope: DismissalScope, receipt: EventReceipt) => void;
  citedTitles?: CitedTitles;
  // Live Hyperion identity for this item; shown only under Advanced details.
  catalogIdentity?: CatalogIdentity;
  variant?: DecisionCardVariant;
  platform?: Platform;
}
const STATE_CHIPS: Record<string, string> = {
  playing: "You're playing this",
  paused: "You paused this",
  dropped: "You dropped this",
};
const POOL_CHIP: Record<RunItem["pool"], string> = {
  owned: "bg-emerald-400/10 text-emerald-200",
  unowned: "bg-slate-700/40 text-slate-300",
  unknown: "bg-amber-400/10 text-amber-200",
};
export function DecisionCard({
  item,
  runId,
  scope,
  events = [],
  onDismiss,
  onInputsChanged,
  citedTitles = {},
  catalogIdentity,
  variant = "alternative",
  platform = "all",
}: DecisionCardProps) {
  const { card, track, telemetryError } = useImpressionEvents(
    runId,
    item.impression_id,
    scope,
    events,
  );
  const [editing, setEditing] = useState(false);
  // Lead cards try Steam's portrait capsule on wide screens, then the landscape
  // header, then a text fallback. Not every app publishes the portrait asset.
  const [art, setArt] = useState<"portrait" | "header" | "broken">(
    variant === "lead" ? "portrait" : "header",
  );
  const valid = validCatalogKey(item.app_id);
  const links = catalogLinks(item, platform);
  const store = links[0]?.url;
  const platforms = catalogPlatforms(item);
  const artwork = catalogArtwork(item);
  const e = item.explanation;
  const sources = Array.isArray(e.library_sources) ? e.library_sources : [];
  const psnHistory = item.pool === "owned" && sources.includes("playstation");
  const xboxHistory = item.pool === "owned" && sources.includes("xbox");
  const steamLibrary = item.pool === "owned" && sources.includes("steam");
  const consoles = [psnHistory && "PlayStation", xboxHistory && "Xbox"].filter(Boolean);
  const played = consoles.length ? `Played on ${consoles.join(" and ")}` : null;
  const libraryLabel = played
    ? steamLibrary
      ? `Steam library · ${played}`
      : played
    : steamLibrary
      ? "In Steam library"
      : POOL_LABELS[item.pool];
  const lead = variant === "lead";
  const reason = primaryReason(item, citedTitles);
  const extraReasons = item.reasons.filter((r) => r !== item.shown_reason);
  const titles = citedTitlesFor(item, citedTitles);
  const strength = strengthLabel(item);
  const coverage = coveragePercent(item);
  const state = reportedState(item);
  const stateChip = state ? STATE_CHIPS[state.status] : undefined;
  // Art comes in different shapes (Steam's landscape header, its portrait capsule, square
  // console icons). The frame has a fixed shape per layout and the art is contained, never
  // cropped; a blurred copy of the same art fills any spare space.
  const frame = `relative w-full overflow-hidden bg-slate-800/60 ${
    lead ? "aspect-[460/215] md:aspect-[2/3] md:rounded-xl" : "aspect-[460/215]"
  } ${variant === "alternative" ? "sm:rounded-lg" : ""}`;
  const portrait = art === "portrait" && artwork.portrait;
  const picture = (img: React.ReactElement) => (
    <picture className="absolute inset-0 block">
      {portrait && <source media="(min-width: 768px)" srcSet={artwork.portrait!} />}
      {img}
    </picture>
  );
  const cover =
    art === "broken" || !artwork.cover ? (
      <div
        className={`${frame} flex items-center justify-center p-6 text-center text-sm font-medium text-slate-400`}
      >
        {item.name} · cover unavailable
      </div>
    ) : (
      <div className={frame}>
        {picture(
          <img
            src={artwork.cover}
            alt=""
            aria-hidden
            className="h-full w-full scale-110 object-cover opacity-40 blur-2xl"
          />,
        )}
        {picture(
          <img
            src={artwork.cover}
            alt={item.name}
            onError={() =>
              setArt((current) =>
                current === "portrait" && artwork.portrait ? "header" : "broken",
              )
            }
            loading={lead ? "eager" : "lazy"}
            className="h-full w-full object-contain"
          />,
        )}
      </div>
    );
  const storeButtons = links.map((link, index) => (
    <a
      key={link.provider}
      href={link.url}
      onClick={() => track("store_opened")}
      target="_blank"
      rel="noopener noreferrer"
      className={`whitespace-nowrap rounded-full px-4 py-2 text-sm font-medium transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 ${
        // Only the lead pick gets the filled accent, so the page has one primary action.
        lead && index === 0
          ? "bg-indigo-600 text-slate-50 hover:bg-indigo-500"
          : "text-slate-200 ring-1 ring-slate-700 hover:bg-slate-800"
      }`}
    >
      {storeLabel(link.provider)}
    </a>
  ));
  return (
    <article
      ref={card}
      data-testid="decision-card"
      data-run-id={runId}
      data-impression-id={item.impression_id}
      data-variant={variant}
      className={`overflow-hidden ${
        lead
          ? "rounded-3xl bg-slate-900/70 ring-1 ring-slate-800 md:grid md:grid-cols-[14rem_minmax(0,1fr)] md:items-start"
          : variant === "alternative"
            ? "rounded-2xl ring-1 ring-slate-800/80 sm:grid sm:grid-cols-[11rem_minmax(0,1fr)] sm:items-start"
            : "rounded-2xl ring-1 ring-slate-800/80"
      }`}
    >
      <div className={lead ? "md:p-6 md:pr-0" : variant === "alternative" ? "sm:p-4 sm:pr-0" : ""}>
        {store ? (
          <a
            href={store}
            onClick={() => track("store_opened")}
            target="_blank"
            rel="noopener noreferrer"
            tabIndex={-1}
            aria-hidden="true"
            className="block"
          >
            {cover}
          </a>
        ) : (
          cover
        )}
      </div>
      <div className={`space-y-4 ${lead ? "p-6 md:p-8" : "p-4"}`}>
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {platforms.length > 0 && (
              <span className="text-slate-400">{platforms.join(" · ")}</span>
            )}
            <span className={`rounded-full px-2.5 py-0.5 ${POOL_CHIP[item.pool]}`}>
              {libraryLabel}
            </span>
            {stateChip && (
              <span className="rounded-full bg-slate-800 px-2 py-0.5 text-slate-300">
                {stateChip}
              </span>
            )}
          </div>
          <h3
            tabIndex={-1}
            className={`font-semibold tracking-tight text-slate-50 [overflow-wrap:anywhere] focus:outline-none ${
              lead ? "text-2xl md:text-4xl" : variant === "compact" ? "text-base" : "text-lg"
            }`}
          >
            {item.name}
          </h3>
          <p
            className={`max-w-prose text-slate-300 ${lead ? "text-base leading-relaxed" : "text-sm"}`}
          >
            {reason}
          </p>
          {typeof e.risk === "string" && e.risk && (
            <p className="text-sm text-amber-200">Consider: {e.risk}</p>
          )}
        </div>
        <ContextAssessments assessments={item.context_assessments} />
        <details
          className="group/why text-sm text-slate-400"
          onToggle={(event) => {
            if (event.currentTarget.open) track("why_opened");
          }}
        >
          <summary className="w-fit cursor-pointer list-none rounded px-1 text-slate-500 before:mr-1.5 before:inline-block before:transition-transform before:duration-200 before:content-['›'] hover:text-slate-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 group-open/why:before:rotate-90 [&::-webkit-details-marker]:hidden">
            Why this pick
          </summary>
          <div className="mt-2 max-w-prose space-y-2">
            {extraReasons.length > 0 && (
              <ul className="list-disc space-y-1 pl-5">
                {extraReasons.map((r, index) => (
                  <li key={index}>{r}</li>
                ))}
              </ul>
            )}
            {titles.length > 0 && <p>Based on: {titles.join(", ")}.</p>}
            {strength && <p>{strength}</p>}
            {(coverage !== null || catalogIdentity) && (
              <details>
                <summary className="cursor-pointer">Advanced details</summary>
                {coverage !== null && (
                  <p className="mt-2">Catalog data covers {coverage}% of this evidence.</p>
                )}
                {catalogIdentity && <CatalogIdentityDetails identity={catalogIdentity} />}
              </details>
            )}
          </div>
        </details>
        {played && !steamLibrary && (
          <p className="text-xs text-slate-500">
            Current access on {consoles.join(" or ")} isn&apos;t verified. Check the listed edition
            before buying.
          </p>
        )}
        {scope && valid ? (
          <DecisionFeedback
            runId={runId}
            impressionId={item.impression_id}
            appId={item.app_id}
            ownership={item.pool}
            scope={scope}
            events={events}
            onDismiss={onDismiss}
            leadingAction={storeButtons}
            moreOptions={
              <details
                className="group/correct text-sm"
                onToggle={(event) => {
                  if (event.currentTarget.open) setEditing(true);
                }}
              >
                <summary className="cursor-pointer list-none font-medium text-slate-200 before:mr-2 before:inline-block before:transition-transform before:content-['›'] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 group-open/correct:before:rotate-90 [&::-webkit-details-marker]:hidden">
                  Correct this game or exclude it
                </summary>
                {editing && (
                  <div className="mt-2">
                    <GameStateEditor appId={item.app_id} scope={scope} onSaved={onInputsChanged} />
                  </div>
                )}
              </details>
            }
          />
        ) : (
          links.length > 0 && <div className="flex flex-wrap gap-2">{storeButtons}</div>
        )}
        {telemetryError && (
          <p className="text-xs text-slate-500">
            Some interactions couldn&apos;t be recorded. Store links still work.
          </p>
        )}
      </div>
    </article>
  );
}
