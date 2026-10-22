import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { SyncPanel } from "@/components/sync-panel";

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-16 px-4 pb-24 pt-16 sm:pt-24">
      <section className="space-y-6">
        <h1 className="max-w-[18ch] text-4xl font-semibold tracking-tight text-slate-50 sm:text-5xl">
          What should you play tonight?
        </h1>
        <p className="max-w-[52ch] text-lg leading-relaxed text-slate-400">
          One pick from everything you&apos;ve played on Steam, PlayStation, Xbox and GOG.
        </p>
        <Link
          href="/decision-report"
          className="inline-flex items-center gap-2 rounded-full bg-indigo-600 px-6 py-3 font-semibold text-slate-50 transition-colors duration-200 hover:bg-indigo-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
        >
          Get my pick
          <ArrowRight aria-hidden className="h-4 w-4" />
        </Link>
      </section>
      <section aria-labelledby="home-accounts" className="space-y-4">
        <div className="flex items-baseline justify-between gap-4">
          <h2 id="home-accounts" className="text-sm font-medium text-slate-400">
            Your accounts
          </h2>
          <Link
            href="/dna#accounts"
            className="rounded text-sm text-slate-400 underline-offset-4 hover:text-slate-200 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
          >
            Connect or manage
          </Link>
        </div>
        <SyncPanel />
      </section>
    </main>
  );
}
