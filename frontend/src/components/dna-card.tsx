"use client";

import { motion } from "framer-motion";

import { cn } from "@/lib/utils";

export interface GamerProfile {
  name: string;
  archetype: string;
  tagline: string;
  stats: {
    gamesOwned: number;
    totalHours: number;
    avgCompletion: number;
    avgSessionHours: number;
  };
  traits: { label: string; score: number }[];
  topGenres: string[];
}

export const DEMO_PROFILE: GamerProfile = {
  name: "Dennie",
  archetype: "The Completionist",
  tagline: "A methodical explorer who leaves no stone unturned.",
  stats: {
    gamesOwned: 847,
    totalHours: 4218,
    avgCompletion: 68,
    avgSessionHours: 3.2,
  },
  traits: [
    { label: "Explorer", score: 82 },
    { label: "Completionist", score: 71 },
    { label: "Deep Dives", score: 76 },
    { label: "Story-Driven", score: 54 },
    { label: "Solo Focus", score: 57 },
  ],
  topGenres: ["RPG", "Strategy", "Action", "Puzzle"],
};

const container = {
  hidden: {},
  show: { transition: { staggerChildren: 0.07, delayChildren: 0.3 } },
};

const fadeUp = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.4, ease: "easeOut" } },
};

function TraitBar({ label, score, index }: { label: string; score: number; index: number }) {
  return (
    <motion.div variants={fadeUp} className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-slate-300">{label}</span>
        <span className="tabular-nums text-slate-400">{score}%</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-800">
        <motion.div
          className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500"
          initial={{ width: 0 }}
          animate={{ width: `${score}%` }}
          transition={{ duration: 0.7, delay: 0.45 + index * 0.07, ease: "easeOut" }}
        />
      </div>
    </motion.div>
  );
}

export function GamerDNACard({
  profile = DEMO_PROFILE,
  className,
}: {
  profile?: GamerProfile;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.97, y: 16 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
      className={cn("w-full max-w-sm", className)}
    >
      {/* gradient border shell */}
      <div className="rounded-2xl bg-gradient-to-br from-indigo-500/30 via-violet-500/20 to-transparent p-px shadow-2xl shadow-indigo-950/50">
        <div className="rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950 p-6">
          <motion.div variants={container} initial="hidden" animate="show" className="space-y-5">
            {/* header */}
            <motion.div variants={fadeUp} className="space-y-1">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-indigo-400">
                Hyperion · Gamer DNA
              </p>
              <h2 className="text-2xl font-bold tracking-tight text-white">{profile.name}</h2>
              <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-500/10 px-3 py-1 ring-1 ring-inset ring-indigo-500/30">
                <span className="text-sm font-semibold text-indigo-300">{profile.archetype}</span>
              </div>
            </motion.div>

            {/* divider */}
            <motion.div variants={fadeUp} className="h-px bg-slate-800" />

            {/* stats row */}
            <motion.div
              variants={fadeUp}
              className="grid grid-cols-3 divide-x divide-slate-800 text-center"
            >
              <div className="pr-3">
                <p className="text-lg font-bold text-white tabular-nums">
                  {profile.stats.gamesOwned.toLocaleString()}
                </p>
                <p className="text-[10px] text-slate-500">Games</p>
              </div>
              <div className="px-3">
                <p className="text-lg font-bold text-white tabular-nums">
                  {profile.stats.totalHours.toLocaleString()}h
                </p>
                <p className="text-[10px] text-slate-500">Total hrs</p>
              </div>
              <div className="pl-3">
                <p className="text-lg font-bold text-white tabular-nums">
                  {profile.stats.avgCompletion}%
                </p>
                <p className="text-[10px] text-slate-500">Completion</p>
              </div>
            </motion.div>

            {/* divider */}
            <motion.div variants={fadeUp} className="h-px bg-slate-800" />

            {/* trait bars */}
            <motion.div variants={container} className="space-y-3">
              <motion.p
                variants={fadeUp}
                className="text-[10px] font-semibold uppercase tracking-widest text-slate-500"
              >
                Playstyle DNA
              </motion.p>
              {profile.traits.map((t, i) => (
                <TraitBar key={t.label} label={t.label} score={t.score} index={i} />
              ))}
            </motion.div>

            {/* divider */}
            <motion.div variants={fadeUp} className="h-px bg-slate-800" />

            {/* genres */}
            <motion.div variants={fadeUp} className="space-y-2">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                Top genres
              </p>
              <div className="flex flex-wrap gap-1.5">
                {profile.topGenres.map((g) => (
                  <span
                    key={g}
                    className="rounded-md bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-300 ring-1 ring-inset ring-slate-700"
                  >
                    {g}
                  </span>
                ))}
              </div>
            </motion.div>

            {/* tagline */}
            <motion.p
              variants={fadeUp}
              className="text-sm italic leading-relaxed text-slate-400"
            >
              &ldquo;{profile.tagline}&rdquo;
            </motion.p>

            {/* footer */}
            <motion.p
              variants={fadeUp}
              className="text-[10px] text-slate-600"
            >
              hyperion.gg/dna/{profile.name.toLowerCase()}
            </motion.p>
          </motion.div>
        </div>
      </div>
    </motion.div>
  );
}
