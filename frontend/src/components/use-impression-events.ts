"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  feedbackOperation,
  executeFeedbackOperation,
  type EventKind,
  type RunEvent,
} from "@/lib/feedback-api";
export function useImpressionEvents(
  runId: string,
  impressionId: string,
  scope: AccountRequestScope | undefined,
  events: readonly RunEvent[],
) {
  const accountIncarnation = scope?.accountIncarnation;
  const epoch = scope?.epoch;
  const originating = useMemo(
    () =>
      accountIncarnation !== undefined && epoch !== undefined
        ? Object.freeze({ accountIncarnation, epoch })
        : undefined,
    [accountIncarnation, epoch],
  );
  const card = useRef<HTMLElement>(null);
  const [error, setError] = useState(false);
  const alive = useRef(true);
  const observed = useRef(events);
  observed.current = events;
  const track = useCallback(
    (kind: EventKind) => {
      if (!originating) return;
      try {
        assertAccountScope(originating);
      } catch {
        return;
      }
      if (observed.current.some((e) => e.impression_id === impressionId && e.kind === kind)) return;
      const op = feedbackOperation(runId, impressionId, kind, originating);
      if (op.receipt || op.pending || op.attempts >= 2) return;
      void (async () => {
        try {
          await executeFeedbackOperation(op, originating);
        } catch (failure) {
          try {
            assertAccountScope(originating);
            if (op.attempts < 2 && (!(failure instanceof ApiError) || failure.status >= 500))
              await executeFeedbackOperation(op, originating);
            else throw new Error();
          } catch {
            try {
              assertAccountScope(originating);
              if (alive.current) setError(true);
            } catch {}
          }
        }
      })();
    },
    [runId, impressionId, originating],
  );
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    if (!originating || !card.current || typeof IntersectionObserver === "undefined") return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let visible = false;
    const cancel = () => {
      if (timer !== undefined) clearTimeout(timer);
      timer = undefined;
    };
    const schedule = () => {
      if (!visible || document.visibilityState === "hidden") {
        cancel();
        return;
      }
      if (timer === undefined)
        timer = setTimeout(() => {
          timer = undefined;
          track("impression_visible");
        }, 1000);
    };
    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries.find((e) => e.target === card.current);
        if (!entry) return;
        visible = entry.isIntersecting && entry.intersectionRatio >= 0.5;
        schedule();
      },
      { threshold: [0, 0.5, 1] },
    );
    observer.observe(card.current);
    document.addEventListener("visibilitychange", schedule);
    return () => {
      cancel();
      observer.disconnect();
      document.removeEventListener("visibilitychange", schedule);
    };
  }, [originating, track]);
  return { card, track, telemetryError: error };
}
