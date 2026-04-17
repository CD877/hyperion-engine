"use client";

import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";

type Status = "loading" | "ok" | "error";

export function ApiStatus() {
  const [status, setStatus] = useState<Status>("loading");

  useEffect(() => {
    let cancelled = false;
    apiFetch("/healthz")
      .then((res) => (res.ok ? ("ok" as const) : ("error" as const)))
      .catch(() => "error" as const)
      .then((next) => {
        if (!cancelled) setStatus(next);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const color =
    status === "ok"
      ? "bg-emerald-500"
      : status === "error"
        ? "bg-red-500"
        : "bg-muted-foreground";

  return (
    <div className="flex items-center gap-2 rounded-full border border-border px-4 py-2 text-sm">
      <span className={`h-2 w-2 rounded-full ${color}`} aria-hidden />
      <span>API: {status}</span>
    </div>
  );
}
