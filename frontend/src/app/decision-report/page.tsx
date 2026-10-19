import type { Metadata } from "next";
import { validRunId } from "@/lib/decision-api";
import { DecisionReportClient } from "./decision-report-client";
export const metadata: Metadata = {
  title: "Help me choose · Hyperion",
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
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-6 px-4 py-8 md:py-10">
      <DecisionReportClient
        key={validRunId(query.run) ? query.run : "current"}
        runId={validRunId(query.run) ? query.run : undefined}
      />
    </main>
  );
}
