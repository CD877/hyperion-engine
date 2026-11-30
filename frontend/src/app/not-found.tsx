import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-4 px-4 pb-24 pt-16">
      <h1 className="text-3xl font-semibold tracking-tight text-slate-50">
        This page doesn&apos;t exist.
      </h1>
      <Link
        href="/"
        className="inline-block rounded-full bg-indigo-600 px-6 py-3 text-sm font-semibold text-slate-50 hover:bg-indigo-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300"
      >
        Go to the home page
      </Link>
    </main>
  );
}
