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
      id="dna-card"
      aria-label="What Hyperion understands about you"
      className={cn(
        "w-full rounded-2xl border border-slate-800 bg-slate-900 p-5 sm:p-6",
        className,
      )}
    >
      <ProfileEvidence profile={profile} timezone={timezone} />
    </section>
  );
}
