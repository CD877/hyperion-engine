import { ApiStatus } from "@/components/api-status";

export default function HomePage() {
  return (
    <main className="container flex min-h-screen flex-col items-center justify-center gap-6 py-16">
      <h1 className="text-5xl font-semibold tracking-tight">Hyperion</h1>
      <p className="max-w-xl text-center text-muted-foreground">
        Playstyle-first game recommendations from your Steam library. Stage A — scaffold.
      </p>
      <ApiStatus />
    </main>
  );
}
