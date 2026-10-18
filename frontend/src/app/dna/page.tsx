import type { Metadata } from "next";
import { ExclusionsList } from "@/components/exclusions-list";
import { SyncPanel } from "@/components/sync-panel";
import { PlaystationPanel } from "@/components/playstation-panel";
import { DnaClient } from "./dna-client";
export const metadata: Metadata = {
  title: "Your evidence profile · Hyperion",
  description:
    "Review what Hyperion knows from your Steam history, what it doesn't know, and your preferences.",
};
export default function DnaPage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col px-4 py-12">
      <DnaClient>
        <PlaystationPanel />
        <ExclusionsList />
        <SyncPanel context="profile" />
      </DnaClient>
    </main>
  );
}
