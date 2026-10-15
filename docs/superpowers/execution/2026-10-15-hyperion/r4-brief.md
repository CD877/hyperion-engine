# Hyperion r4 implementation brief

Prepared only: dispatch supplies the actual reviewed base SHA, worktree and cleared dependencies. Do not choose another checkout or start dependent work prematurely. User authorized full delegated private-release development and routine reversible checks without approval stops. Read approved design and execution-amendments.md; A1-A9 override conflicting older section text.

Implement typed defensible reasons/verdicts for the one reviewed shared pipeline. Evidence strength is not normalized score/confidence or buying advice. A2 copy and capability limits bind: similar/shared interests/recent literal policies, Check on Steam when availability/price/device unknown. Unsupported time/energy/session/difficulty claims remain unavailable. Evidence citations must respect A5 current rejected-source removal and retained public feature references. Preserve historical outputs; no parsing free-form reasons into policy. No narration/provider call is required.

Consume actual sole-producer typed contracts and docs/contracts/fixtures/private-api-v1.json; no divergent DTOs. No helpers/subagents, unrelated refactors, raw-data commits, public publication, provider provisioning, or live-data tests. Use meaningful focused tests and one self-review; commit only owned changes. Write full report with commands/results/exact base/head/contract changes/limitations at docs/superpowers/execution/2026-10-15-hyperion/r4-report.md. Parent supplies independent scoped review and integration.

## Binding global constraints

- Source checkout is `X:\Projects\Hyperion`, baseline `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Reconcile a newer selected head before execution; never silently switch to another checkout.
- Preserve the existing untracked `validation-log.md` and any later user changes. No implicit resets, force pushes or production-data cleanup.
- Private Steam-first release; public ingress, payments, marketing email and B2B export remain separately gated.
- Keep the existing application/database stack and lockfiles. No additional broker, service split or frontend state framework.
- Identity comes from the server session. Mutations require CSRF. Steam IDs are strings over HTTP; `/me.account_incarnation` projects the internal `User.auth_generation` UUID. Fence sessions, jobs, in-flight runs and frontend caches by that account lifetime. Client score, rank, reason, user ID and observation source are never authoritative.
- Unknown values remain unknown. No invented session duration, inactivity-as-dislike, half-HLTB-as-completion, or score-as-confidence.
- All recommendation surfaces share candidate policy, preference/state inputs, ranking and evidence generation.
- First implementation work freezes contracts and baseline evidence. Production migrations have one owner and run only through an explicit command.
- Test databases are isolated and disposable. Required SQL tests must fail on infrastructure/setup/assertion errors; they must never silently skip.
- No private library, credential, raw personal export or model secret is committed to Git or sent to a reviewer unnecessarily.
- Product code and code fixes are delegated to subagents. Parent owns task readiness, contract decisions, integration and verification records.
- Four total agent slots: parent plus at most three children. Use focused briefs and bounded review; no worker spawns helpers or duplicate reviewers.


## Reviewed R3 producer handoff

Read the exact accepted R3 report/fix report and latest coordinator seams. Canonical generation passes one immutable detailed retrieval AffinityProjection; TasteAnchor.vector_app_ids records actual verified positive-weight vector contributors, separate from observation app_ids/evidence_ids. Reasons must follow the selected signal (recent-zero never cites unused positive lifetime); no per-title cosine claim from an aggregate. Private GeneratedRun.retrieval_metadata is operational data, never evidence strength. Compact candidate citations are bounded and reference retained immutable profile/public features; do not reintroduce full source-tag payloads per candidate. Preserve score/order/seed and existing4MiB bound.

A1's Ownership enum includes unknown. The older DecisionEvidence owned:bool example cannot collapse unknown toFalse/unowned; use the authoritative ownership enum or an explicit nullable compatibility value. Unknown ownership yields honest exploration/check-on-Steam wording and no purchase/known-absence claim. Supported observed strength requires at least two distinct cited titles supporting the actual cited facet, not merely two aggregate-vector contributors or a large sample_size. Explicit relevant declared preference may qualify independently. If existing compact refs cannot prove a claim, resolve the retained source facts through the owning typed seam or use limited/unknown wording; do not infer support from source count alone. Final claim audit and actual activated adapter/corpus gates remain mandatory.

## Exact approved task section

### R4: Make verdicts and reasons reflect actual evidence (1.5–2.5 days)

**Files:** R4 row. Produces `DecisionEvidence` in `decision/evidence_rules.py`, `classify_evidence(evidence:DecisionEvidence)->DecisionAssessment`, and `render_reason(refs:tuple[EvidenceRef,...])->str`. R updates internal schemas; U mirrors public fields and D serializes/saves them.

- [ ] Define `DecisionEvidence(owned:bool, explicit_state:str|None, has_affinity:bool, affinity_refs:tuple[EvidenceRef,...], catalog_coverage:float|None, excluded:bool=False, enjoyment:Literal["enjoyed","not_for_me"]|None=None)` and `DecisionAssessment(verdict:Verdict, evidence_strength:Strength, reason_codes:tuple[str,...])`. Test that rank does not create confidence:

```python
def test_one_relative_winner_is_not_supported_evidence():
    ev = DecisionEvidence(False, None, False, (), None)
    result = classify_evidence(ev)
    assert result.verdict == Verdict.WAIT_FOR_SALE
    assert result.evidence_strength == "unknown"

def test_inactivity_has_no_bounce_reason():
    ev = DecisionEvidence(True, None, True, (), .8)
    result = classify_evidence(ev)
    assert result.verdict == Verdict.PLAY_NEXT
    assert "bounce" not in " ".join(result.reason_codes)
```

- [ ] Run `uv run pytest tests/decision/test_evidence_rules.py -q` and verify failure before implementing.
- [ ] Implement classifier using direct facts: reported played_elsewhere → `ALREADY_PLAYED_RISK`; excluded/not_for_me → `LIKELY_BOUNCE` **only in optional review/history projection**, with "You excluded this"/"You reported this was not for you" wording, excluded from actionable output; explicit completed → history only; dropped alone never creates bounce. Owned eligible supported affinity → `PLAY_NEXT`; unowned eligible supported affinity → `BUY_OR_WISHLIST`; unknown/limited evidence → `WAIT_FOR_SALE` compatibility enum with honest "Worth exploring"/"Wishlist for later" copy. New owned limited-evidence output uses "Explore your backlog" rather than purchase CTA. Keep enum wire values while separating section/action semantics in DTO; do not change historical rows.
- [ ] Evidence strength is about support: `supported` requires either an explicit relevant preference or at least two distinct observed played-game anchors sharing the cited facet; `limited` requires one cited observable source; `unknown` has no affinity source. Publish `sample_size`, source count, coverage numerator/denominator independently. These thresholds define wording, not predictive accuracy. Multiple unlocks in one title are not multiple independent titles. Coverage never defaults to100% when denominator unknown.
- [ ] Render reasons by stable codes and actual evidence refs: `explicit_interest` → "You asked for tactical RPGs"; `played_tag_overlap` → "Shares tactical RPG tags with [cited played titles]"; `recent_similarity` → "Similar to [cited recently played title]"; `exploration` → "An exploratory pick outside your usual shortlist; evidence is limited". Attach citations/app IDs/provenance to each. Do not use language like "you play online" from ownership or a store tag. Unknown optional risk/best-time returns null; remove inference from text substrings, dropped curves and unlock-time peaks.
- [ ] Add truthfulness tests: arbitrary `reasons=["genre penalty", "ranked champion"]` cannot create a risk/mode trait; changing strings leaves assessment unchanged. Positive review ratio cannot produce difficulty/achievement reason. HLTB can display "Estimated main-story length ~20h (catalog estimate)" as factual metadata only. A missing explicit/verified cross-platform source cannot create already-played risk.
- [ ] Narrator receives only the selected saved run item and validated evidence projection through D's trusted lookup, not caller-supplied scores/reasons. In the first private release, narration may be disabled while canonical item lookup is wired; the core deterministic explanation remains complete. Add a test that unsupported terms cannot enter narrator evidence payload, and coordinate U copy removal of probability/price certainty and legacy confidence chips.
- [ ] Run `uv run pytest tests/decision tests/recommender/test_explanation.py -q`; then inspect frozen top20 explanations for every mode and both surfaces. Review every displayed factual claim against a referenced source record; output a failure list, not a subjective quality score. Commit the reviewed R4 change with the revised contract.

**Acceptance:** Every substantive claim has typed evidence; a lone normalized winner never becomes HIGH confidence. Session suitability, difficulty, completion, bounce and online-play claims do not appear without corresponding data. Saved run explanations remain unchanged after preference/catalog/code revisions.



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.
