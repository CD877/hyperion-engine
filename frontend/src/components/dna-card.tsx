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
      className={cn("w-full", className)}
    >
      <ProfileEvidence profile={profile} timezone={timezone} />
    </section>
  );
}
