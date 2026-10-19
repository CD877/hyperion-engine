"use client";

import { motion } from "framer-motion";
import { useState } from "react";

import { addExclusion, ApiError, narrateRecommendation, type Recommendation } from "@/lib/api";
import { catalogArtwork, catalogLinks, catalogPlatforms, storeLabel } from "@/lib/catalog-display";
import { cn } from "@/lib/utils";

const fadeUp = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.35, ease: "easeOut" } },
};

function formatHours(h: number | null): string | null {
  if (h == null) return null;
  if (h < 1) return "<1h main";
  return `${Math.round(h)}h main`;
}

export function RecommendationCard({
  rec,
  index = 0,
  className,
  onExclude,
  mode,
}: {
  rec: Recommendation;
  index?: number;
  className?: string;
  /**
   * Called after the user successfully marks this game as played elsewhere.
   * Parent typically uses this to remove the card from the visible list
   * without a full refetch (the next refetch will exclude it anyway via
   * the backend retrieval filter).
   */
  onExclude?: (app_id: number) => void;
  /**
   * Recommendation mode this card came from — needed by the narrate endpoint.
   * Optional because legacy callers may not pass it; "Tell me more" hides
   * itself when missing.
   */
  mode?: "similar" | "playstyle" | "mood";
}) {
  const [coverBroken, setCoverBroken] = useState(false);
  const [excluding, setExcluding] = useState(false);
  const [excludeError, setExcludeError] = useState<string | null>(null);
  const [narrative, setNarrative] = useState<string | null>(null);
  const [narrating, setNarrating] = useState(false);
  const [narrateError, setNarrateError] = useState<string | null>(null);

  const hoursLabel = formatHours(rec.hltb_main_hours);
  const artwork = catalogArtwork(rec);
  const links = catalogLinks(rec);
  const platforms = catalogPlatforms(rec);

  async function handleExclude(platform: string) {
    if (excluding) return;
    setExcluding(true);
    setExcludeError(null);
    try {
      await addExclusion(rec.app_id, { platform });
      onExclude?.(rec.app_id);
    } catch (e) {
      setExcludeError(e instanceof ApiError ? e.message : "Couldn't save");
      setExcluding(false);
    }
  }

  async function handleNarrate() {
    if (narrating || narrative || !mode) return;
    setNarrating(true);
    setNarrateError(null);
    try {
      const res = await narrateRecommendation(rec, mode);
      setNarrative(res.narrative);
    } catch (e) {
      if (e instanceof ApiError && e.status === 503) {
        setNarrateError("Narrator unavailable on this deployment.");
      } else {
        setNarrateError(e instanceof ApiError ? e.message : "Couldn't load narration");
      }
    } finally {
      setNarrating(false);
    }
  }

  return (
    <motion.article
      variants={fadeUp}
      initial="hidden"
      animate="show"
      transition={{ delay: 0.04 * index }}
      className={cn("group", className)}
    >
      <div className="h-full rounded-2xl bg-gradient-to-br from-indigo-500/20 via-violet-500/10 to-transparent p-px shadow-xl shadow-indigo-950/40 transition-shadow group-hover:shadow-indigo-950/60">
        <div className="flex h-full flex-col overflow-hidden rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950">
          {/* cover */}
          <div className="relative aspect-[460/215] w-full overflow-hidden bg-slate-900">
            {coverBroken || !artwork.cover ? (
              <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-slate-800 to-indigo-950 p-6 text-center text-sm font-medium text-slate-300">
                {rec.name} · cover unavailable
              </div>
            ) : (
              // Sourced public artwork can use provider CDNs; a local fallback handles missing images.
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={artwork.cover}
                alt=""
                loading="lazy"
                onError={() => setCoverBroken(true)}
                className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
              />
            )}
          </div>

          {/* body */}
          <div className="flex flex-1 flex-col gap-3 p-4">
            <header className="space-y-1">
              {platforms.length > 0 && (
                <p className="text-xs text-slate-400">{platforms.join(" · ")}</p>
              )}
              <h3 className="line-clamp-2 text-sm font-semibold leading-snug text-white">
                {rec.name}
              </h3>
              {hoursLabel && (
                <p className="text-[11px] uppercase tracking-wider text-slate-500">{hoursLabel}</p>
              )}
            </header>

            {rec.reasons.length > 0 && (
              <ul className="space-y-1.5 text-xs text-slate-300">
                {rec.reasons.map((r, i) => (
                  <li key={`${i}-${r}`} className="flex gap-2">
                    <span
                      aria-hidden
                      className="mt-[6px] h-1 w-1 shrink-0 rounded-full bg-indigo-400"
                    />
                    <span className="leading-snug">{r}</span>
                  </li>
                ))}
              </ul>
            )}

            {rec.tags.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-1">
                {rec.tags.slice(0, 4).map((t) => (
                  <span
                    key={t}
                    className="rounded bg-slate-800/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-400 ring-1 ring-inset ring-slate-700/60"
                  >
                    {t}
                  </span>
                ))}
              </div>
            )}

            {/* "Tell me more" — Pro narrative. Hides when no mode (legacy
                caller) or when narrator is unavailable on this deployment. */}
            {mode && (
              <div className="space-y-1.5">
                {!narrative && !narrateError && (
                  <button
                    onClick={handleNarrate}
                    disabled={narrating}
                    className="text-[11px] font-medium text-indigo-400 transition hover:text-indigo-300 disabled:opacity-50"
                  >
                    {narrating ? "Thinking…" : "Tell me more →"}
                  </button>
                )}
                {narrative && (
                  <p className="rounded-md bg-indigo-500/5 px-2.5 py-2 text-xs leading-relaxed text-slate-300 ring-1 ring-inset ring-indigo-500/20">
                    {narrative}
                  </p>
                )}
                {narrateError && <p className="text-[11px] text-amber-300/80">{narrateError}</p>}
              </div>
            )}

            {/* "Why?" — collapsible structured score breakdown. Only renders
                when the response carries explanation data (every mode does
                today, but the optional shape lets cold-start paths skip it). */}
            {rec.explanation && (
              <details className="text-[11px]">
                <summary className="cursor-pointer list-none text-slate-500 transition hover:text-slate-300">
                  Why this pick?
                </summary>
                <div className="mt-1.5 space-y-1.5">
                  {/* Top 3 weighted contributions sorted descending. */}
                  {[...rec.explanation.contributions]
                    .sort((a, b) => b.weighted - a.weighted)
                    .slice(0, 3)
                    .map((c) => (
                      <div key={c.name} className="flex items-center gap-2">
                        <span className="flex-1 truncate text-slate-400">{c.label}</span>
                      </div>
                    ))}
                  {/* Adjustments that actually fired (genre alignment, dropped
                      curve, timing). Skip no-ops to keep this terse. */}
                  {rec.explanation.adjustments
                    .filter((a) => a.applied)
                    .map((a) => (
                      <div key={a.name} className="flex items-center gap-2 text-amber-300/80">
                        <span className="flex-1 truncate">{a.reason}</span>
                        <span className="tabular-nums">×{a.factor.toFixed(2)}</span>
                      </div>
                    ))}
                </div>
              </details>
            )}

            {links.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {links.map((link) => (
                  <a
                    key={link.provider}
                    href={link.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-lg border border-indigo-500/50 px-3 py-2 text-sm text-indigo-200 hover:bg-indigo-500/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
                  >
                    {storeLabel(link.provider)}
                  </a>
                ))}
              </div>
            )}

            {/* "I've played this elsewhere" — collapses to the platform
                picker on hover so the card stays clean by default. */}
            <div className="mt-auto pt-2">
              {excludeError ? (
                <p className="text-[11px] text-rose-300">{excludeError}</p>
              ) : (
                <details className="group/exclude text-[11px]">
                  <summary className="cursor-pointer list-none text-slate-500 transition hover:text-slate-300">
                    {excluding ? "Saving…" : "I've played this elsewhere"}
                  </summary>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {["PS5", "Xbox", "Switch", "Other"].map((p) => (
                      <button
                        key={p}
                        disabled={excluding}
                        onClick={() => handleExclude(p)}
                        className="rounded bg-slate-800 px-2 py-1 text-[10px] font-medium text-slate-300 ring-1 ring-inset ring-slate-700 transition hover:bg-slate-700 disabled:opacity-50"
                      >
                        {p}
                      </button>
                    ))}
                  </div>
                </details>
              )}
            </div>
          </div>
        </div>
      </div>
    </motion.article>
  );
}
