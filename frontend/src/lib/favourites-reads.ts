// Which of the four free lists an answer can change. Every read of a list counts against the
// same per-minute allowance as the others, so a quick run of answers spends it unless an answer
// reads only the lists it can have changed. The table follows the service code
// (`favourites/service.py`):
//
//   - the guesses come from the top five, the passes and the person's history;
//   - the list comes from the declared games, their game states and the pair answers;
//   - the shelves and the pairs both leave out passed and Not for me games, and both read the
//     nominations (the games chosen over others), so a pass changes them as well.

export type ListName = "favourites" | "guesses" | "shelves" | "duels";

export const ALL_LISTS: readonly ListName[] = ["favourites", "guesses", "shelves", "duels"];

/** What was saved: a top-five favourite, a pass or its undo, a shelf game, a shelf skip. */
export type WriteKind = "favourite" | "pass" | "shelf" | "skip";

/** The lists a saved answer of each kind can change; the others are left as they were. */
export const CHANGES: Record<WriteKind, readonly ListName[]> = {
  // A top-five favourite leaves the guesses, changes the list and its pairs, and moves which
  // games the shelves and the pairs can offer.
  favourite: ALL_LISTS,
  // A passed game leaves the guesses, the shelves' chips and the pairs; the list is untouched.
  pass: ["guesses", "shelves", "duels"],
  // A shelf game joins or leaves the list, and the shelves and pairs follow it; the top five
  // and the passes the guesses are drawn from stay as they were.
  shelf: ["favourites", "shelves", "duels"],
  // A skip is only about which shelves are asked.
  skip: ["shelves"],
};

/** A saved pair answer: the list's order and the pairs can change, and the shelves only follow
 * the nominations, which the section reads first and compares. */
export const AFTER_PAIR_ANSWER: readonly ListName[] = ["favourites", "duels"];
