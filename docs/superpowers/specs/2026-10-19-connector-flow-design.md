# Connector flow: one rhythm for every platform

Date: 2026-10-19. Approved from the mockup at https://claude.ai/artifact/MvVs3X6mxPTacBskeqZdSs
(private). Owner's words: connecting an account should feel like being rewarded with richer
data, and it must not be noisy.

## Intent

Steam, PlayStation and Xbox (and later GOG) connect through one card shape with one rhythm:
connect, sign in where the platform lives, come back to the same card while it imports, then
one quiet line that says what just got better. After that the card goes silent.

## Goals

- Same frame for every connector: name, status pill, one sentence, one primary action, details
  folded away. The only part that differs is the middle step of connecting.
- One reward moment per completed import: a single tinted line with the real delta
  ("+112 games and 1,340 trophies now shape your profile"), shown once, in place.
- Steady state is quiet: "Up to date · today, 14:05" and a secondary "Sync now".
- Problems are one sentence plus one action ("Needs attention", "Sign in again").
- The profile page acknowledges a newly connected platform once, in its header, in one line.

## Non-goals and anti-goals

- No modals, toasts, confetti, counters that tick up, or "connect more" nagging.
- No claims the data cannot back: "games in your history", never "games you own"; Xbox
  evidence is "imported", not "shaping your profile", until the game-identity integration
  lands (`profile/connected.py`, `recommender/retrieval.py`, second PR).
- No change to ranking, decision labels or the backend contracts. Decision cards already say
  "Played on PlayStation" from `library_sources`; Xbox joins that list server-side later.
- No new dependencies.

## Constraints

- Sony offers no sign-in button for apps, so PlayStation keeps its pasted-token step. It becomes
  a guided three-step inside the card (open Sony sign-in, copy the code, paste it), with the same
  masked input, label and button the tests already rely on.
- Every card keeps its account-scope fencing (`{accountIncarnation, epoch}`), CSRF transport,
  abort-on-remount and polling rules exactly as today.
- Status vocabulary (shared): Not connected · Connecting… · Importing · Up to date · when ·
  Partly imported · Needs attention · Checking… · Unavailable.

## Decided shape

- `components/connector-card.tsx`: presentational frame with slots (identity pill, body,
  action, alert, reward, details) and the shared status pill. No data fetching.
- `lib/connected-history.ts`: alongside the existing changed event, a
  `hyperion:connector-completed` event carrying `{scope, platform, games, unlocks}` so the
  profile header can acknowledge a completed import without another request.
- Reward rule (per card): the card observed its streams active during this mount, then
  observed them settled; the reward is the count delta between the first active poll and the
  settled poll. A zero delta shows nothing. Reloading the page shows the quiet steady state.
- Xbox has a second connect mode (2026-10-20): gamertag public-history lookup via Hyperion's
  reader account, folded under the sign-in button with a short warning (privacy setting,
  playtime usually unavailable, no proof of ownership) and a "Sign in instead" action once
  linked. Same card, same streams, same reward line.
- Xbox copy: "+N games and M achievements imported from Xbox." PlayStation copy: "+N games and
  M trophies now shape your profile." with "See what changed" linking to the profile card.
- Steam's profile-page card uses the same frame; the home-page variant keeps its onboarding
  layout and gains the PlayStation and Xbox cards beneath it so all three can be connected in
  one place.
- Profile header: one line "Connected: Steam · PlayStation · Xbox" is out of scope (would need
  three status reads); instead a chip "PlayStation connected · 112 games added" appears for the
  rest of the visit after a completion event.

## Left to the builder

Exact spacing and colours follow the existing Tailwind classes on each card (blue tint for
PlayStation, green for Xbox, slate for Steam). Tests mirror the existing panel tests: reward
appears once on the active-to-settled transition, never on a reload, and never claims a
delta of zero.
