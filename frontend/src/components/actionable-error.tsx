"use client";
import { useEffect, useRef } from "react";
import { buttonClass } from "@/components/ui/button";
export function ActionableError({
  message,
  onRetry,
  retryLabel = "Try again",
}: {
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.focus();
  }, [message]);
  return (
    <div
      ref={ref}
      role="alert"
      tabIndex={-1}
      className="rounded-lg border border-red-900 bg-red-950/30 p-4 text-sm"
    >
      <p>{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className={`mt-3 ${buttonClass({ variant: "secondary" })}`}
        >
          {retryLabel}
        </button>
      )}
    </div>
  );
}
