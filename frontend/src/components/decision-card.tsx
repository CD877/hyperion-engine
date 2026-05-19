"use client";

import { motion } from "framer-motion";
import { useCallback, useState } from "react";

import {
  ApiError,
  type DecisionItem,
  type UserAction,
  type Verdict,
  submitFeedback,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const fadeUp = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.35, ease: "easeOut" } },
};

const VERDICT_BADGE: Record<Verdict, { label: string; tone: string }> = {
  PLAY_NEXT: { label: "Play next", tone: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30" },
  BUY_OR_WISHLIST: { label: "Buy / wishlist", tone: "bg-indigo-500/15 text-indigo-300 ring-indigo-500/30" },
  // User-facing rename: backend enum stays WAIT_FOR_SALE for stability
  // (feedback rows + analytics). "Wishlist for later" is honest — we have no
  // Steam price intel to claim sale knowledge.
  WAIT_FOR_SALE: { label: "Wishlist for later", tone: "bg-amber-500/15 text-amber-200 ring-amber-500/30" },
  LIKELY_BOUNCE: { label: "Likely skip", tone: "bg-rose-500/15 text-rose-200 ring-rose-500/30" },
  ALREADY_PLAYED_RISK: { label: "Played elsewhere?", tone: "bg-slate-500/15 text-slate-200 ring-slate-500/30" },
};

const CONFIDENCE_LABEL: Record<DecisionItem["confidence"], string> = {
  HIGH: "High confidence",
  MEDIUM: "Medium confidence",
  LOW: "Low confidence",
};

interface FeedbackButton {
  action: UserAction;
  label: string;
  tone: string;
}

const TONE_POSITIVE =
  "bg-emerald-500/10 text-emerald-200 ring-emerald-500/30 hover:bg-emerald-500/20";
const TONE_NEGATIVE =
  "bg-rose-500/10 text-rose-200 ring-rose-500/30 hover:bg-rose-500/20";
const TONE_NEUTRAL =
  "bg-indigo-500/10 text-indigo-200 ring-indigo-500/30 hover:bg-indigo-500/20";
const TONE_MUTED =
  "bg-slate-700/30 text-slate-300 ring-slate-600/40 hover:bg-slate-700/50";

/**
 * Verdict-specific button sets — each card shows action verbs that match
 * the user's actual intent for that bucket. The full `UserAction` enum is
 * still accepted by the API; this is purely a UI mapping. Labels are
 * exported via `FEEDBACK_BUTTONS_BY_VERDICT` so tests can assert against
 * them without duplicating strings.
 */
export const FEEDBACK_BUTTONS_BY_VERDICT: Record<Verdict, FeedbackButton[]> = {
  PLAY_NEXT: [
    { action: "played", label: "Playing tonight", tone: TONE_POSITIVE },
    { action: "not_interested", label: "Not feeling it", tone: TONE_MUTED },
  ],
  BUY_OR_WISHLIST: [
    { action: "wishlisted", label: "Wishlist", tone: TONE_POSITIVE },
    { action: "not_interested", label: "Not for me", tone: TONE_MUTED },
    { action: "already_played_elsewhere", label: "Already played elsewhere", tone: TONE_NEUTRAL },
  ],
  WAIT_FOR_SALE: [
    { action: "wishlisted", label: "Wishlist for later", tone: TONE_POSITIVE },
    { action: "not_interested", label: "Skip", tone: TONE_MUTED },
  ],
  LIKELY_BOUNCE: [
    { action: "good_pick", label: "Good call, skip", tone: TONE_POSITIVE },
    { action: "interested", label: "I'll try anyway", tone: TONE_NEUTRAL },
  ],
  ALREADY_PLAYED_RISK: [
    { action: "already_played_elsewhere", label: "Yes, played", tone: TONE_POSITIVE },
    { action: "interested", label: "No, fresh to me", tone: TONE_NEUTRAL },
  ],
};

function scorePercent(score: number): number {
  return Math.round(Math.max(0, Math.min(1, score)) * 100);
}

function steamStoreUrl(appId: number): string {
  return `https://store.steampowered.com/app/${appId}`;
}

export function DecisionCard({
  item,
  index = 0,
  className,
}: {
  item: DecisionItem;
  index?: number;
  className?: string;
}) {
  const [coverBroken, setCoverBroken] = useState(false);
  const [submitted, setSubmitted] = useState<UserAction | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const badge = VERDICT_BADGE[item.verdict];
  const percent = scorePercent(item.score);
  const buttons = FEEDBACK_BUTTONS_BY_VERDICT[item.verdict];
  const storeUrl = item.app_id ? steamStoreUrl(item.app_id) : null;

  const onAction = useCallback(
    async (action: UserAction) => {
      if (submitting || submitted) return;
      setSubmitting(true);
      setError(null);
      try {
        await submitFeedback({
          app_id: item.app_id ?? null,
          igdb_game_id: item.igdb_game_id ?? null,
          mode: item.source_mode,
          rank: item.rank,
          score: item.score,
          verdict: item.verdict,
          shown_reason: item.why_this_fits,
          user_action: action,
        });
        setSubmitted(action);
      } catch (e) {
        if (e instanceof ApiError) setError(e.message);
        else if (e instanceof Error) setError(e.message);
        else setError("Submission failed.");
      } finally {
        setSubmitting(false);
      }
    },
    [item, submitting, submitted],
  );

  return (
    <motion.article
      variants={fadeUp}
      initial="hidden"
      animate="show"
      transition={{ delay: 0.04 * index }}
      className={cn("group", className)}
      data-testid="decision-card"
      data-verdict={item.verdict}
    >
      <div className="h-full rounded-2xl bg-gradient-to-br from-indigo-500/15 via-violet-500/5 to-transparent p-px shadow-xl shadow-indigo-950/40 transition-shadow group-hover:shadow-indigo-950/60">
        <div className="flex h-full flex-col overflow-hidden rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950">
          {/* cover — clickable when we have a Steam app_id */}
          <CoverArea
            coverUrl={item.cover_url}
            storeUrl={storeUrl}
            name={item.name}
            coverBroken={coverBroken}
            onCoverError={() => setCoverBroken(true)}
            badge={badge}
            percent={percent}
            confidence={item.confidence}
          />

          {/* body */}
          <div className="flex flex-1 flex-col gap-3 p-4">
            <header className="space-y-1">
              <h3 className="line-clamp-2 text-sm font-semibold leading-snug text-white">
                {item.name}
              </h3>
              <p className="text-[10px] uppercase tracking-wider text-slate-500">
                {CONFIDENCE_LABEL[item.confidence]} · {item.source_mode}
              </p>
            </header>

            <p className="text-xs leading-snug text-slate-300">{item.why_this_fits}</p>

            {item.risk && (
              <p className="rounded-md border border-amber-500/20 bg-amber-500/5 px-2 py-1.5 text-[11px] leading-snug text-amber-200">
                Risk: {item.risk}
              </p>
            )}

            {item.best_time_to_play && (
              <p className="text-[11px] text-slate-400">
                <span className="text-slate-500">Best time:</span> {item.best_time_to_play}
              </p>
            )}

            {item.evidence_tags.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {item.evidence_tags.slice(0, 4).map((t) => (
                  <span
                    key={t}
                    className="rounded bg-slate-800/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-400 ring-1 ring-inset ring-slate-700/60"
                  >
                    {t}
                  </span>
                ))}
              </div>
            )}

            {/* Steam store CTA — only when we have an app_id (IGDB-only items
                from the cross-platform path have app_id=null and degrade
                silently here). target="_blank" + rel guards per spec §1. */}
            {storeUrl && (
              <a
                href={storeUrl}
                target="_blank"
                rel="noopener noreferrer"
                data-testid="steam-cta"
                className="inline-flex items-center justify-center gap-1.5 rounded-md bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 ring-1 ring-inset ring-slate-700 transition hover:bg-slate-700"
              >
                View on Steam
                <span aria-hidden className="text-slate-400">↗</span>
              </a>
            )}

            {/* Feedback buttons */}
            <div className="mt-auto flex flex-wrap gap-1.5 pt-2" data-testid="feedback-buttons">
              {submitted ? (
                <p className="text-[11px] text-emerald-400">
                  Recorded: {submitted.replace(/_/g, " ")}
                </p>
              ) : (
                buttons.map(({ action, label, tone }) => (
                  <button
                    key={action}
                    type="button"
                    disabled={submitting}
                    onClick={() => onAction(action)}
                    data-testid={`feedback-${action}`}
                    className={cn(
                      "rounded-md px-2 py-1 text-[11px] font-medium ring-1 ring-inset transition disabled:opacity-50",
                      tone,
                    )}
                  >
                    {label}
                  </button>
                ))
              )}
            </div>
            {error && <p className="text-[11px] text-rose-300">{error}</p>}
          </div>
        </div>
      </div>
    </motion.article>
  );
}

/**
 * Cover area — clickable anchor when we have a Steam store URL, plain div
 * otherwise. Pulled out of the main component so the anchor wrapping is
 * obvious in the markup and the conditional doesn't fork the entire card.
 */
function CoverArea({
  coverUrl,
  storeUrl,
  name,
  coverBroken,
  onCoverError,
  badge,
  percent,
  confidence,
}: {
  coverUrl: string;
  storeUrl: string | null;
  name: string;
  coverBroken: boolean;
  onCoverError: () => void;
  badge: { label: string; tone: string };
  percent: number;
  confidence: DecisionItem["confidence"];
}) {
  const innerCover = (
    <>
      {coverBroken ? (
        <div className="flex h-full w-full items-center justify-center text-xs uppercase tracking-widest text-slate-600">
          no cover
        </div>
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={coverUrl}
          alt={name}
          loading="lazy"
          onError={onCoverError}
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
        />
      )}
      <div className="absolute right-2 top-2 flex flex-col items-end gap-1">
        <span
          className={cn(
            "rounded-md px-2 py-1 text-[10px] font-semibold uppercase tracking-wider ring-1 ring-inset backdrop-blur",
            badge.tone,
          )}
        >
          {badge.label}
        </span>
        <span className="rounded-md bg-slate-950/80 px-2 py-1 text-[11px] font-semibold tabular-nums text-indigo-300 ring-1 ring-inset ring-indigo-500/30 backdrop-blur">
          {percent}% · {confidence}
        </span>
      </div>
    </>
  );

  const baseClasses =
    "relative aspect-[460/215] w-full overflow-hidden bg-slate-900";

  if (storeUrl) {
    return (
      <a
        href={storeUrl}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={`Open ${name} on Steam`}
        data-testid="cover-link"
        className={cn(baseClasses, "block")}
      >
        {innerCover}
      </a>
    );
  }
  return <div className={baseClasses}>{innerCover}</div>;
}
