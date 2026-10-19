import { GogPanel } from "@/components/gog-panel";
import { PlaystationPanel } from "@/components/playstation-panel";
import { SyncPanel } from "@/components/sync-panel";
import { XboxPanel } from "@/components/xbox-panel";
export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col gap-8 px-4 py-12">
      <header className="space-y-3">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-100 sm:text-4xl">
          Choose what to play next
        </h1>
        <p className="max-w-[70ch] text-slate-400">
          Hyperion reads your connected gaming history across Steam, PlayStation, Xbox and GOG, then
          suggests what to play next. Your preferences refine the picks.
        </p>
      </header>
      <SyncPanel />
      <section aria-label="Connect more platforms" className="space-y-4">
        <h2 className="text-lg font-semibold text-slate-100">Connect more platforms</h2>
        <PlaystationPanel />
        <XboxPanel />
        <GogPanel />
      </section>
    </main>
  );
}
