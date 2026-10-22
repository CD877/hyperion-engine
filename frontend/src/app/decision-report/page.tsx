import type { Metadata } from "next";
import { validRunId } from "@/lib/decision-api";
import { DecisionReportClient } from "./decision-report-client";
export const metadata: Metadata = {
  title: "What to play next · Hyperion",
  description:
    "Choose from your connected gaming history and preferences, with saved evidence and alternatives.",
};
export default async function DecisionReportPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  return (
    <main className="mx-auto flex min-h-screen max-w-4xl flex-col gap-8 px-4 pb-24 pt-10 md:pt-14">
      <DecisionReportClient
        key={validRunId(query.run) ? query.run : "current"}
        runId={validRunId(query.run) ? query.run : undefined}
      />
    </main>
  );
}
