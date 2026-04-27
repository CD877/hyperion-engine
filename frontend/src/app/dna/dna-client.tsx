"use client";

import { useEffect, useState } from "react";

import { GamerDNACard, type GamerProfile } from "@/components/dna-card";
import { ApiError, fetchProfile, type ProfileResponse } from "@/lib/api";

/**
 * Map the raw /profile response to the DNA card's display shape.
 *
 * The scalar traits (completionist, difficulty_seeker, etc.) are all 0-1 so
 * they map cleanly to the card's 0-100% bars. For the archetype + tagline we
 * do a tiny rule-based heuristic over the dominant trait values — a more
 * nuanced narrative is Pro-tier LLM territory.
 */
function mapProfile(p: ProfileResponse): GamerProfile {
  // Top-4 genres come from the IDF-weighted fingerprint: generic tags like
  // Singleplayer/Multiplayer are already filtered out at profile-build time.
  const topGenres = Object.entries(p.genre_fingerprint)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4)
    .map(([tag]) => tag);

  const { archetype, tagline } = deriveArchetype(p);

  return {
    name: "Your DNA",
    archetype,
    tagline,
    stats: {
      gamesOwned: p.games_owned,
      totalHours: Math.round(p.total_playtime_minutes / 60),
      avgCompletion: Math.round(p.completionist * 100),
      // Prefer the inferred median (from real unlock clustering) over the
      // 45-min heuristic that powers avg_session_hours.
      avgSessionHours:
        p.inferred_median_session_hours > 0
          ? roundTo(p.inferred_median_session_hours, 1)
          : roundTo(p.avg_session_hours, 1),
    },
    traits: [
      { label: "Completionist", score: Math.round(p.completionist * 100) },
      { label: "Stickiness", score: Math.round(p.stickiness * 100) },
      { label: "Difficulty", score: Math.round(p.difficulty_seeker * 100) },
      // binge_coefficient is unbounded in principle; floor at 0, cap at 2 for a
      // clean 0-100 scale. Above 2 is extreme binge and still renders as 100.
      { label: "Binge", score: Math.min(100, Math.round((p.binge_coefficient / 2) * 100)) },
      { label: "Recency", score: Math.round(p.recency_drift * 100) },
    ],
    topGenres,
  };
}

function roundTo(n: number, decimals: number): number {
  const f = 10 ** decimals;
  return Math.round(n * f) / f;
}

function deriveArchetype(p: ProfileResponse): { archetype: string; tagline: string } {
  if (p.dominant_curve_shape === "rushed") {
    return {
      archetype: "The Rusher",
      tagline: "Front-loads achievements fast. Closes the loop before the game has a chance to drag.",
    };
  }
  if (p.dominant_curve_shape === "dropped") {
    return {
      archetype: "The Sampler",
      tagline: "Quick to try, quick to move on. Breadth over depth.",
    };
  }
  if (p.dominant_curve_shape === "back-loaded") {
    return {
      archetype: "The Lingerer",
      tagline: "Takes the long way round. The late-game is where you show up.",
    };
  }
  if (p.completionist > 0.5) {
    return {
      archetype: "The Completionist",
      tagline: "A methodical explorer who leaves no stone unturned.",
    };
  }
  if (p.binge_coefficient > 1.2) {
    return {
      archetype: "The Binger",
      tagline: "Short sessions, sharp deep-dives. You don't play often, but when you do — you vanish.",
    };
  }
  if (p.stickiness > 0.6) {
    return {
      archetype: "The Deep Player",
      tagline: "Most of your library actually gets played. Rare.",
    };
  }
  return {
    archetype: "The Curator",
    tagline: "A broad library with a clear signal underneath.",
  };
}

export function DnaClient() {
  const [profile, setProfile] = useState<GamerProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      setErrorStatus(null);
      try {
        const raw = await fetchProfile();
        if (!cancelled) setProfile(mapProfile(raw));
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError) {
          setError(e.message);
          setErrorStatus(e.status);
        } else if (e instanceof Error) {
          setError(e.message);
        } else {
          setError("Something went wrong.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) {
    return (
      <div className="h-[620px] w-full max-w-sm animate-pulse rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950 ring-1 ring-inset ring-slate-800" />
    );
  }

  if (error) {
    const needsAuth = errorStatus === 401 || errorStatus === 403;
    const needsProfile = errorStatus === 404;
    return (
      <div className="w-full max-w-sm rounded-xl border border-rose-500/20 bg-rose-500/5 p-5 text-sm">
        <p className="font-medium text-rose-200">{error}</p>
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
      </div>
    );
  }

  if (!profile) return null;
  return <GamerDNACard profile={profile} />;
}
