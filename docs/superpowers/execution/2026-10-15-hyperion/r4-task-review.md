# R4 independent combined spec and quality review

Verdict: **PASS for the scoped, deliberately unactivated R4 change.** No actionable
correctness, spec-compliance or maintainability finding was confirmed. This is not
approval of full R3/D3 activation, M1/M2 or the private release.

Reviewed on 2026-10-16, read-only product review, without helper agents.

- Selected checkout: `X:/Projects/Hyperion-worktrees/evidence-decisions`.
- Branch: `codex/hyperion-evidence-decisions`.
- Exact reviewed HEAD: `91930f10a3dd0c19d2a6560b69dbcf5592ff6c86`.
- Exact base: `3df33a3fd11d6b458c4b2c95bf7d7971e8560fa3`.
- Diff: seven paths, 959 additions and 49 deletions. Worktree was clean before
  and after review; no product file, index, HEAD, database or private payload was
  changed. This review record is written only in the coordinator C workspace.

## Scope and evidence

Read selected `CLAUDE.md`, coordinator `r4-brief.md`, execution amendments and the
latest coordinator seam rulings. Applied the supplied independent-review template
from the requesting-code-review skill; its reviewer instructions prohibit helper
reviewers and checkout mutations. Reviewed every changed production/test/contract
path and R4 report, plus relevant unchanged source producers and persistence test:
`pipeline.py`, `channels.py`, `profile/affinity.py`, `profile/contracts.py`,
`profile/builder.py`, shared evidence/contracts/immutable structures, and the real
generator/save/readback assertions in `test_pipeline_parity.py`.

The new classifier receives three-valued Ownership and never upgrades unknown to
unowned. Scores, ranks, arbitrary legacy prose, reviews, HLTB and inferred traits
are absent from strength/verdict inputs. Explicit relevant positive preference is
checked against actual candidate facets and current captured revision. Observed
support requires distinct positively retained cited titles sharing the actual
rendered facet; repeated observations and aggregate contributor counts alone do
not upgrade strength. Aggregate-only vector wording remains limited.

The resolver consumes the actual R3 compact citation examples, candidate feature
hash, snapshot link, source feature hashes and current positive contributions. The
producer's selected recent/lifetime vector membership remains authoritative;
recent-zero cannot borrow unused lifetime support. Rejected sources are removed.
At most nine cited source examples are retained, with source data stored upstream
rather than vectors/full source tag payloads repeated in items. Source counters,
sample size and nullable coverage remain separate from strength. Resume copy has
direct user-report status/revision citation. Explicit nonactionable testimony is
suppressed even if a supplied trace was stale-eligible.

The generator passes the actual retrieved candidates through the optional
keyword-only seam. Presentation retains supplied adjusted scores, trace order and
seed; ranking, retrieval, policy and scorer files are unchanged from the base.
Canonical surface projections return the saved immutable items. The actual SQL
test calls the real generator through the D3 persistence service, mutates mutable
catalog data, and asserts subsequent saved run readback equals the issued result.
I inspected that test but did not rerun SQL during this review.

The narrator projection selects canonical typed facts and drops arbitrary prose,
score and trait fields. Its new narration entry point always fails before provider
work. The report correctly states that this does not guard the unchanged legacy
HTTP endpoint; D3 must wire authenticated saved-item lookup and disable/replace the
caller-supplied route before activation.

## Independent verification

All runtime checks used selected backend cwd,
`X:/Projects/Hyperion-worktrees/evidence-decisions/backend`, explicit selected
`PYTHONPATH=.../backend/src`, shared locked
`X:/Projects/Hyperion/backend/.venv/Scripts/python.exe` for dependencies only, and
`PYTHONDONTWRITEBYTECODE=1`. Import proof resolved `hyperion.__file__` to the
selected checkout. Pytest cache writing was disabled.

```text
python -m pytest tests/decision/test_evidence_rules.py -q -p no:cacheprovider --tb=short
22 passed in 0.09s

python -m pytest tests/recommender/test_pipeline_parity.py -q -p no:cacheprovider --tb=short
  -k 'not real_retrieval and not real_generator and not generator_retains_exact'
37 passed, 5 deselected in 4.72s

git diff --check BASE HEAD
clean
```

The five deselections are deliberate SQL-test exclusions, not skipped required
tests or passing SQL evidence. No database connection/provisioning was needed.

A supplementary pure synthetic check crowded a real shared source tag out of the
selected top-15 fingerprint while retaining it in two cited vector contributors
and the candidate. The renderer still described a factual shared catalog tag;
this was not classified as a defect: the support rule requires the actual cited
facet in retained source facts, not a claim that every cited tag independently
changed ranking. No private data was used or printed.

The author-reported 223-test focused SQL run, static checks, broad 894-pass/one
known anonymous-IP expectation failure, private frozen-input audit and payload
measurements were reviewed as reports, not independently rerun or represented as
fresh reviewer results. The report does not call the broad run green. Its private
audit qualifies that all 120 checked claims in that capture were declarations;
it does not falsely claim observed/vector coverage from those private inputs.
It explicitly records the accepted R3 citation-counter changes relative to the
older private audit rather than claiming exact diagnostic equality. No claim of
new ranking invariance was inferred from the older audit alone.

## Findings

None confirmed. The change is ready for coordinator integration within its stated
unactivated scope. No revision request is required from this review.

## Behaviors considered and set aside

- Legacy HTTP narrator guarding and authenticated saved-run lookup: explicitly
  deferred to D3 by the binding coordinator ruling; R4 neither activates nor claims
  to secure that route.
- Full legacy-surface/canonical HTTP activation and preserved-corpus checks on
  activated adapters: required downstream gates; the current report explicitly
  does not claim completion.
- Actual 900-run storage growth, p95 and A7 budget acceptance: Q2/R6b ownership;
  R4 preserves bounds and reports representative payloads plus the open warning.
- Full M1/M2/private-release acceptance: not part of this scoped change, and not
  established by this review.
- Existing anonymous-IP baseline test expectation and Alembic deprecation warning:
  unchanged outside R4 ownership; neither is hidden as aggregate green evidence.
- Raw private frozen payload/audit recreation: unnecessary for this bounded review;
  only the qualified report and source/test behavior were assessed. Final
  activated factual audit remains mandatory.
