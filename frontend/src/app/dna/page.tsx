import type { Metadata } from "next";
import { ExclusionsList } from "@/components/exclusions-list";
import { GogPanel } from "@/components/gog-panel";
import { SyncPanel } from "@/components/sync-panel";
import { PlaystationPanel } from "@/components/playstation-panel";
import { XboxPanel } from "@/components/xbox-panel";
import { DnaClient } from "./dna-client";
export const metadata: Metadata = {
  title: "Your gaming profile · Hyperion",
  description: "Your connected gaming history, strongest interests, and preferences.",
};
export default function DnaPage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col px-4 pb-24 pt-12">
      <DnaClient>
        <section id="accounts" aria-label="Connected accounts" className="scroll-mt-6 space-y-4">
          <h2 className="text-xl font-semibold text-slate-50">Connected accounts</h2>
          <SyncPanel context="profile" />
          <PlaystationPanel />
          <XboxPanel />
          <GogPanel />
        </section>
        <details className="group rounded-2xl border border-slate-800/80">
          <summary className="cursor-pointer rounded-2xl px-5 py-4 text-xl font-semibold text-slate-50 transition-colors duration-200 hover:bg-slate-900/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background">
            Games you’ve excluded
          </summary>
          <ExclusionsList />
        </details>
      </DnaClient>
    </main>
  );
}
