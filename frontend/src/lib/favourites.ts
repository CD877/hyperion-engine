import type { Consequence, FavouriteProperty, GuessEntry, ShelfKey } from "./favourites-api";
import { FACETS } from "./preferences-api";
import { playedFor } from "./quick-check";

// Every sentence the favourites feature shows lives here, so the wording can be read,
// checked and changed in one place. Favourites are the owner's own words: nothing says
// Hyperion knows how they feel, and nothing treats a game as an achievement to collect.

// Words and shapes this feature never uses. The copy test scans every string below, the
// shelf prompts and the source text of the feature for these.
export const BANNED_COPY: RegExp[] = [
  /\bdropped\b/i,
  /\bbounced?\b/i,
  /\babandon/i,
  /\bgave up\b/i,
  /\bbarely started\b/i,
  /\bloved?\b/i,
  /\bpoints?\b/i,
  /\bstreaks?\b/i,
  /\bbadges?\b/i,
  /\bscor(?:e|es|ed|ing)\b/i,
  /\bprogress/i,
  /\x25/,
  /\b\d+ of \d+\b/,
];

// The one required heading names what the guess is built from. It is the only string
// the copy test exempts from the ban.
export const GUESS_HEADING = "Games your history points at";

export const SECTION_HEADING = "Favourites";
export const OWN_WORDS_LINE = "Favourites are your own words. They don't change your play history.";
export const NEXT_REPORT_LINE = "Your next Decision Report uses these.";
export const NO_HISTORY_LINE =
  "Hyperion has no play history to guess from yet. Search for a game instead.";
export const NO_RESULTS_LINE = "No games found.";
export const SEARCH_HINT = "Type at least two letters.";

export const YES_LABEL = "Yes, a favourite";
export const NOT_MINE_LABEL = "Not one of mine";
export const SWAP_LABEL = "Swap in another";
export const UNDO_LABEL = "Undo";
export const SEARCH_LABEL = "Search";
export const SEARCH_INPUT_LABEL = "Search the catalog";
export const NOT_NOW_LABEL = "Not now";
export const OPEN_LABEL = "Open favourites";
export const CANCEL_SEARCH_LABEL = "Cancel";

export const PASS_LINE = "Hyperion won't guess it again.";
export const TOP_FIVE_FULL_ERROR = "Your top five is full. Remove one to add another.";
export const NOT_FOR_ME_ERROR = "You marked that game Not for me, so it can't be a favourite.";
export const LOAD_ERROR = "Favourites could not be loaded.";
export const WRITE_ERROR = "That could not be saved.";
export const SEARCH_ERROR = "The search could not be run.";

export const yesName = (name: string) => `${YES_LABEL}: ${name}`;
export const notMineName = (name: string) => `${NOT_MINE_LABEL}: ${name}`;
export const swapName = (name: string) => `${SWAP_LABEL}: ${name}`;
export const chooseName = (name: string) => `Choose ${name}`;
export const removeName = (name: string) => `Remove ${name}`;
// Fallbacks for a write whose answer carried no consequence.
export const savedText = (name: string) => `${name} is saved as a favourite.`;
export const removedText = (name: string) => `${name} is no longer a favourite.`;

// The hall of fame: ten prompts, in the stored order. The keys are type-checked against
// SHELF_KEYS, and the copy test pins the exact wording.
export const PROMPTS = {
  made_me_a_gamer: "The one that made you a gamer",
  first_time_again: "The one you'd forget so you could play it for the first time again",
  comfort: "The one you go back to when you want something familiar",
  story: "The story that stayed with you",
  world: "The world you'd move into",
  hidden_gem: "The one you wish more people knew about",
  took_over: "The one that took over a whole summer",
  proudest: "The one you're proudest of beating",
  soundtrack: "The soundtrack you still hear in your head",
  changed_games: "The one that changed what you thought games could be",
} as const satisfies Record<ShelfKey, string>;

export const SHELVES_HEADING = "Hall of fame";
export const SKIP_LABEL = "Skip this one";
export const SHOW_SKIPPED_LABEL = "Show skipped shelves";
export const HIDE_SKIPPED_LABEL = "Hide skipped shelves";
export const CHANGE_LABEL = "Change";
export const REMOVE_LABEL = "Remove";
export const ASK_AGAIN_LABEL = "Ask again";

/** A finished shelf: "{prompt}: {Game}". */
export const shelfAnswerLine = (prompt: string, name: string) => `${prompt}: ${name}`;
// Buttons that sit in a list of shelves name the shelf too, so they differ from each other.
export const changeAnswerName = (prompt: string) => `Change your answer: ${prompt}`;
export const removeAnswerName = (prompt: string) => `Remove your answer: ${prompt}`;
export const askAgainName = (prompt: string) => `Ask again: ${prompt}`;
export const shelfSearchName = (prompt: string) => `Search the catalog for: ${prompt}`;
/** Shown inside an empty shelf search box; the accessible name stays the longer one above. */
export const SHELF_SEARCH_PLACEHOLDER = "Search for a game";
// Fallback for a removal whose answer carried no consequence.
export const shelfRemovedText = (name: string) => `${name} is off that shelf.`;

// This or that: the person weighs two of their own favourites. An answer reorders their list
// and may nominate a game for a shelf. It never says how many pairs there are or how many are
// left.
export const DUELS_HEADING = "Which meant more to you?";
export const CANT_CHOOSE_LABEL = "Can't choose";
export const DUEL_SKIP_LABEL = "Skip for now";
export const DUELS_MORE_LABEL = "Three more";
/** The small word between a pair's two games. It is for the eye; the group's name already says it. */
export const DUEL_OR_LABEL = "or";
export const CHOOSE_SHELF_LABEL = "Choose a shelf";
export const DUEL_KEPT_TEXT = "Kept. Hyperion won't ask about this pair again.";

/** The name of a pair's group: the two games, in the order shown. */
export const duelPairName = (first: string, second: string) => `${first} or ${second}`;
/** The line on the card that offers a shelf to a game chosen over others. */
export function nominationText(name: string, over: string[]): string {
  const rest =
    over.length > 1
      ? `${over.slice(0, -1).join(", ")} and ${over[over.length - 1]}`
      : over.join("");
  return `You chose ${name} over ${rest}. Put it on a shelf?`;
}
/** Said to a screen reader when an answer moved a favourite up its list. */
export const movedUpText = (name: string) => `${name} moved up.`;

/** What a property is called on screen: the curated subgenre's name, else the catalog's own label. */
function propertyName(property: FavouriteProperty): string {
  const id = property.facet_id;
  if (id !== null && Object.prototype.hasOwnProperty.call(FACETS, id))
    return FACETS[id as keyof typeof FACETS];
  return property.label || property.key;
}

function through(property: FavouriteProperty): string {
  if (property.kind === "similar") return "games similar to it";
  if (property.kind === "tag") return `games tagged ${propertyName(property)}`;
  return propertyName(property);
}

function countSentence(catalog: number | null, library: number | null): string {
  if (catalog === null) return "";
  if (catalog === 0) return " The catalog has no others.";
  const others = catalog === 1 ? "1 other" : `${catalog} others`;
  if (library === null) return ` The catalog has ${others}.`;
  if (library === 0) return ` The catalog has ${others}, none of them in your library.`;
  return ` The catalog has ${others}, ${library} of them in your library.`;
}

/** The full sentence after an answer. Only what the server reported; nothing is inferred. */
export function consequenceText(consequence: Consequence, name: string): string {
  const { property } = consequence;
  if (consequence.still_elsewhere)
    return `${name} is still on another shelf, so it still shapes your suggestions.`;
  if (consequence.already && consequence.shapes && property)
    return `Already shaping your suggestions through ${through(property)}.`;
  if (consequence.shapes && property) {
    const counts =
      property.kind === "similar"
        ? ""
        : countSentence(consequence.catalog_count, consequence.library_count);
    return `${name} now shapes your suggestions through ${through(property)}.${counts}`;
  }
  if (consequence.shapes) return `${name} now shapes your suggestions.`;
  if (consequence.reason === "no_anchor")
    return `Saved as a favourite. Hyperion has no tags or description for ${name} yet, so it can't shape suggestions.`;
  if (consequence.reason === "not_for_me")
    return "Not shaping suggestions: you marked it Not for me.";
  return `${name} no longer shapes your suggestions.`;
}

/** The one-line form shown against each favourite in the list. */
export function shortConsequence(
  consequence: Pick<Consequence, "shapes" | "property" | "reason">,
): string {
  if (consequence.shapes && consequence.property)
    return `Shapes suggestions through ${through(consequence.property)}`;
  if (consequence.shapes) return "Shapes suggestions";
  if (consequence.reason === "not_for_me")
    return "Not shaping suggestions: you marked it Not for me";
  if (consequence.reason === "no_anchor")
    return "Saved. No tags or description yet, so it can't shape suggestions";
  return "Not shaping suggestions";
}

/** Why a game was guessed, in a fixed order. A report outranks a cited unlock record. */
export function basisLines(guess: GuessEntry): string[] {
  const lines: string[] = [];
  if (guess.basis.includes("enjoyed")) lines.push("You marked it enjoyed");
  if (guess.basis.includes("reported_completed")) lines.push("You marked it finished");
  else if (guess.basis.includes("completion_record"))
    lines.push("Your unlocks show you finished it");
  if (guess.basis.includes("hours") && guess.hours_total !== null)
    lines.push(`Played for ${playedFor(guess.hours_total)}`);
  return lines;
}
