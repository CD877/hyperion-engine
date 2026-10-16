# R6 current ACL import-isolation fix

The current evaluation CLI now reaches a typed standard-library-only permission helper inside `hyperion.evaluation`, rather than importing the frozen legacy baseline exporter. The permission function body is identical to the frozen implementation (AST comparison, including its PowerShell script, return values, resolve/mkdir/link ordering, POSIX chmod and failure checks). `_output` retains its existing pre-resolution symlink, direct-child and pre-existing-path guards. No ranking, persistence, authentication, contracts, HTTP, encoder, privacy or policy behavior changed.

## Source and runtime identity

Selected checkout: `X:/Projects/Hyperion-worktrees/offline-evaluation`, branch `codex/hyperion-offline-evaluation`. Initial clean head was `2419188d931412476c61236137eb43bc581cffa6`. Exact accepted common base is `e8c9229fd8b2b678cdcda2592ad710fb9d7bea05`. A fast-forward merge correctly refused divergent history; explicit normal merge created `206be0a2f8130092b899a01637981ff58a1127b6` without conflicts. Its tree is byte-identical to e8. No reset, recapture or original checkout mutation occurred. Own code/test fix is `71e1901b6b896799e4eedf1e9ae3576f076ce7ba`; the report commit and final clean head are supplied in a separate postcommit C attestation.

All checks used `X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe`, mypy1.20.1, from the selected `backend` directory, with `PYTHONDONTWRITEBYTECODE=1` and explicit `PYTHONPATH=X:/Projects/Hyperion-worktrees/offline-evaluation/backend/src;X:/Projects/Hyperion-worktrees/offline-evaluation/backend`. Actual `hyperion.__file__` and new helper `__file__` resolve under that selected checkout, not the interpreter's editable F1 checkout. Dependency lock SHA256 remains `b43b4d8706ab6311e2257b738ef52d8d0344dcf131ce2d7663ad596b0bec84cf`. Full strict configuration remains `packages=["hyperion"]`, `mypy_path="src"`, `strict=true`; no ignore, cast, follow-import or configuration relaxation was added.

## Actual RED and the Q1 discrepancy

Q1's historical actual57-error receipt remains unchanged at C `.cache/q1-workflows-authoring/q1-common-e8-mypy-output.txt`, SHA256 `d3bee5ccb50760ff3f7467fd17c7313cae9bdbbb76a7cce85a881ea87a4963ab`. It records secure Python `-m mypy`, cwd `X:/Projects/Hyperion-worktrees/browser-workflows/backend`, selected src+backend PYTHONPATH, common e8 tree and strict configuration. The failures concern the imported frozen exporter and its obsolete APIs.

The author did **not** reproduce those57 diagnostics. Before the fix, both ordinary and no-incremental selected-checkout runs passed141 sources. After the protected HTTP window ended, a bounded comparison ran both selected and Q1 checkouts with their respective explicit src+backend PYTHONPATH, the same interpreter/configuration, `--no-incremental --verbose`, and separate newly owned C cache directories. Both passed141 sources (6152 resolved modules each). Both verbose logs explicitly parse their own `backend/evaluation/export_baseline.py`; an absent backend path or skipped exporter import therefore does not explain the difference. The prior diagnostic-state/environment difference remains unresolved. No claim is made that the actual57 was reproduced or that their disappearance proves this fix. No further provenance fishing or broad rerun was performed.

Fresh comparison receipts, under C `.cache/r6b-stage/`:

| Receipt | SHA256 |
| --- | --- |
| mypy-offline-provenance.txt | 113d4e10f6bd40cd8832bc4ea532a1cbad72ce2b3a7ebc86dcdf99617e3a35c2 |
| mypy-q1-provenance.txt | 3862909627c6c7b451af14a7b219662290857d0120d37f22b1d00dc99523539c |

The independent meaningful regression RED is `test_current_output_does_not_import_frozen_exporter`: a synthetic import fence raises only when the current CLI crosses into `evaluation.export_baseline`. On the unchanged e8 runner it failed at runner.py47 with `AssertionError: current output crossed frozen exporter boundary` (1 failed). After isolation it passes while actually creating a restricted temporary directory. This boundary also matters for packaging: the frozen `backend/evaluation` tree is excluded from the current runtime image; `backend/src` is copied.

## Verification and failures

Commands below use the full secure interpreter specified above, selected backend cwd and environment. For the fresh provenance comparison, the Q1 invocation used Q1's own explicit src+backend paths/cwd and wrote only C scratch cache/logs; no Q1 worktree/cache was written.

```powershell
python -m mypy --no-incremental --cache-dir <owned-C-cache-per-checkout> --verbose
python -m pytest tests/evaluation/test_private_directory.py::test_current_output_does_not_import_frozen_exporter -q -p no:cacheprovider
python -m pytest tests/evaluation/test_private_directory.py tests/evaluation/test_cli.py -q -p no:cacheprovider
python -m ruff format src/hyperion/evaluation/private_directory.py src/hyperion/evaluation/runner.py tests/evaluation/test_private_directory.py
python -m ruff check src/hyperion/evaluation/private_directory.py src/hyperion/evaluation/runner.py tests/evaluation/test_private_directory.py
python -m ruff format --check src/hyperion/evaluation/private_directory.py src/hyperion/evaluation/runner.py tests/evaluation/test_private_directory.py
python -m mypy --cache-dir <owned-C-cache>
python -m mypy
git diff --check
```

Final results: **full strict mypy142 sources passed**, **7/7 affected synthetic CLI/ACL checks passed in4.36seconds**, Ruff passed,3 files already formatted, diff check passed. The suite tests no frozen-exporter dependency; actual Windows protected DACL with exactly current-account/SYSTEM Allow rules; a quoted/resolved temporary path; denial when ACL verification fails; and existing/direct-child/symlink guards. Existing synthetic CLI freeze/replay checks remain offline and cannot connect. POSIX execution was not available on this Windows host; the POSIX body is preserved exactly by AST comparison. The helper annotation is `str | os.PathLike[str] -> dict[str, bool | str]`; it introduces no runtime input coercion beyond the existing Path resolution.

One initial test-copy command incorrectly prefixed `backend/` while already in backend cwd, so no destination/test existed and no test ran. Correcting the destination yielded the actual RED above. A read-only file listing queried a nonexistent C `.cache/r6b` path; actual tools are in `.cache/r6b-stage` and the selected checkout's ignored `.cache/r6b`. No source mutation resulted. Ruff formatted one test-file line before final checks. The known commit hook warned that gitleaks was not on PATH; explicit checksum-verified scans below supply the actual evidence.

All subprocess checks were held while P1's real TCP HTTP window was active (06:44:08.742 to HTTP-DONE06:52:50 UTC); only C staging edits occurred in that window. Parent was notified when all bounded CPU checks finished. No SQL, Docker, model, provider, saved-corpus audit, reranking,900 fill or HTTP retry was run for this fix.

## Preservation and explicit runtime COPY delta

Frozen exporter remains Git blob `a25502a50d8d5c462bd4b236ead9c91d21a16ffa`, SHA256 `3efb2d0f66b052b8be1a514bcf4b14c95c37f23daaeb0238213f57f196572854`. All140 other existing `backend/src` files are blob-identical to accepted e8, covering P1 HTTP/service/current/encoder/privacy and all remaining existing components. Only the current evaluator runner changes and the new helper is added; tests/report are the other owned files. No performance process is relabelled to this source.

The runtime Dockerfile `COPY src ./src` and `.dockerignore` `!src/**` already include both leaf and runner. Exact new runtime inputs are:

| Host repository path | Runtime destination | SHA256 |
| --- | --- | --- |
| backend/src/hyperion/evaluation/private_directory.py (new) | /opt/hyperion/backend/src/hyperion/evaluation/private_directory.py | f56ae44602ca84bd3a4ecb4145857c41542f080941c13e8caa0ec0b53fe53d5d |
| backend/src/hyperion/evaluation/runner.py (modified) | /opt/hyperion/backend/src/hyperion/evaluation/runner.py | bff57de5b4ae2253cba8a5bbf6e36d1e91c9de27208091d916945c9349a37032 |

Unchanged SHA256: pyproject `71726c8d2a1bfcd11c152a88c154daefe453486f9a251eb52588b6fec4714557`; Dockerfile `91f6e37304417270f7790d20bc9b9675ce29dc69e513331f249bc01df0f445bd`; .dockerignore `eaec3d2d352711beaec4628f013ae3bf89dbadd349edd255a384c105ac3a4dd1`; historical application-build-inputs.json `ac3b15b417f77d27115e48ed9883a3624ae893e5251381f89df3b7af42d06238`. That historical manifest and existing image are not silently updated or claimed to contain this delta. Parent owns the refreshed image/input mapping after this handoff.

Read-only hash/size/ignore checks verified all21 original payloads/22 direct files under the protected original dated directory, original manifest SHA256 `1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f`, all58 saved comparison files including45 canonical outputs, and unchanged audit-v3 SHA256 `57b73194e6beafbf435807d657cb2e92c29d99b38457a50c7c7913983127d086`. Read-only .NET ACL checks verified29 paths: dated root,22 originals and6 owned derived directories, two Allow rules for current account and SYSTEM, directories protected. No original ACL/hash/ignore rule was changed; no raw private payload was parsed, printed or copied. Only manifest/receipt hash-map metadata and file byte hashes were inspected.

Sanitized preservation receipt C `.cache/r6b-stage/typecheck-preservation.json` SHA256 `b8e19ecddacd51cec66f097b1771eb7df88dc63a5c9e1af94db5cd4db5071a27`; authoring read-only checker `.cache/r6b-stage/typecheck-preservation.py` SHA256 `1e52cb1044bed3230905700bbb17ef81f6cd76413991ca52bbd62975d20247ed`. These contain no raw private title/ID/history. Prior R6 storage PASS/HTTP FAIL stay attached to original measured1d1ff40. P1's independently completed later gate is parent-owned evidence and is not rerun or reattributed here.

## Scan, cleanup and handoff

Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` was verified before use; process GITLEAKS_CONFIG overrides were removed and output redacted100. Exact staged code patch scan passed (7.26KB, zero leaks); actual receipt is `C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/r6b-typecheck-staged.json`. The report patch and final committed own delta are scanned separately after report staging/commit:

```powershell
git diff --cached --binary | gitleaks stdin --redact=100 --no-banner --report-format json --report-path <protected-temp>/r6b-typecheck-report-staged.json
gitleaks git --log-opts=206be0a2f8130092b899a01637981ff58a1127b6..HEAD --redact=100 --no-banner --report-format json --report-path <protected-temp>/r6b-typecheck-final-committed.json
```

The merge boundary is used to scan only own fix/report commits; accepted divergent history is not mislabelled an owned delta. Exact final scan result/head/clean status and report-byte equality will be recorded in the separate postcommit C attestation. Source report and this C report copy are intended byte-identical; no self-referential postcommit append is made here. No new service/container/SQL target was created, no checker process remains active, and scratch logs/caches remain ignored outside source. Same original R6 reviewer is requested to inspect only this narrow accepted-e8 delta; no new broad review or helper was started.
