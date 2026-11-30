export default function Loading() {
  return (
    <main
      role="status"
      aria-label="Loading"
      className="mx-auto w-full max-w-4xl space-y-4 px-4 pb-24 pt-16"
    >
      <div className="h-9 w-2/3 animate-pulse rounded-lg bg-slate-800" />
      <div className="h-5 w-full max-w-md animate-pulse rounded-lg bg-slate-800" />
      <div className="h-32 w-full animate-pulse rounded-2xl bg-slate-900" />
    </main>
  );
}
