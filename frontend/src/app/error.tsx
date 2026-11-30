"use client";
import Link from "next/link";
import { buttonClass } from "@/components/ui/button";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-4 px-4 pb-24 pt-16">
      <h1 className="text-3xl font-semibold tracking-tight text-slate-50">Something went wrong.</h1>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => reset()}
          className={buttonClass({ variant: "primary", size: "lg" })}
        >
          Try again
        </button>
        <Link href="/" className={buttonClass({ variant: "quiet", size: "lg" })}>
          Go to the home page
        </Link>
      </div>
    </main>
  );
}
