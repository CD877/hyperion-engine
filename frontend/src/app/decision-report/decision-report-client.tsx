"use client";

import { motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";

import { DecisionCard } from "@/components/decision-card";
import {
  ApiError,
  type DecisionReportResponse,
  type DecisionSection,
  type SourceMode,
  fetchDecisionReport,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type Mode = Exclude<SourceMode, "mixed">;

const MODE_COPY: Record<Mode, { label: string; blurb: string }> = {
  similar: {
    label: "Similar",
    blurb:
      "Decisions anchored to your most-played games — pick what's closest in feel.",
  },
  playstyle: {
    label: "Playstyle",
    blurb:
      "Decisions weighted by your session length, tag taste, and behavioural patterns.",
  },
  mood: {
    label: "Mood",
    blurb:
      "Decisions tuned to what you've been playing recently and when you tend to play.",
  },
};

export function DecisionReportClient() {
  const [mode, setMode] = useState<Mode>("playstyle");
  const [data, setData] = useState<DecisionReportResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);

  const load = useCallback(async (m: Mode) => {
    setLoading(true);
    setError(null);
    setErrorStatus(null);
    try {
      const res = await fetchDecisionReport(m, 5);
      setData(res);
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.message);
        setErrorStatus(e.status);
      } else if (e instanceof Error) {
        setError(e.message);
      } else {
        setError("Something went wrong.");
      }
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(mode);
  }, [mode, load]);

  return (
    <>
      <motion.header
        initial={{ opacity: 0, y: -6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="space-y-3"
      >
        <p className="text-[10px] font-semibold uppercase tracking-widest text-indigo-400">
          Hyperion · Decision Report
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Play, buy, wait, or skip?
        </h1>
        <p className="max-w-xl text-sm text-slate-400">{MODE_COPY[mode].blurb}</p>
      </motion.header>

      <div
        role="tablist"
        aria-label="Decision mode"
        className="inline-flex w-fit rounded-full bg-slate-900 p-1 ring-1 ring-inset ring-slate-800"
      >
        {(Object.keys(MODE_COPY) as Mode[]).map((m) => {
          const active = m === mode;
          return (
            <button
              key={m}
              role="tab"
              aria-selected={active}
              onClick={() => setMode(m)}
              className={cn(
                "rounded-full px-4 py-1.5 text-sm font-medium transition",
                active
                  ? "bg-indigo-600 text-white shadow-md shadow-indigo-950/50"
                  : "text-slate-400 hover:text-slate-200",
              )}
            >
              {MODE_COPY[m].label}
            </button>
          );
        })}
      </div>

      {loading && <LoadingGrid />}

      {!loading && error && (
        <ErrorState message={error} status={errorStatus} onRetry={() => load(mode)} />
      )}

      {!loading && !error && data && (
        <>
          {data.notes.length > 0 && (
            <ul
              data-testid="notes-banner"
              className="space-y-1 rounded-lg border border-amber-500/20 bg-amber-500/5 p-3 text-xs text-amber-200"
            >
              {data.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}

          <SectionsOrEmptyState sections={data.sections} />
        </>
      )}
    </>
  );
}

/**
 * Renders non-empty sections only; falls back to a single empty-state block
 * when *every* section is empty. The PR spec is explicit: don't render
 * "No items in this bucket" placeholder copy — empty sections shouldn't
 * exist on screen at all.
 */
function SectionsOrEmptyState({ sections }: { sections: DecisionSection[] }) {
  const nonEmpty = sections.filter((s) => s.items.length > 0);

  if (nonEmpty.length === 0) {
    return (
      <p
        data-testid="all-empty-state"
        className="rounded-lg border border-slate-800 bg-slate-900/40 p-6 text-sm text-slate-400"
      >
        No decisions ready yet. Sync your Steam library or try a different mode
        — this run produced no actionable picks.
      </p>
    );
  }

  return (
    <div className="space-y-12" data-testid="sections">
      {nonEmpty.map((section) => (
        <section
          key={section.verdict}
          data-testid={`section-${section.verdict}`}
          className="space-y-4"
        >
          <header className="space-y-1">
            <h2 className="text-lg font-semibold tracking-tight text-white">
              {section.label}
            </h2>
            <p className="text-sm text-slate-400">{section.description}</p>
          </header>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {section.items.map((item, i) => (
              <DecisionCard
                key={`${section.verdict}-${item.app_id}`}
                item={item}
                index={i}
              />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

function LoadingGrid() {
  return (
    <div className="space-y-12">
      {Array.from({ length: 2 }).map((_, sec) => (
        <section key={sec} className="space-y-4">
          <div className="h-5 w-40 animate-pulse rounded bg-slate-800/70" />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <div
                key={i}
                className="h-[420px] animate-pulse rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950 ring-1 ring-inset ring-slate-800"
              />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

function ErrorState({
  message,
  status,
  onRetry,
}: {
  message: string;
  status: number | null;
  onRetry: () => void;
}) {
  const needsAuth = status === 401 || status === 403;
  const needsProfile = status === 404;
  const overQuota = status === 429;

  return (
    <div className="rounded-xl border border-rose-500/20 bg-rose-500/5 p-5 text-sm">
      <p className="font-medium text-rose-200">{message}</p>
      {needsAuth && (
        <p className="mt-2 text-rose-300/80">
          Sign in with Steam, then come back to this page.
        </p>
      )}
      {needsProfile && (
        <p className="mt-2 text-rose-300/80">
          Your profile hasn&rsquo;t been computed yet. Sync your Steam library first.
        </p>
      )}
      {overQuota && (
        <p className="mt-2 text-rose-300/80">
          Daily refresh limit hit — try again tomorrow or upgrade for unlimited.
        </p>
      )}
      <button
        onClick={onRetry}
        className="mt-3 rounded-md bg-rose-500/20 px-3 py-1 text-xs font-medium text-rose-100 ring-1 ring-inset ring-rose-500/30 transition hover:bg-rose-500/30"
      >
        Retry
      </button>
    </div>
  );
}
