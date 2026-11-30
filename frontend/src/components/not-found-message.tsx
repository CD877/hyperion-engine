import Link from "next/link";
import { buttonClass } from "@/components/ui/button";

export function NotFoundMessage() {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-4 px-4 pb-24 pt-16">
      <h1 className="text-3xl font-semibold tracking-tight text-slate-50">
        This page doesn&apos;t exist.
      </h1>
      <Link href="/" className={buttonClass({ variant: "primary", size: "lg" })}>
        Go to the home page
      </Link>
    </main>
  );
}
