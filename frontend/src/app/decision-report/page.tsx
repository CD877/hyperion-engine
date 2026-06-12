import type { Metadata } from "next";

import { DecisionReportClient } from "./decision-report-client";

export const metadata: Metadata = {
  title: "Decision Report · Hyperion",
  description:
    "Play next, buy or wishlist, wait for sale, or skip — your library decisions, made.",
};

export default function DecisionReportPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-6xl flex-col gap-8 px-4 py-12">
      <DecisionReportClient />
    </main>
  );
}
