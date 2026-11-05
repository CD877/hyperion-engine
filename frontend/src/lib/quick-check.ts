import type { GameStateInput } from "./game-state-api";

// The Quick check answers as the game states they store. Skip and "still want to play"
// write a marked row so the question stops without changing anything else; "not for me"
// is the only answer that also stops the game counting towards taste.
export type QuickCheckAnswerId =
  | "want_to_play"
  | "skip"
  | "played_elsewhere"
  | "finished"
  | "not_a_game"
  | "not_for_me";
export type QuickCheckState = Omit<GameStateInput, "expected_revision">;
const state = (patch: Partial<QuickCheckState>): QuickCheckState => ({
  status: "unknown",
  excluded: false,
  enjoyment: null,
  platform: null,
  note: null,
  ...patch,
});
export const QUICK_CHECK_ANSWERS: readonly {
  id: QuickCheckAnswerId;
  label: string;
  state: QuickCheckState;
}[] = [
  {
    id: "want_to_play",
    label: "Still want to play it",
    state: state({ note: "Quick check: want to play" }),
  },
  { id: "skip", label: "Skip", state: state({ note: "Quick check: skipped" }) },
  {
    id: "played_elsewhere",
    label: "Played it somewhere else",
    state: state({ status: "played_elsewhere" }),
  },
  { id: "finished", label: "Finished it", state: state({ status: "completed" }) },
  { id: "not_a_game", label: "Not really a game", state: state({ excluded: true }) },
  { id: "not_for_me", label: "Not for me", state: state({ enjoyment: "not_for_me" }) },
];
export const NOT_FOR_ME_CONFIRMATION =
  "Got it. We won't suggest this game or count it towards your taste.";

// "about 1 minute", "about 40 minutes", "about 1 hour", "about 1.5 hours", "about 2 hours".
// Under ten minutes is rounded to the minute so a one-minute trial is not called five.
export function playedFor(hours: number): string {
  const exact = hours * 60;
  const minutes = exact < 10 ? Math.max(1, Math.round(exact)) : Math.round(exact / 5) * 5;
  if (minutes < 60) return `about ${minutes} ${minutes === 1 ? "minute" : "minutes"}`;
  const rounded = Math.max(1, Math.round(hours * 2) / 2);
  return `about ${rounded} ${rounded === 1 ? "hour" : "hours"}`;
}
