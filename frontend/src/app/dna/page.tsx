import type { Metadata } from "next";

import { GamerDNACard, DEMO_PROFILE } from "@/components/dna-card";

export const metadata: Metadata = {
  title: "Gamer DNA · Hyperion",
  description: `${DEMO_PROFILE.name} is ${DEMO_PROFILE.archetype} — ${DEMO_PROFILE.tagline}`,
  openGraph: {
    title: `${DEMO_PROFILE.name}'s Gamer DNA`,
    description: DEMO_PROFILE.tagline,
  },
};

export default function DnaPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-8 px-4 py-16">
      <GamerDNACard />
    </main>
  );
}
