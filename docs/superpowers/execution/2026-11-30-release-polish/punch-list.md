# Release polish punch list (2026-11-30)

Source: a read-only audit of `frontend/src` at `dd89bc7` plus a signed-out walk of the live
private stack. Branch `claude/release-polish`, cut from `codex/playstation-ingestion`. This
lands before the M2 freeze (run sheet T2), because every item is a build input.

Rules for every stage:

- Presentation only. No change to what is ranked, cited, stored or sent. The account fencing in
  `AccountShell` (children render only for the current `{accountIncarnation, epoch}`) stays.
- Ownership, evidence and freshness stay visible on a pick. Internal identifiers do not.
- Nothing user-visible says dropped, bounced, abandoned, gave up or barely started.
- Update the tests that assert on changed text. Do not delete an assertion without replacing it.
- Names: the feature is **Play next** (nav) with page heading **What to play next**; one result
  is a **pick**; the other page is **Profile** / **Your gaming profile**. "Decision Report",
  "report", "run", "suggestions" and "recommendations" leave user-visible copy.

## Stage A: signed-out, not-found, error and loading states

| # | What the user sees today | Change |
| --- | --- | --- |
| A1 | Signed out, every route is a header, one grey line and a button. The hero in `app/page.tsx` never renders. | A signed-out landing rendered by `AccountShell`: heading, one sentence, three short points, the Connect Steam button, one line on what sign-in shares. Copy below. |
| A2 | The nav offers "Play next" and "Profile" signed out; both lead to the same gate. | Hide both links until signed in. |
| A3 | The status line "Connect Steam to get started." in `text-slate-600` (about 2.8:1). | Signed out, the landing replaces it. Signed in or checking, keep the line at `text-slate-400`. Keep `data-testid="account-status"` and `data-steam-id`. |
| A4 | An unknown URL shows the same gate; there is no `not-found.tsx`, `error.tsx` or `loading.tsx`. | Add all three in `app/`, styled like the rest. 404: "This page doesn't exist." with a link home. Error: "Something went wrong." with Try again (`reset`) and a link home; never print the error message. |
| A5 | Failed Steam sign-in is one loose rose sentence. | Show it inside the landing, above the button, as a bordered notice. |

Landing copy (signed out):

- Heading: **What should you play tonight?**
- Sentence: One pick from everything you've played on Steam, PlayStation, Xbox and GOG.
- Points: **Your real history.** Hyperion reads your library, playtime and achievements. /
  **Reasons you can check.** Every pick names the games of yours it is based on. /
  **Yours to remove.** Export or delete everything from your profile at any time.
- Button: **Connect Steam**
- Under it: You sign in on Steam's own site. Hyperion never sees your password.

## Stage B: copy and internal detail

| # | Today | Change |
| --- | --- | --- |
| B1 | "Unlimited refreshes while testing" beside Refresh. | Show nothing when the quota is unlimited. |
| B2 | "These picks use earlier inputs (Recommendation policy changed, Evidence day changed, Catalog changed…)". | "These picks are from before your library or settings last changed." plus the existing refresh action. Reasons stay out of the sentence. |
| B3 | "No supported lead yet". | "No pick yet" with the existing corrective text. |
| B4 | The error box prints `ApiError.message` ("Request failed (500)…"). | Map by status in one helper: offline or 5xx "Hyperion couldn't load this. Try again."; 429 "Too many requests. Wait a moment and try again."; 409 keep the existing account/inputs wording. No status codes, no backend strings. |
| B5 | The `/decision-report` gate is an unstyled paragraph. | Same skeleton treatment as the Stage A loading page. |
| B6 | "Your next Decision Report uses these.", "Saved report", "Open this saved report", mixed suggestions/picks/recommendations. | Apply the names at the top of this file. |
| B7 | Pick card: "Advanced details" with catalog coverage percent and `<code>` Hyperion ids. Report: "Technical details" with run id and version keys. | Remove ids and the coverage line from the card. Keep one collapsed "Details for support" at the foot of the page holding the reference (run id) and versions, with plain labels. "Evidence as of" becomes "Based on your history as of". |
| B8 | PlayStation and Steam "Advanced details" print `hg_…` ids, `source_key`, "owned_games: failed (private_or_unavailable)", "Profile version: none". | Plain sentences ("Steam kept your game list private, so it was not updated."). A game with no name shows "Unnamed game". Ids go. |
| B9 | Operator wording: "whoever runs this Hyperion instance", "operator's retention period", "Hyperion's reader account". | Second person, product voice. Facts about backups and the gamertag reader stay true and stay stated. |
| B10 | Plain `<a href="/dna">` reloads the page. | `Link`. |

## Stage C: one visual system

| # | Today | Change |
| --- | --- | --- |
| C1 | About twelve local button styles, three corner shapes, four focus colours. | One `components/ui/button.tsx` (primary, secondary, quiet, danger; two sizes), pill corners, one focus ring. Every button and button-like link uses it. |
| C2 | Cards and inputs mix `rounded-md/lg/xl/2xl/3xl`. | Cards `rounded-2xl`, inputs and chips `rounded-lg`, pills `rounded-full`. Nothing else. |
| C3 | PlayStation uses default Tailwind blue, GOG default purple. Status pills are monospace. | Brand tokens (add a `gog` token beside `playstation` and `xbox`). Status pills in the body font. |
| C4 | `/dna` headings run backwards: "Connected accounts" is small grey, each card inside it is large. | Page h1, then section h2 at one size (Profile, Preferences, Favourites, Connected accounts, Excluded games, Your data), card titles one step smaller. Same padding on both collapsibles. Pad "Loading your preferences…". |
| C5 | "Your gaming history" has no GOG row. | Add GOG to the platform list when connected. |
| C6 | `text-slate-500` on card backgrounds (about 4.2:1). | `text-slate-400` for any text a user needs to read. |
| C7 | Quota text and Refresh sit in a row that cannot wrap at phone width. | Let the row wrap. |
| C8 | `components/api-status.tsx` and `components/recommendation-card.tsx` look unused. | Delete with their tests if no import exists. |

## Not in this pass

- The Favourites swipe deck (`claude/favourites-swipe`). The shelves get Stage C styling only.
- New features, onboarding flow, public pages.

## As built (2026-11-30)

- B7: the page foot has one collapsed "About these picks" (pick settings, history date, data notes) with "Details for support" (reference and versions) nested inside it.
- C5 closed as a copy fix: GOG history does not reach the profile (no GOG join in `profile/connected.py`), so a GOG row in "Your gaming history", whose values are the profile's own observations, would claim an influence GOG does not have. The GOG card now says in its main text that GOG history does not shape picks yet. GOG joining the profile is engine work, not polish. The same pass found the Xbox card's "not matched to the game catalog yet, … not yet used for picks" was false on this engine (Xbox titles join by exact name or a cited IGDB record and feed the profile); the Xbox card now says they help shape the profile and picks.
- Signed-out landing, auth-failed notice and not-found were looked at in a browser at desktop and phone width against a stub API.
- Signed-in pages (home, Play next, Profile, with every disclosure open) were captured at 1280 and 375 px on the disposable e2e stack with synthetic data and reviewed. The capture spec was temporary and is not in the tree.
- Fixed from that walk: one `max-w-4xl` column for header and every page; connector panels say "linking isn't available yet"; one disclosure style (`components/ui/disclosure.ts`); "Save preferences" and "Go to my picks" on the profile; "not checked, because ..." lines; on phones the store button takes its own line with the two plans beside each other under it.
- Checks at the branch tip: vitest 494, typecheck, lint, format, `pnpm build`, e2e 31 of 31 (30 real specs plus the capture spec).

## Still open

- A walk of the deployed build with a real library: real covers, long titles, PlayStation/Xbox/GOG connected states and the Favourites shelves were only seen with synthetic data or not at all.
- Done after the first hand-over: the preferences form is a compact list (genre name left, a narrow select right, a hairline between rows, unset values greyed), and each Favourites row has one outlined action ("Yes, a favourite") with the others as quiet text buttons; saved shelf answers are a list with quiet Change/Remove. Looked at in a capture at 1280 and 375 px. The swipe deck stays out of this release.
- GOG history joining the profile and picks (engine work; the GOG card says it does not shape picks yet).
