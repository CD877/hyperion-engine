# Hyperion product challenge — 15 October 2026

Reviewed read-only source `X:\Projects\Hyperion` at verified HEAD `94e5559f1c0a45e275d0f92435c24511aa4da71a`, the PM brief, original design/north-star documents, current frontend, and October design/master/U/R plans. No product code, database, provider or user-contact action was performed. This is a product review, not fresh runtime validation. All source references below are relative to that checkout; line numbers refer to the reviewed files.

## Judgment

The strongest immediate job is **“Help me choose something worth playing from what I can actually play, with a reason I can check.”** The planned shared pipeline, explicit corrections and saved decisions support that job. They do not yet substantiate a deep behavioural identity, cross-platform generalization, or repeated usefulness.

Proceed with the corrective private build, but amend the product acceptance contract before treating M3 as an efficacy verdict. Several known gaps can produce a technically perfect release that passes the three-discovery gate while disappointing its owner. Conversely, the same gate can fail a useful backlog assistant. Keep the planned optional DNA export and intelligence pilots off the critical path; the master already does this correctly.

Priority terminology: **P1/M2** means a small amendment before the private release; **P1/M3** means a protocol change before study outcomes are collected; **P2/M4** means before inviting testers. These are proposed priorities, not new universal release blockers.

## 1. The main job and the success gate disagree

**Known specification gap; P1/M2 for choice scope, P1/M3 for measurement.** The new design promises help choosing a game, has owned and discovery pools, yet only three *unexpected* played/bought titles satisfy its efficacy gate. The four context fields cannot express “use my library; I am not shopping.” Ownership labels describe the recommendation after it has been selected; they do not constrain what the person wants to do.

**Current versus planned:** The current report asks “Play, buy, wait, or skip?” and renders verdict sections (`frontend/src/app/decision-report/decision-report-client.tsx:80–83,144–180`). The plan improves this to one lead/two alternatives but selects them across a shared set, with ownership only in presentation. See design `docs/superpowers/specs/2026-10-15-trustworthy-hyperion-design.md:7–11,40`; R `docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:353`; U `docs/superpowers/plans/2026-10-15-03-experience-delivery.md:18–21,180`; personal gate at R:486.

**Failure example:** Dennie wants a no-purchase evening, gets three excellent unowned fighting games, and abandons the page. Alternatively, Hyperion gets him back into two forgotten owned favourites and becomes useful weekly, but “already known” excludes those wins from the discovery gate.

**Smallest amendment:** Add a simple “My library / Discover / Either” choice governing the lead and alternatives, using the existing ownership pools. Treat this as a request input captured with the run, with honest empty results and no silent switch into shopping. Keep the original three-discovery criterion as a distinct discovery result. Add a separate decision-help result for owned/known games: a genuine choice occasion, attributed influence, actual play, and reported usefulness. Do not combine the two counts to manufacture the original pass.

**Acceptance:** A fixture with the highest-ranked items all unowned still produces exclusively owned lead/alternatives in library scope; zero owned candidates offers an explicit switch. Day-14 report separately shows discovery successes and useful owned/known decisions, and can report “backlog utility observed; discovery thesis unproven.”

## 2. Time and energy controls invite effort without affecting fit

**Known V1 limitation; its effect on trust is unproven. P1/M2.** The plan deliberately cannot assess available minutes or energy. Showing active “Time available” and energy selectors alongside Apply nevertheless invites the natural interpretation that the output responds to them. A disclaimer on every resulting card is honest but does not make those controls useful.

**Current versus planned:** Current copy claims session length and behavioural patterns (`frontend/src/app/decision-report/decision-report-client.tsx:24–32`). R correctly removes that inference and states both fields are unassessed (`R:315–318,351,356`). U nevertheless explicitly builds interactive selectors and a 30-minute Apply flow (`U:189–203,245`). This finding concerns the remaining planned experience, not a request to restore the invalid inference.

**Failure example:** The user selects 15 minutes/low energy, receives the same long RPG, reads “not assessed,” and must do the real suitability work outside Hyperion. All contract tests pass.

**Smallest amendment:** Put unsupported fields behind a clearly labelled “Preferences saved for future support” detail, or disable them with the explanation before interaction. Keep only effective controls primary. Do not let a declaration become a claim of filtering. No new session telemetry or catalog labeling project is needed.

**Acceptance:** A first-use walkthrough can identify which controls affect current output without opening per-game explanations. A no-metadata fixture never presents an actionable “fits my time/energy” filter. Observe time-to-choice and whether the owner mistakes a saved preference for assessed suitability; do not infer benefit from selector usage.

## 3. “Already known” expires, and “actionable” has no availability evidence

**Known state/metadata limitations; frequency is unmeasured. P1/M2 for honest action copy; P2/M3 for durable known status.** Discovery is currently too close to “unowned on Steam.” The plan handles played-elsewhere state, but knowing a game is neither disliking it nor having played it. `already_known` is only a dismissal reason with this-run/tomorrow scope. There is also no promised evidence for present purchase availability or device suitability.

**Current versus planned:** Current catalog fields include tags, reviews, HLTB and identity mappings, but no price/region/purchasability/hardware fields (`backend/src/hyperion/models/catalog_game.py:21–43`). The current card at least says “View on Steam” (`frontend/src/components/decision-card.tsx:200–213`). Planned dismissal scope remains temporary (`U:263,287`; design:150), while supported affinity can produce `BUY_OR_WISHLIST` (`R:384`). This does not establish that any actual catalog title is unavailable.

**Failure example:** “I already know about Street Fighter” temporarily removes it; tomorrow it returns as a discovery. A title the owner knows but cannot currently play remains a persuasive lead because matching tags are sufficient. Permanent exclusion would solve display repetition by incorrectly conflating awareness with rejection.

**Smallest amendment:** Preserve “known to me” independently of enjoyment/exclusion, initially even in the private study ledger, and never count it as new discovery. Show that distinction on later appearances; do not automatically ban known games from useful-choice results. Keep the external CTA as “Check on Steam” when availability is unknown; optionally let the owner record “cannot play this” through the existing explicit exclusion flow. Defer comprehensive price/platform integrations.

**Acceptance:** Known-but-unplayed never becomes an unexpected win on a later day; it can remain eligible in familiar/library decisions. Unknown availability produces no current-price, buyability or device-fit claim. Track known/unavailable/unsuitable reasons separately during the study to decide whether richer metadata is worth building.

## 4. Sparse-history ranking fallback lacks an equally explicit onboarding path

**Known acceptance gap, not a demonstrated runtime dead end. P2/M4; exercise it during M2 tests.** R specifies neutral/catalog exploration and explicit-interest fallback, but the home journey advances through “profile ready,” while a private first account is offered privacy checks and retry. A useful backend fallback is not enough unless a person can reach it without making their Steam history accessible or waiting indefinitely.

**Current versus planned:** Current error advice is to sync a missing profile (`frontend/src/app/decision-report/decision-report-client.tsx:229–232`). U improves privacy honesty but its specified progression remains sync → profile ready → choose (`U:110–115`). R explicitly allows catalog-only fallback and declaration-based candidates (`R:318–319`); master says sparse histories need usable fallbacks (`docs/superpowers/plans/2026-10-15-hyperion-delivery-master.md:32`). There is no equivalent required end-to-end assertion for a first account with no previous successful snapshot.

**Failure example:** An invited friend keeps game details private, sees accurate “unavailable” copy, retries twice and leaves without ever seeing the preference editor or any exploratory pick.

**Smallest amendment:** Add “Continue with preferences” from the missing/private first-sync state, with an optional small facet selection and clear limited-evidence label. Reuse the existing editor and R fallback. Do not require a personality questionnaire, fabricated profile or new provider.

**Acceptance:** An isolated browser fixture with zero history, blocked first sync and two declared interests reaches a labelled exploratory decision without CLI intervention or a privacy change. Also test skipping declarations and an unavailable catalog. Record whether friends can reach their first usable choice unaided; generic fallback acceptance does not prove personalization quality.

## 5. The offline comparator cannot establish incremental real-world benefit

**Known study-design limit. P1/M3.** Baseline freezing, leakage checks and ablations are strong. They prove reproducibility and support careful relevance comparisons. They do not by themselves show that people choose better because of the new system, nor that behavioural modeling beats simple taste matching. Self-attributed influence is evidence, but the author knows the product thesis and has already shaped it.

**Current versus planned:** PM brief records retuning around “Civ + Fighters” (`docs/PM_BRIEF.md:54–58`). The old north star already labels T1 validated (`docs/hyperion_master_execution_plan.md:11–17`). R expressly avoids that mistake, freezes generic policy, compares familiar-only/legacy/new and bars tuning on held-out results (`R:482–490`). Yet R6c only specifies real use of the product, without a prospective comparator or selection schedule. Historical owner tuning cannot be undone by freezing the next version.

**Failure example:** The owner buys three appealing discoveries after seeing a much larger number of new-engine suggestions. Familiar-only would have suggested equally useful choices, but only the new-engine suggestions received actual play opportunities. The study supports “three attributed actions,” not superiority.

**Smallest amendment:** Keep the existing gate modestly named. Add a prewritten, small prospective comparison: at actual choice occasions, log the user's intended task before suggestions; alternate or randomize comparable familiar-only/new-policy slates with the same UI and pool eligibility, recording policy and order. If this costs too much for M3, do a blinded paired-shortlist exercise separately and explicitly leave real-action superiority untested. No new evaluation platform is required.

**Acceptance:** Protocol, exposure allocation and policy versions exist before outcomes; all eligible occasions and deviations are recorded, not selected afterward. Report counts per policy and “inconclusive” when opportunity counts are too small. A positive owner study permits a transfer test, never a general or cross-platform superiority claim.

## 6. Outcome collection can disproportionately capture enthusiastic successes

**Known ascertainment gap; magnitude unknown. P1/M3.** The planned separation of intent from action is correct, and unobserved outcomes are correctly not negatives. But a worksheet for “selected run/impression” plus optional positive outcome buttons can leave uninterested or disappointed sessions largely unmeasured. Treating missing as unknown avoids one error without fixing biased response collection.

**Current versus planned:** Current card locks after one submission (`frontend/src/components/decision-card.tsx:101–112,217–238`), which U fixes. Planned optional controls emphasize started/enjoyed/returned/bought/wishlisted (`U:285`); negative enjoyment exists deeper in game-state details (`U:266,286`). The study worksheet is for selected impressions (`U:442`), while R only specifies unknown handling (`R:483`). There is no denominator of real choice opportunities or balanced follow-up procedure.

**Failure example:** The owner diligently reports three pleasant starts, forgets ten “nothing for me” evenings, and never records two games they tried and disliked. The recorded successes are genuine; the usefulness conclusion is still distorted.

**Smallest amendment:** Pre-register a very short log for every study choice occasion: selected something / no suitable choice / deferred, plus later tried / not tried / unknown and enjoyed / not for me / unsure. Reuse existing outcome/state controls; one next-visit follow-up on the chosen item is enough if implemented, and a manual private worksheet is acceptable initially. Do not require a response on every card. Distinguish no gaming opportunity from product abandonment.

**Acceptance:** Day-14 report reconciles eligible occasions, exposed slates, choices, observed outcomes and unknown follow-ups, with response counts. A synthetic report containing 3 wins, 10 unresolved occasions and 2 dislikes cannot present “100% success.” Observe completion burden rather than assuming the owner will maintain a detailed research diary indefinitely.

## 7. Three purchases or brief trials can pass without earned repeat use

**Known gate weakness; retention itself is unknowable before use. P1/M3.** Three genuinely unexpected purchases can meet the discovery gate even if all sit unplayed. Three starts can pass even if all disappoint. Enjoyment and return are recorded separately, but neither currently changes the named efficacy pass. Two weeks can also be insufficient when a person spends that entire period happily on one substantial game.

**Current versus planned:** Original gate counts bought or played (`docs/specs/2026-04-14-hyperion-design.md:19–23`). The new plan preserves it and explicitly records enjoyment/return even when it technically passes (`design:11,172`; `R:486`). This is more honest data collection, but it is still not a sufficient test of the stated outcome “choose a game they will actually enjoy” (`design:7`).

**Failure example:** Three novelty purchases on day one satisfy the numerical criterion; the owner never opens Hyperion again. Conversely one excellent choice occupies all two weeks, leaving two opportunities that never existed.

**Smallest amendment:** Report the old discovery threshold as one milestone, not the overall usefulness verdict. Predefine a separate repeat-use observation: return to Hyperion for a later genuine choice without study prompting, plus whether chosen games were enjoyed, revisited or satisfactorily finished. Use day 14 as a review point; report insufficient opportunities rather than demand extra purchases or label slow play failure. Set any numerical continuation rule before seeing outcomes; do not invent a statistically validated retention threshold.

**Acceptance:** The release report can represent “discovery gate passed; repeat usefulness unproven” and “insufficient choice opportunities.” Three bought-but-unplayed items cannot alone establish enjoyment or retention. Whether repeated utility appears is a human-use result, not something a ranking feature or green test can settle.

## 8. The first release tests a useful recommender, not yet the original playstyle thesis

**Known capability/positioning mismatch. P1/M2 copy; later thesis experiment.** Removing invalid behavioural proxies is necessary. The planned V1 Playstyle mode then ranks tag/facet overlap followed by cosine, and Mood uses recent similarity. Those are plausible useful methods, but the unchanged labels and historical identity language can invite stronger expectations than the actual evidence supports.

**Current versus planned:** Homepage promises “Playstyle-first” (`frontend/src/app/page.tsx:9–10`), and current report advertises session length/timing (`frontend/src/app/decision-report/decision-report-client.tsx:24–32`). PM promises cross-genre how-you-play at 80/20 (`docs/PM_BRIEF.md:11–13`). R explicitly replaces this with observable catalog overlap and tuple ordering (`R:315,351,386`); pilots are held out until after M2 (`master:93–94`). The old broad cross-platform graph claim (`docs/hyperion_master_execution_plan.md:11`) cannot be validated by one Steam owner, even if this release succeeds.

**Failure example:** The owner sees an accurate explanation “shares tactical RPG tags with games you played” under a playstyle label and concludes the supposedly distinctive system is still just similar-game matching. Alternatively, a good recommendation is overinterpreted as proof of behavioural profiling.

**Smallest amendment:** Make primary copy “Help me choose from my Steam history and preferences.” Explain secondary modes literally (“shared interests”, “similar games”, “recent games”), preserving internal wire values. Keep behavioural intelligence as a later, separately tested hypothesis. Do not build more speculative identity infrastructure to defend the old promise.

**Acceptance:** Copy audit finds no 80/20, measured-session, proven difficulty-appetite or cross-platform completeness claim in the private journey. A mode explanation describes the actual R3 policy. Only a later held-out comparison with supported behavioural evidence can support the original differentiator; 3–5 friend results test limited transfer, not market demand or universal identity.

## Shipping consequence

The smallest immediate changes are a decision scope, honest placement of unsupported context, literal capability copy, and a browser test for first-login missing history. The study amendments are mostly a short protocol and balanced ledger, not new infrastructure. Durable known status can follow if early sessions demonstrate repetition. Keep price intelligence, platform expansion, rich telemetry, public DNA sharing and broad model labeling deferred.

Do not reopen already-addressed contract issues: the plan correctly removes fake confidence, preserves private/stale data, separates action intent, captures immutable provenance, freezes a baseline, and keeps public launch separate. The unanswered questions are whether the owner chooses more easily, enjoys the choices, returns at another genuine decision point, and whether another person benefits without bespoke tuning. Those require use, not architectural reassurance.
