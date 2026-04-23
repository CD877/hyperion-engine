"use client";

import { motion } from "framer-motion";
import { useState } from "react";

import type { Recommendation } from "@/lib/api";
import { cn } from "@/lib/utils";

const fadeUp = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.35, ease: "easeOut" } },
};

function scorePercent(score: number): number {
  return Math.round(Math.max(0, Math.min(1, score)) * 100);
}

function formatHours(h: number | null): string | null {
  if (h == null) return null;
  if (h < 1) return "<1h main";
  return `${Math.round(h)}h main`;
}

export function RecommendationCard({
  rec,
  index = 0,
  className,
}: {
  rec: Recommendation;
  index?: number;
  className?: string;
}) {
  const [coverBroken, setCoverBroken] = useState(false);
  const percent = scorePercent(rec.score);
  const hoursLabel = formatHours(rec.hltb_main_hours);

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
            {coverBroken ? (
              <div className="flex h-full w-full items-center justify-center text-xs uppercase tracking-widest text-slate-600">
                no cover
              </div>
            ) : (
              // Steam covers aren't in next.config image domains; plain img keeps the build simple.
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={rec.cover_url}
                alt=""
                loading="lazy"
                onError={() => setCoverBroken(true)}
                className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
              />
            )}
            {/* score badge */}
            <div className="absolute right-2 top-2 rounded-md bg-slate-950/80 px-2 py-1 text-[11px] font-semibold tabular-nums text-indigo-300 ring-1 ring-inset ring-indigo-500/30 backdrop-blur">
              {percent}% match
            </div>
          </div>

          {/* body */}
          <div className="flex flex-1 flex-col gap-3 p-4">
            <header className="space-y-1">
              <h3 className="line-clamp-2 text-sm font-semibold leading-snug text-white">
                {rec.name}
              </h3>
              {hoursLabel && (
                <p className="text-[11px] uppercase tracking-wider text-slate-500">
                  {hoursLabel}
                </p>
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
              <div className="mt-auto flex flex-wrap gap-1 pt-1">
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
          </div>
        </div>
      </div>
    </motion.article>
  );
}
