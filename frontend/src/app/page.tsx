import { SyncPanel } from "@/components/sync-panel";
export default function HomePage() {
  return (
    <main className="container flex min-h-screen max-w-3xl flex-col gap-6 py-12">
      <h1 className="text-4xl font-semibold tracking-tight">Choose what to play next</h1>
      <p className="text-muted-foreground">Choose from your Steam history and preferences.</p>
      <SyncPanel />
    </main>
  );
}
