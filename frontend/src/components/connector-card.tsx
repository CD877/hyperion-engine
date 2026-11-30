"use client";

import type { ReactNode } from "react";
import { formatWhen } from "./profile-evidence";

// One status vocabulary for every connected platform (design: connector-flow, 2026-10-19).
export type ConnectorStatus =
  | { kind: "loading" }
  | { kind: "unavailable" }
  | { kind: "not_connected" }
  | { kind: "connecting" }
  | { kind: "importing" }
  | { kind: "up_to_date"; at?: string | null }
  | { kind: "stale"; at?: string | null }
  | { kind: "partial" }
  | { kind: "attention" };

export type ConnectorTone = "steam" | "psn" | "xbox" | "gog";

export function statusLabel(status: ConnectorStatus): string {
  switch (status.kind) {
    case "loading":
      return "Checking…";
    case "unavailable":
      return "Unavailable";
    case "not_connected":
      return "Not connected";
    case "connecting":
      return "Connecting…";
    case "importing":
      return "Importing";
    case "up_to_date":
      return status.at ? `Up to date · ${formatWhen(status.at)}` : "Up to date";
    case "stale":
      return status.at ? `Out of date · ${formatWhen(status.at)}` : "Out of date";
    case "partial":
      return "Partly imported";
    case "attention":
      return "Needs attention";
  }
}

function plural(n: number, word: string): string {
  const many = /[^aeiou]y$/.test(word) ? `${word.slice(0, -1)}ies` : `${word}s`;
  return `${n.toLocaleString("en-GB")} ${n === 1 ? word : many}`;
}

// "+112 games and 1,340 trophies"; null when nothing changed, so the card stays quiet.
export function rewardLine(
  delta: { games: number; unlocks: number },
  gameWord: string,
  unlockWord: string,
): string | null {
  const parts: string[] = [];
  if (delta.games > 0) parts.push(plural(delta.games, gameWord));
  if (delta.unlocks > 0) parts.push(plural(delta.unlocks, unlockWord));
  return parts.length ? `+${parts.join(" and ")}` : null;
}

const tones: Record<ConnectorTone, { frame: string; pill: string; reward: string }> = {
  steam: {
    frame: "border-slate-700/60 bg-slate-900/60",
    pill: "bg-slate-400/10 text-slate-200",
    reward: "border-slate-500/40 bg-slate-400/10",
  },
  // Brand colours: PlayStation blue, Xbox green and GOG violet, strong enough to read at a glance.
  psn: {
    frame: "border-playstation/60 bg-playstation-deep/30",
    pill: "bg-playstation/25 text-playstation-light",
    reward: "border-playstation/50 bg-playstation/15",
  },
  xbox: {
    frame: "border-xbox/60 bg-xbox-deep/30",
    pill: "bg-xbox/25 text-xbox-light",
    reward: "border-xbox/50 bg-xbox/15",
  },
  gog: {
    frame: "border-gog/60 bg-gog-deep/30",
    pill: "bg-gog/25 text-gog-light",
    reward: "border-gog/50 bg-gog/15",
  },
};
const pillByStatus: Partial<Record<ConnectorStatus["kind"], string>> = {
  up_to_date: "border-emerald-400/40 text-emerald-200",
  importing: "border-sky-400/40 text-sky-200",
  connecting: "border-sky-400/40 text-sky-200",
  stale: "border-amber-400/40 text-amber-200",
  partial: "border-amber-400/40 text-amber-200",
  attention: "border-amber-400/40 text-amber-200",
  unavailable: "border-amber-400/40 text-amber-200",
};

export function ConnectorCard({
  id,
  as: Heading = "h3",
  tone,
  title,
  identity,
  status,
  body,
  action,
  alert,
  reward,
  children,
}: {
  id: string;
  /** Heading level of the card title; h3 under a section heading. */
  as?: "h2" | "h3";
  tone: ConnectorTone;
  title: string;
  identity?: string | null;
  status: ConnectorStatus;
  body?: ReactNode;
  action?: ReactNode;
  alert?: ReactNode;
  reward?: { text: string; link?: { href: string; label: string } } | null;
  children?: ReactNode;
}) {
  const look = tones[tone];
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={`rounded-2xl border p-5 ${look.frame}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <div className="flex items-center gap-3">
          <Heading id={`${id}-title`} className="text-base font-semibold text-slate-50">
            {title}
          </Heading>
          {identity && (
            <span className={`rounded-full px-3 py-1 text-sm ${look.pill}`}>{identity}</span>
          )}
        </div>
        <span
          className={`rounded-full border px-3 py-1 text-xs ${
            pillByStatus[status.kind] ?? "border-slate-700 text-slate-400"
          }`}
        >
          {statusLabel(status)}
        </span>
      </div>
      {body && (
        <div className="mt-3 text-sm leading-relaxed text-slate-300">
          {typeof body === "string" ? <p>{body}</p> : body}
        </div>
      )}
      {alert && (
        <p role="alert" className="mt-3 text-sm text-amber-200">
          {alert}
        </p>
      )}
      {reward && (
        <p
          role="status"
          aria-live="polite"
          className={`mt-3 rounded-lg border px-3 py-2 text-sm text-slate-100 ${look.reward}`}
        >
          {reward.text}
          {reward.link && (
            <a
              href={reward.link.href}
              className="mt-1 block rounded text-xs text-slate-200 underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300"
            >
              {reward.link.label}
            </a>
          )}
        </p>
      )}
      {action && <div className="mt-4 flex flex-wrap items-center gap-3">{action}</div>}
      {children}
    </section>
  );
}
