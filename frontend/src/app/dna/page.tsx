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
          <h2 className="text-sm font-medium text-slate-400">Connected accounts</h2>
          <SyncPanel context="profile" />
          <PlaystationPanel />
          <XboxPanel />
          <GogPanel />
        </section>
        <details className="rounded-2xl border border-slate-800/80 p-5">
          <summary className="cursor-pointer text-slate-200">Games you’ve excluded</summary>
          <ExclusionsList />
        </details>
      </DnaClient>
    </main>
  );
}
