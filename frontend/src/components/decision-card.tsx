/* eslint-disable @next/next/no-img-element -- Steam covers use a fixed public asset URL and a local fallback. */
"use client";
import { useState } from "react";
import type { RunItem } from "@/lib/decision-api";
import { ContextAssessments } from "./decision-context";
// U4 attaches attributable feedback here. Saved identities and the originating
// view's callback remain available; no client rank/score/reason is submitted.
export interface DecisionCardProps {
  item: RunItem;
  runId: string;
  onInputsChanged?: () => void;
}
export function DecisionCard({ item, runId }: DecisionCardProps) {
  const [broken, setBroken] = useState(false);
  const valid = Number.isSafeInteger(item.app_id) && item.app_id > 0;
  const store = valid ? `https://store.steampowered.com/app/${item.app_id}` : null;
  const e = item.explanation;
  const coverage =
    typeof e.coverage === "number" &&
    Number.isFinite(e.coverage) &&
    e.coverage >= 0 &&
    e.coverage <= 1
      ? e.coverage
      : null;
  const cover =
    broken || !valid ? (
      <div className="flex aspect-[460/215] items-center justify-center bg-slate-900 p-4 text-slate-400">
        {item.name} · cover unavailable
      </div>
    ) : (
      <img
        src={`https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/${item.app_id}/header.jpg`}
        alt={item.name}
        onError={() => setBroken(true)}
        loading="lazy"
        className="aspect-[460/215] w-full object-cover"
      />
    );
  return (
    <article
      data-testid="decision-card"
      data-run-id={runId}
      data-impression-id={item.impression_id}
      className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-950"
    >
      {/* eslint-disable @next/next/no-img-element */}
      {store ? (
        <a
          href={store}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Check ${item.name} on Steam`}
        >
          {cover}
        </a>
      ) : (
        cover
      )}
      <div className="space-y-3 p-5">
        <p className="text-xs text-indigo-300">{item.ownership_label}</p>
        <h3 className="text-xl font-semibold text-white">{item.name}</h3>
        <p className="text-sm text-slate-200">{item.shown_reason}</p>
        {typeof e.risk === "string" && e.risk && (
          <p className="text-sm text-amber-200">Consider: {e.risk}</p>
        )}
        <p className="text-xs text-slate-400">
          {coverage === null
            ? "Source coverage unknown."
            : `Source coverage: ${Math.round(coverage * 100)}%.`}{" "}
          Coverage describes available evidence, not your chance of enjoying the game.
        </p>
        {typeof e.strength === "string" &&
          ["supported", "limited", "unknown"].includes(e.strength) && (
            <p className="text-xs text-slate-400">Evidence support: {e.strength}.</p>
          )}
        <details className="text-sm text-slate-400">
          <summary className="cursor-pointer">Why this suggestion</summary>
          <ul className="mt-2 space-y-1">
            {item.reasons.map((reason, index) => (
              <li key={index}>{reason}</li>
            ))}
          </ul>
          {typeof e.source_count === "number" && (
            <p>
              {e.source_count} supporting sources;{" "}
              {typeof e.observed_title_count === "number" ? e.observed_title_count : "unknown"}{" "}
              observed titles.
            </p>
          )}
          <ContextAssessments assessments={item.context_assessments} />
        </details>
        {store && (
          <a
            href={store}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-block rounded bg-slate-800 px-3 py-2 text-sm text-white"
          >
            Check on Steam
          </a>
        )}
      </div>
    </article>
  );
}
