import { useEffect, useRef, type RefObject } from "react";

// Keyboard focus after an answer. The control a person pressed often leaves the page once the
// answer is saved (the shelf is answered, the guess is settled), and a browser then drops focus
// to the page itself, so the next Tab starts from the top. This hands focus to the nearest
// control that survives, and only when focus was inside the section when the answer was
// pressed and has not been moved anywhere else since. A plain re-read of the lists never
// arms it, so it never moves focus on its own.

/** The element focus falls back to when nothing nearer survives: the section's own heading. */
export const SECTION_HEADING_ID = "favourites-heading";

const FOCUS_ATTRIBUTE = "data-focus-key";
// A handoff whose lists never arrived is dropped, so a much later read cannot act on it.
const HANDOFF_TTL_MS = 10_000;

/** Marks a control as a place focus can be handed to. A control may answer to several keys. */
export function focusKey(...keys: string[]): { "data-focus-key": string } {
  return { "data-focus-key": keys.join(" ") };
}

function keyed(root: HTMLElement, key: string): HTMLElement | null {
  for (const element of root.querySelectorAll<HTMLElement>(`[${FOCUS_ATTRIBUTE}]`)) {
    if (element.matches(":disabled")) continue;
    if ((element.getAttribute(FOCUS_ATTRIBUTE) ?? "").split(" ").includes(key)) return element;
  }
  return null;
}

type Candidate = string | false | null | undefined;

/**
 * `root` holds the controls, `data` is what the section reads again after an answer (its identity
 * changes with every read) and `settled` is true once the component accepts input again.
 * `begin()` runs when an answer is pressed and says whether focus was inside the section;
 * `arm(held, keys)` runs once the answer is saved, with the keys to try in order.
 */
export function useFocusHandoff(
  root: RefObject<HTMLElement | null>,
  data: unknown,
  settled: boolean,
) {
  const pending = useRef<{ data: unknown; keys: string[]; at: number } | null>(null);
  const latest = useRef(data);
  latest.current = data;

  useEffect(() => {
    const wanted = pending.current;
    // Wait for new lists; the lists the answer was pressed on are not the ones to look at.
    if (!wanted || !settled || Object.is(wanted.data, data)) return;
    pending.current = null;
    if (Date.now() - wanted.at > HANDOFF_TTL_MS) return;
    // Focus is already somewhere that survived: the person moved it, leave it there.
    const active = document.activeElement;
    if (active && active !== document.body && active.isConnected) return;
    const box = root.current;
    for (const key of wanted.keys) {
      const target = box ? keyed(box, key) : null;
      if (target) {
        target.focus();
        return;
      }
    }
    document.getElementById(SECTION_HEADING_ID)?.focus();
  }, [data, settled, root]);

  return {
    /** Call when an answer is pressed. True when focus is inside the section at that moment. */
    begin(): boolean {
      pending.current = null;
      const box = root.current;
      return box !== null && box.contains(document.activeElement);
    },
    /** Call once the answer is saved, just before the lists are read again. */
    arm(held: boolean, keys: readonly Candidate[]) {
      if (!held) return;
      pending.current = {
        data: latest.current,
        keys: keys.filter((key): key is string => typeof key === "string" && key !== ""),
        at: Date.now(),
      };
    },
  };
}
