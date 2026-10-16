import { redirect } from "next/navigation";
import { validRunId } from "@/lib/decision-api";
export default async function RecommendPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  redirect(validRunId(query.run) ? `/decision-report?run=${query.run}` : "/decision-report");
}
