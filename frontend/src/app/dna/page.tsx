import type { Metadata } from "next";

import { ExclusionsList } from "@/components/exclusions-list";

import { DnaClient } from "./dna-client";

export const metadata: Metadata = {
  title: "Gamer DNA · Hyperion",
  description: "Your playstyle profile, distilled from your Steam library.",
};

export default function DnaPage() {
  return (
    <main className="flex min-h-screen flex-col items-center gap-6 px-4 py-16">
      <DnaClient />
      <ExclusionsList />
    </main>
  );
}
