# R6a compatibility integration

The reviewed baseline SQL compatibility sequence was cherry-picked to `codex/hyperion-private-release` in the approved order. Source commits and integration commits:

| Source | Integration |
|---|---|
| `5f6b363515006849c585b30d9207da1cc9c1418d` | `aa7fde0` |
| `7d5ad71a2c417c5fbb0d0d1dd69868418752ee4f` | `40a2879` |
| `3f4de19b0ea1b79086f91e26057fe2dadeb0f721` | `0a24551` |
| `6d7a00df8b9cd14432f61692d26c690d7a077137` | `bf9e8a3` |

At base `236e6c3339b59a79de40a82456df12bf041b20bf`, the sorted changed path sets are identical between source and integration: `backend/tests/evaluation/_baseline_sql_cases.py`, `backend/tests/evaluation/legacy_baseline_runner.py`, `backend/tests/evaluation/test_export_baseline.py`, `docs/runbooks/baseline-export-tests.md`, and this task's `r6a-compat-report.md`. The exact-range diff check is clean. Product `backend/src` and `backend/evaluation/export_baseline.py` were unchanged by this sequence; the existing R1 and A10 integration notes remain unchanged. The task review was copied to this integration directory.

Verification is inherited from `r6a-compat-report.md`: 8 passed/1 deselected; 10 passed including four original child SQL cases; final database/import boundary proof 1 passed including four child SQL cases; cleanup regression 1 passed; focused mixed-boundary replay 1 passed including four child SQL cases; Ruff check and format check passed for three owned files; staged Gitleaks scan reported zero findings. Integration did not rerun SQL. This is test-only compatibility evidence, not a release or full-suite claim.

CI must provide exact Git object `94e5559f1c0a45e275d0f92435c24511aa4da71a` locally. The tests do not fetch it and fail clearly if absent. Current-head/legacy isolation and missing-object behavior have reviewed coverage. Existing ignored R6a private baseline artifacts and the original main were preserved.
