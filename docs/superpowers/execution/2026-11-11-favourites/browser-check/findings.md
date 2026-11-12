# Favourites on `/dna`: first look in a real browser (2026-11-11)

Code under test: `84d44c1` (tip of `claude/favourites-duels-338b35`: opener, hall of fame, this or that) for
the first look; the polish pass on top of it (branch `claude/zen-benz-a970e7`) is under "After polish" below.
The first look changed nothing in `frontend/` or `backend/`; the sections from "How the signed-in page was
reached" to "Findings left open" are that first look as it was written, before any fix. Everything here is
**synthetic data on a disposable stack**.

## How the signed-in page was reached

No real account, no weakened auth, nothing on 3000/8000.

1. `scripts/test-data-up.sh` (strict D0: generated Postgres 16/pgvector + Redis, loopback, sentinel and
   identity guards) via `bc_stack.py`, a trimmed copy of `tests/e2e_runner.py` that keeps the stack up
   until a `STOP` file appears. All migrations (head, 0025 included) were applied to the **disposable
   database only**.
2. The API runs as `uvicorn bc_app:create_test_app` on `127.0.0.1:18000`: the repo's own e2e app with
   its mock Steam OpenID provider (`/__test/*` controls behind the run token). `bc_app.py` only swaps in
   a synthetic library: 18 owned games (hours, tags, an edition pair, a 75-character title, one hostile
   title `<img src=x onerror=...> 星河 & Synthetic`) and 7 catalog games nobody owns. Account is the
   harness's synthetic Steam id.
3. The frontend is the production build (`pnpm build`, `next start`) on `127.0.0.1:13000`.
4. Sign-in is the real flow: Steam OpenID redirect to the mock provider, callback, server session cookie,
   `/me` incarnation header, CSRF. The real durable sync worker imported the library and built the profile
   snapshot, so the guesses are real `guesses()` output.
5. `walk.mjs` (Playwright 1.64, Chromium) drove it at 1280 px and 375 px (deviceScaleFactor 2), logged
   every request to the favourites API, and counted recommendation runs through `/__test/evidence`.
   The built-in browser pane cannot save screenshots, hence the script. Re-run with
   `BC_ROOT=<checkout> python bc_stack.py` then `BC_STACK=<scratch>/stack.json node walk.mjs --phase all`.

The walker spaces favourites reads to 27 per 61 s because the API limits them to 30 per 60 s (finding 3).
(In the polish re-run this became 26 per 66 s; see "After polish".)

Run results: `walk-log-full-first-run.json` is the all-phase run: 42 steps, 40 passed, 2 failed (main
31/31, empty 3/4, 375 px 6/7). Both failures are explained below (the empty one is finding 1, a real
observation the step had asserted away; the 375 px one was a script bug). After fixing the script the
empty and 375 px phases were rerun alone: `walk-log-empty.json` 4/4, `walk-log-mobile.json` 7/7. The main
phase was not rerun, because nothing it exercises changed. Earlier partial runs (before the script learned
the read throttle) are not kept. The only console errors across the walk: `GET /me` 401 before sign-in (expected), the 409s the
walk causes on purpose (top five full, Not for me) and the 429 of the rate-limit step. No 5xx anywhere.

## What works as designed

- **Opener.** Guesses show their basis lines ("You marked it enjoyed", "Played for about 96 hours").
  Yes adds a favourite and prints the consequence sentence; Not one of mine removes the guess and Undo
  restores it; Swap in another opens a search with the "Type at least two letters." hint, results, and
  "No games found."; a swapped-in game both declares and passes the guess (`01`–`08`).
- **Titles.** The hostile title is literal text: no element, no script (`window.__q1_xss` stays unset)
  (`09`, `10`). The 75-character title wraps, no overflow (`12`).
- **Errors.** A Not for me game answers "You marked that game Not for me, so it can't be a favourite."
  in the opener and on a shelf (`11`); a full top five from a stale tab shows the full line and
  refetches the list to five (`13`).
- **Remove a favourite.** Row and consequence line go; next reads are the four favourites reads (`14`).
- **Hall of fame.** Three open prompts; answer by chip or by the shelf's own search (`15`–`18`); Skip this
  one, Show skipped shelves, Ask again (`19`–`21`); Change opens a search with Cancel, a change replaces the
  game, Remove empties the shelf (`22`–`24`).
- **Pairs.** Picking a game marks the favourite that rose (salmon ring for about 2.5 s plus a screen-reader
  "moved up", `26`, `26b`, `26c`); Can't choose says "Kept. Hyperion won't ask about this pair again."
  (`27`); Skip for now sends no request at all (`28`); Three more appears only when more pairs were
  fetched and shows the next three (`29`, `30`).
- **Nomination.** Choosing an outsider over others raises "You chose X over Y and Z. Put it on a shelf?"
  with the next open shelves plus Not now; picking one places the game and prints the consequence (`31`–`33`,
  at 375 px `66`, `67`).
- **No run, no quota.** After every answer the network log holds only favourites reads
  (`/favourites`, `/guesses`, `/shelves`, `/duels`, plus the ordinary other `/dna` panels on a reload).
  Recommendation runs stayed at 0 for the whole walk, no `/recommend` or `/decision` request was made.
- **Copy.** The walker scanned the section's visible text against the banned-word list at two points only
  (first load, and the empty account): nothing matched. It did not scan every intermediate screen. The
  status and consequence sentences seen during the walk all come from `lib/favourites.ts`, whose strings
  the unit copy test scans. I read them as printed in the screenshots but did not check them word for
  word against spec §8.
- **Layout.** No horizontal overflow at 1280 px or 375 px in any state; buttons wrap, long and hostile
  titles break inside their buttons (`60`–`68`).
- **Keyboard.** 39 tab stops in the section, every one shows a focus ring (`40`, `41`, mobile `69`); a
  whole shelf answer can be completed from the keyboard.
- **Empty account** (synced, zero games). The section opens with search only; the first favourite works
  and prints its consequence; a second brings the first pair (`50`–`53`).

## Defects

None fixed. No layout break, overflow, dead control, missing focus ring or wrong copy was found in the states walked.
Two things came close and are left as findings 1 and 4 because the fix is a choice, not a repair.

## Findings left open

1. **Empty account shows no "no play history" line** (spec §7.5 says it appears "with no snapshot or an
   empty pool"). `50-empty-no-history.png`: only the bare search box and the hint. Cause: the backend's
   `has_history` in `GET /favourites/guesses` means "a snapshot exists", and a synced library of zero
   games still builds one, so the opener's `!hasHistory` branch never fires. Not frontend-fixable cleanly:
   showing the line whenever `guesses` is empty would also say "no play history yet" to someone who just
   passed on every guess. Fix belongs in `favourites/service.py::guesses` (return `has_history` from the
   pool, not the snapshot) or in a decision to relax the spec line.
2. **Heading with no pair** (`24-duels-heading-without-a-pair.png`). After a favourite is removed the
   first dose of pairs is frozen and loses its pairs; "Which meant more to you?" and a lone "Three more"
   stay, and "Three more" works. A fresh visit shows pairs (`25-duels-first-dose.png`). Cosmetic.
3. **Read rate limit.** Favourites reads are 30 per 60 s; one page load makes four, and every answer makes
   three or four, so about seven quick answers hit a 429. The UI then shows "Favourites could not be
   loaded." and Try again over the stale list (`70-rate-limited-reload.png`), and recovers on its own
   (`71-rate-limit-recovered.png`). Nothing is lost, but the limit is tight for a section meant to be
   answered quickly. Backend policy question.
4. **Focus is lost after some keyboard answers.** After a keyboard shelf answer, after Skip this one and
   after Remove, `document.activeElement` becomes `<body>`, so a keyboard user restarts from the top of the
   page (WCAG 2.4.3). Every control is reachable and visibly focused, so I did not treat it as a defect to
   fix unasked; it needs a decision on where focus goes (the next open shelf, or the section heading).
5. **Pair buttons look like the escape buttons.** In a pair, the two game buttons, Can't choose and
   Skip for now share one wrapping row and one style (`25`, `65-mobile-pairs.png`), so nothing says "pick
   one of these two". Design observation.
6. **Shelf search inputs have no visible label or placeholder** (aria-label only), so an open shelf shows
   an empty box beside Search (`15`, `63-mobile-shelves.png`).
7. **A stale status line.** The consequence or error line from the last action (for example the Not for me
   sentence) stays under "Hall of fame" until the next action (`11`).
8. **Nomination card placement.** It sits at the bottom, under the pairs, and a chip list repeating the
   same games under every open shelf makes the section long (`31`, `66`).

## Not looked at

- The real private stack and any real library or account; this was synthetic only.
- Screen-reader output beyond the markup (no NVDA/VoiceOver run); high contrast, forced colours, reduced
  motion; browsers other than Chromium; any width except 1280 and 375.
- The favourites sections' wording against spec §8 word for word.
- Other `/dna` panels (PlayStation, Xbox, GOG): they appear in the network log on reload, untouched.

## After polish (2026-11-11, branch `claude/zen-benz-a970e7`)

Same disposable stack and synthetic data, same walker (changed only where noted). Findings 1, 2, 4, 5 and
6 are fixed; finding 3 is measured and the frontend's read use trimmed, the server limit untouched;
findings 7 and 8 are deliberately left alone. Nothing changed under `backend/src/hyperion/recommender/`,
`decision/` or `backend/migrations/`; no migration, no policy or builder version change, and the answers
that move `state_revision` are the same (only a favourite insert or delete).

Final all-phase run (`walk-log-after-polish.json`): **43 steps, 43 passed, 0 failed.** Console errors: the
`GET /me` 401 before sign-in, the 409s the walk causes on purpose and the 429 of the rate steps; no 5xx.
Recommendation runs stayed at 0 (`runsBefore 0, runsAfter 0`, no `/recommend` or `/decision` request).
The run retook the screenshots (45 existing PNGs differ from the first look) and added
`24-duels-after-the-list-changed.png` and `72-quick-answers-429.png`. Two earlier polish runs each failed
one step; both are harness problems and are described under finding 3 and finding 4, not hidden.

1. **No-history line (fixed).** `GET /favourites/guesses` now answers `has_history` from the history pool
   the guesses are drawn from, before declared and passed games are filtered out, instead of from "a
   snapshot exists". The empty synced account (zero games) now shows "Hyperion has no play history to
   guess from yet. Search for a game instead." above the search (`50-empty-no-history.png`; step
   "empty: the section with no history": line shown, search shown, shelves not shown). Someone with a
   history who passes on every guess does not get that line (backend test).
2. **Heading with no pair (fixed).** When the pairs on offer leave the read without the person touching
   them (a favourite was removed, so every pair naming it is gone), `favourites-duels.tsx` now offers the
   next unseen pairs at once; if none are left it shows nothing, so the heading and a lone "Three more"
   no longer appear over a dose that lost its pairs. "Three more" still appears after a dose the person
   settled themselves when more pairs were fetched (two guard tests pin both). Re-run: after the list
   changed, two pairs on screen, one heading, no "Three more" (`24-duels-after-the-list-changed.png`;
   the old `24-duels-heading-without-a-pair.png` is deleted). Reading: the finding was fixed as "do not
   print the heading without pairs after the list changed", not as "never show a heading beside only
   Three more", which is the ordinary state after the person has answered or skipped a dose.
4. **Focus after an answer (fixed for the opener, the hall of fame and the top five).** New hook
   `lib/use-focus-handoff.ts`: before a write it records that the pressed control may leave; when the next
   read arrives it focuses a named stand-in (answered shelf: its Change; Skip this one: the next open
   shelf's first control, else Show skipped shelves; shelf Remove: that shelf's search box; favourite
   Remove: the next favourite's Remove), else the section heading (`h2`, `tabIndex={-1}`). It does
   nothing when focus already sits on a surviving control, when focus was outside the section, on a plain
   refetch, or when the handoff is older than 10 s. Re-run (keyboard steps): after a shelf answer focus
   is on that shelf's Change; after Skip this one on a button of the next open shelf; after removing a
   favourite on the next favourite's Remove; after removing a shelf answer on that shelf's search box.
   None was `body`.
   Limits: the this-or-that pairs are not covered (not asked for, not measured); and a refresh that
   fails or takes more than 10 s drops the handoff, so focus can still land on `body` then.
   The first polish re-run failed this step ("focus after Remove is body"). Probable cause: the walker's
   own read throttle was holding the refresh past the hook's 10 s window, and its selector pulled a
   top-five Remove where the step expected a shelf one. This is **not proven**. The step now waits for
   read budget before acting (`roomFor`), checks the favourite and the shelf Remove separately and
   records how long the walker held reads (`readsHeldByTheWalkerMs`: 0 in the passing run). A genuine
   refresh slower than 10 s remains the known limit above.
5. **Pair buttons (fixed).** The two games are the louder, equal-width buttons (long titles wrap inside),
   "or" sits between them (side by side at 1280 px, stacked at 375 px), and Can't choose and Skip for now
   are the quieter row below (`25-duels-first-dose.png`, `65-mobile-pairs.png`). No horizontal
   overflow at 375 px (the 375 px steps pass).
6. **Shelf search label (fixed).** Each shelf's box shows the placeholder "Search for a game"; the longer
   `aria-label` ("Search the catalog for: <prompt>") is kept (`15-shelves-open.png`,
   `63-mobile-shelves.png`; the run records all three labels). Not changed, and noticed on the way: the
   opener's own search box (`50`, `05`) still has no placeholder, only the sentence above and the hint
   below it. Left for a decision.
3. **Read limit (measured, backend untouched).** Every `rate_limit(...)` in `routes/favourites.py` is as
   it was: the four reads share one allowance of 30 per 60 s (a fixed-window Redis counter, a refused
   request still counts). The frontend now reads only the lists a write can change
   (`lib/favourites-reads.ts`; a backend route test pins the dependency matrix): top five all four,
   a pass guesses + shelves + duels, a shelf answer favourites + shelves + duels, a skip the shelves only,
   a pair answer favourites + duels (shelves only if the nominations changed). Partial reads are used
   only when the lists on screen are known current; otherwise all four are read, and Try again always
   reads all four.

   | | Reads on load | Reads per quick pair answer | Pair answers before the first 429 |
   |---|---|---|---|
   | Before (`84d44c1`) | 4 | 3 (favourites, duels, shelves) | **8 fully refreshed, the 9th saved with its refresh refused — computed** (4 + 3n ≤ 30). About 7 were seen in the first look's walk, which was not a controlled count. |
   | After | 4 (measured) | 2 (measured, every answer) | **13 fully refreshed, the 14th saved with its refresh refused — measured** (30 reads served, then 429 on `/favourites`; the Try again banner showed) |

   Measured in `rate: quick pair answers before the first 429`: five favourites seeded, the throttle
   switched off, the window allowed to roll over, answers clicked back to back, every API response
   counted. The "before" row is computed from the code at `77ee281` (the duels answer re-read favourites,
   duels and shelves) and was not re-measured on the old frontend. A 429 during a free read leaves the
   stale list in place with a Try again banner (`72-quick-answers-429.png`) and the next read recovers
   on its own. It is still the same limit at the end of about 14 quick answers.
   Harness: the walker spaces favourites reads to 26 per rolling 66 s (it was 27 per 61 s), because
   one polish run saw a refresh refused after a DELETE although the walker believed it had room; the exact
   cause (a server-side window edge) is not proven, and the slack covers it. `readThrottleWaitedMs` for
   the whole walk was about 113 s.
   Decision after this run (2026-11-11): the owner raised the read limit to 120 per 60 s (`_READ` in
   `routes/favourites.py`; writes and search stay at 60 per 60 s). At two reads a pair answer that is
   58 quick pair answers after a page load before a refusal (computed: 4 + 2n ≤ 120), and the opener's
   five guesses plus three shelf answers (4 + 5×4 + 3×3 = 33 reads) fit in one window. Nothing in this
   file was re-measured at 120: the numbers and screenshots describe the limit of 30, and `walk.mjs`
   still assumes 30 (its read spacing and its rate steps need the new number before a re-run).
7. **Stale status line (not changed).** As described above.
8. **Nomination card placement and repeated chips (not changed).** As described above.

## Files

- `walk.mjs`, `bc_stack.py`, `bc_app.py`: the harness. No secrets; the run token lives only in the
  untracked `stack.json` beside the runner.
- `walk-log-full-first-run.json`, `walk-log-empty.json`, `walk-log-mobile.json`: the first look (before
  polish). `walk-log-after-polish.json`: the final all-phase run after polish (`walk.mjs --phase all`
  writes `walk-log.json`; renamed here). Step results, network traces per action, copy snapshots,
  overflow measurements.
- The logs record each step as pass/fail with its observation; a step passing means the script's
  expectation held, not that the UI is above criticism (see the findings list).
- `01`–`33` desktop walk (`24-shelf-answer-removed.png` and `24-duels-after-the-list-changed.png` share
  the number); `40`–`41` focus rings; `50`–`53` empty account; `60`–`69` 375 px; `70`–`71` rate limit
  page; `72` the 429 after quick pair answers. All retaken in the after-polish run.
