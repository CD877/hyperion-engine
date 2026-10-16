# F1 combined task review

## Spec compliance

**Spec compliant. No open findings. Final reviewed HEAD: `b3a183acabd8e8de5da5e8581cbba5f6af42e8c8`.** Initial product review covered `c0fc86868342fd3cf2d3238bb737d8771b8c9b75..b49b868697c341626b78f62ea92f0fbbf084b4ba`, branch `codex/hyperion-dependency-security`, selected checkout `X:/Projects/Hyperion-worktrees/dependency-security`. Bounded closure covers the sole report correction directly atop that head. The supplied package identifies the two dependency commits, explicit accepted-source merge `067e23e8`, and report commit separately. Only four dependency declarations/locks and the report differ from the comparison base.

The authorized security exception is respected: two direct Python minima change (`backend/pyproject.toml:11`, `:22`); Next and lint tooling remain on 15.5 with four parent-specific security overrides and pnpm 9.15.9 (`frontend/package.json:22`, `:38`, `:48`). No application, audit workflow, model, policy, migration or provider changes appear in the final diff.

## Strengths and evidence

- The backend lock changes match the fourteen affected packages and six Torch companions. Torch's Linux/Python markers remain explicit (`backend/uv.lock:2341`); retained upstream metadata supports the mandatory companion pins. All 269 added Python artifact records have SHA256 values and use files.pythonhosted.org; cp312 Linux x86_64 and Windows amd64 wheels exist for the changed native runtime packages.
- Frontend lock metadata and snapshots resolve Next 15.5.27, Sharp 0.35.5, PostCSS 8.5.23, nanoid 3.3.18 and source-map-js 1.2.2 (`frontend/pnpm-lock.yaml:1838`, `:2229`, `:4575`). Semantic inspection separates pnpm serialization changes from dependency changes; framework binaries, Sharp companions and parent/peer resolution changes explain the associated graph updates.
- Independently compared retained production export markers for Linux/amd64/CPython 3.12.15 with actual pip-audit JSON and installed Linux metadata: all three contain exactly the same 104 name/version pins. Audit JSON contains zero vulnerabilities and zero skips. Retained pnpm final JSON contains 66 production dependencies and zero advisories at every severity. Evidence: `.cache/f1-security/production-export.txt:1`, `pip-audit-final.json:1`, `installed-linux.json:1`; `.cache/q2-dependency-audit/f1-pnpm-final.json:1`.
- Retained logs corroborate the 970-test complete prefix, 336 affected tests, 9 baseline checks with one explicitly identified SQL-capture deselection, and final frontend 173 tests/23 files plus successful types/lint/build. The recorded Ruff/mypy results remain report evidence (`f1-security-dependencies-report.md:130`), not reviewer reruns. The deprecation and stale Browserslist notices are existing maintenance noise, not new F1 blockers.
- The retained probe performs real local CPU loading, checks 384 finite normalized values, rejects missing/mutated artifacts after successful loading, and checks London DST. Its output passes without the old position_ids warning (`.cache/f1-security/runtime-context/probe.py:1`, `.cache/f1-security/offline-probe.log:1`). Hash-only checks of current source confirm all five hashes in `final-hash-proof.json`, including unchanged encoder/config and secure locks. Source and C report SHA256 both equal `4e3ad6b0b894f02c13a845e92c93833fe244c5a43612877d4e30b288f60d87e7`.

## Findings

**P0/P1/P2: none.**

**P3 — Closed at `b3a183acabd8e8de5da5e8581cbba5f6af42e8c8`.** `docs/superpowers/execution/2026-10-15-hyperion/f1-security-dependencies-report.md:33` now correctly says `PostCSS direct build dependency |8.5.9|8.5.23`. Compared the complete corrected C report with the original report extracted from the reviewed patch: exactly this one line changed. The separate old transitive 8.5.14 entry is no longer confused with the direct importer. No product correction was needed.

Bounded closure independently confirmed source and C report SHA256 both equal `a337d66097737e6c642c793af29285aedc91424e137ab4a4657bd15c5990532d`. Git show was denied access to X in the sandbox, so the existing reviewed patch supplied the old report for the comparison; no escalation was needed. Direct parentage, clean final HEAD, unchanged four dependency files and the hash-verified Gitleaks correction scan (one commit, zero findings) are coordinator-supplied facts. No product review or validation was repeated.

## Named checks outside the diff and limits

- **Audit-target omission risk:** inspected only the retained export, audit JSON, candidate/advisory metadata and installed graph; evaluated the declared target markers and compared pins. No fresh vulnerability query or audit was run.
- **Stale runtime-proof risk:** inspected only the retained probe, output, final hash proof and test evidence; hashed the named current encoder/config/dependency files and report. No unchanged application code was read. The Node YAML parser was loaded read-only from the selected task's installed dependency to examine lock hunks; no source install or mutation occurred.
- **SQL failure masking risk:** inspected the retained affected-run script: it pins merged HEAD, uses strict shell error handling, saves generated D0 identity before tests, and traps exact teardown. Existing logs support the stated results; no live database inspection or private baseline capture was needed.
- The patch was reviewed in bounded passes, with structured comparison of lock hunks and artifact validation. Sparse-hunk YAML cannot be treated as a complete file; package/snapshot blocks were compared individually. No changed source file was separately reread for review and no Git commands were rerun.
- Clean HEAD and final Gitleaks range are coordinator-supplied facts: literal `c0fc868..b49b868`, three nonmerge commits/218633 bytes/zero findings, four commits including the accepted merge. The earlier accidental 321-commit scan is not substituted for that delta. Live cleanup state, installed environment history and secret-scanner execution are not independently recreated by this review.
- Q1 aggregate workflow and Q2 operating-system/Node image qualification, packaging, backup/restore and live Steam/release gates remain outside F1. The offline image proves the stated dependency/model behavior, not complete application deployment or bitwise embedding equivalence across hardware.

## Assessment

**Task quality: Approved.** The dependency implementation is targeted and the retained evidence supports its declared production target. The sole P3 reporting finding is closed by the bounded correction review; no open findings remain at final HEAD `b3a183acabd8e8de5da5e8581cbba5f6af42e8c8`.

Explicitly declined: helper agents; broad suite/audit/build/model reruns; wider architecture review; source/index/HEAD mutation; original-environment changes; private/account data; advisory suppression; policy/model changes; deployment, cleanup or release certification.
