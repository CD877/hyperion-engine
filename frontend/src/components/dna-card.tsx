"use client";
import { ProfileEvidence } from "./profile-evidence";
import type { EvidenceProfile } from "@/lib/profile-api";
import { cn } from "@/lib/utils";
export function GamerDNACard({
  profile,
  timezone = null,
  className,
}: {
  profile: EvidenceProfile;
  timezone?: string | null;
  className?: string;
}) {
  return (
    <section
      className={cn(
        "w-full rounded-2xl bg-gradient-to-br from-indigo-500/30 via-violet-500/20 to-transparent p-px shadow-2xl shadow-indigo-950/50",
        className,
      )}
    >
      <div className="rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950 p-6">
        <ProfileEvidence profile={profile} timezone={timezone} />
      </div>
    </section>
  );
}
