"use client";

import { motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";

import { RecommendationCard } from "@/components/recommendation-card";
import {
  ApiError,
  recommend as fetchRecommendations,
  type Recommendation,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type Mode = "similar" | "playstyle" | "mood";

const MODE_COPY: Record<Mode, { label: string; blurb: string }> = {
  similar: {
    label: "Similar",
    blurb: "Games that play like your most-played titles.",
  },
  playstyle: {
    label: "Playstyle",
    blurb: "Games that fit your session length, tag taste, and trophy habits.",
  },
  mood: {
    label: "Mood",
    blurb: "Right now, this week — picks that echo what you've been playing lately.",
  },
};

export default function RecommendPage() {
  const [mode, setMode] = useState<Mode>("similar");
  const [data, setData] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);

  const load = useCallback(async (m: Mode) => {
    setLoading(true);
    setError(null);
    setErrorStatus(null);
    try {
      const res = await fetchRecommendations(m, 10);
      setData(res.recommendations);
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.message);
        setErrorStatus(e.status);
      } else if (e instanceof Error) {
        setError(e.message);
      } else {
        setError("Something went wrong.");
      }
      setData([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(mode);
  }, [mode, load]);

  return (
    <main className="mx-auto flex min-h-screen max-w-6xl flex-col gap-8 px-4 py-12">
      <motion.header
        initial={{ opacity: 0, y: -6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="space-y-3"
      >
        <p className="text-[10px] font-semibold uppercase tracking-widest text-indigo-400">
          Hyperion · Recommendations
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Picks for you
        </h1>
        <p className="max-w-xl text-sm text-slate-400">{MODE_COPY[mode].blurb}</p>
      </motion.header>

      <div
        role="tablist"
        aria-label="Recommendation mode"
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

      {!loading && !error && data.length === 0 && (
        <p className="text-sm text-slate-500">No recommendations yet.</p>
      )}

      {!loading && !error && data.length > 0 && (
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {data.map((rec, i) => (
            <RecommendationCard
              key={rec.app_id}
              rec={rec}
              index={i}
              mode={mode}
              onExclude={(app_id) =>
                setData((prev) => prev.filter((r) => r.app_id !== app_id))
              }
            />
          ))}
        </section>
      )}
    </main>
  );
}

function LoadingGrid() {
  return (
    <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {Array.from({ length: 8 }).map((_, i) => (
        <div
          key={i}
          className="h-[340px] animate-pulse rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950 ring-1 ring-inset ring-slate-800"
        />
      ))}
    </section>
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
      <button
        onClick={onRetry}
        className="mt-3 rounded-md bg-rose-500/20 px-3 py-1 text-xs font-medium text-rose-100 ring-1 ring-inset ring-rose-500/30 transition hover:bg-rose-500/30"
      >
        Retry
      </button>
    </div>
  );
}
