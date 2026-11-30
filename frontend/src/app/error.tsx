"use client";
import Link from "next/link";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-4 px-4 pb-24 pt-16">
      <h1 className="text-3xl font-semibold tracking-tight text-slate-50">Something went wrong.</h1>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => reset()}
          className="rounded-full bg-indigo-600 px-6 py-3 text-sm font-semibold text-slate-50 hover:bg-indigo-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300"
        >
          Try again
        </button>
        <Link
          href="/"
          className="rounded-full px-4 py-3 text-sm text-slate-300 hover:text-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
        >
          Go to the home page
        </Link>
      </div>
    </main>
  );
}
