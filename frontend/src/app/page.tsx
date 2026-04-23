import Link from "next/link";

import { ApiStatus } from "@/components/api-status";

export default function HomePage() {
  return (
    <main className="container flex min-h-screen flex-col items-center justify-center gap-6 py-16">
      <h1 className="text-5xl font-semibold tracking-tight">Hyperion</h1>
      <p className="max-w-xl text-center text-muted-foreground">
        Playstyle-first game recommendations from your Steam library.
      </p>
      <ApiStatus />
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Link
          href="/recommend"
          className="rounded-full bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-950/50 transition hover:bg-indigo-500"
        >
          Get recommendations →
        </Link>
        <Link
          href="/dna"
          className="rounded-full bg-slate-800/60 px-6 py-2.5 text-sm font-semibold text-slate-200 ring-1 ring-inset ring-slate-700 transition hover:bg-slate-800"
        >
          View Gamer DNA
        </Link>
      </div>
    </main>
  );
}
