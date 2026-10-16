# F1 production dependency security — review handoff

Status: ready for one fresh combined security/spec/quality review. Actual production audits, complete backend compatibility prefix, adopted U4/R3 affected checks/statics and Linux model proof pass. No remaining author implementation item is known. This is not Q2 package/restore completion or private-release acceptance.

## Selected source and ownership

New checkout `X:/Projects/Hyperion-worktrees/dependency-security`, branch `codex/hyperion-dependency-security`, created only after exact-path absence checks at accepted `b6f074850784293dddf10be3a4211da05307185f`. Initial status was empty. Git common directory points to the preserved original repository; this is a linked worktree, not a copied tree. The parent explicitly selected this X path; the native worktree tool cannot select that path from the C staging project, so the exact-path Git fallback was used.

Own dependency commits:

- `adc70bbb2a6865ba2591f4edb4b5a48405ff87ed`: backend declarations/lock and frontend declarations/lock only.
- `006148eb9cd772c042dd61e99f737822e025f73b`: narrow nanoid from initially selected3.3.20 to the verified minimum secure3.3.18.

Parent explicitly authorized the single accepted-source refresh `c0fc86868342fd3cf2d3238bb737d8771b8c9b75`. It was merged without conflict at `067e23e8be2429b9072b15292a81fe5223fcfa95`, preserving both own dependency commits and R3’s `[tool.ruff.lint.isort] known-first-party=["hyperion"]`. The exact final comparison base is c0fc868; the report-inclusive HEAD is supplied in the coordinator handoff because this report cannot self-embed its own commit. Against that base, only four dependency paths and this report differ.

Only four product dependency paths changed. No application behavior, policy, model identity, migration, provider configuration, original runtime, old worktree, private capture, operator credential or deployment was changed. F1's coordinator ruling explicitly authorizes these minimum compatible security fixes despite the earlier lock freeze. No helpers or additional service/framework were used.

## Actual RED and targeted resolution

The exact accepted production locks failed the existing security workflow. Initial pnpm audit:62 production dependencies,36 records (2critical/19high/13moderate/2low), exit1. Official PyPI per-version readiness queries found14 affected Linux production packages,78 records/40 distinct package advisories after ID+alias deduplication, zero query errors. That initial metadata query was not represented as pip-audit.

Affected-version matches are not claims that every vulnerable feature is reachable in Hyperion. Examples: the Windows-hosted Next issue is platform-specific; Pydantic's NestedSecretsSettingsSource is not the ordinary BaseSettings/.env source used here; Torch JIT requires a separate local execution path; the model loader already verifies an exact allowlisted local artifact. All affected packages were nevertheless resolved without suppressing the existing audit gates.

The unchanged security workflow still requires production pnpm audit and pip-audit. No advisory ignore, baseline suppression, severity reduction or blanket audit-fix command was added.

### Frontend

| Package | Accepted lock | Secure lock | Reason |
| --- | --- | --- | --- |
| next / matching eslint-config-next |15.5.15|15.5.27|Minimum published15.5 patch satisfying all active matched framework fixes; existing major retained. |
| sharp |0.34.5|0.35.5|All three matched inherited native-library advisories; supported by Next15.5.27's `^0.34.3 || ^0.35.4` range. |
| PostCSS under Next |8.4.31|8.5.23|Next still exact-pins8.4.31, requiring the narrow `next>postcss` override. |
| PostCSS direct build dependency |8.5.9|8.5.23|Same affected source-map implementation; direct minimum raised to8.5.23. |
| nanoid under PostCSS |3.3.11|3.3.18|Maximum of all three matched fixed floors; Node/module major retained. |
| source-map-js under PostCSS |1.2.1|1.2.2|Patched indexed-source-map resource bound. |

Next and its lint configuration are pinned exactly15.5.27 so the new lock does not drift to a later patch while qualifying this minimum. Four parent-specific overrides cover only Next→PostCSS, Next→Sharp and PostCSS→nanoid/source-map-js. pnpm remains9.15.9. React, frontend framework major and unrelated pre-existing versions remain unchanged; Sharp/Next platform binaries and required new native-loader companions follow their parent versions.

The first targeted PostCSS8.5.18 result still failed with one moderate [incomplete fix advisory](https://github.com/postcss/postcss/security/advisories/GHSA-fxqj-rqcc-2cmp). Its primary record requires8.5.23; that published version was verified and selected. The failed intermediate result remains `.cache/q2-dependency-audit/f1-pnpm-green.json` despite the historical filename. It is not a passing audit. The final result is `f1-pnpm-final.json`.

Primary examples: [Next AVIF optimization RCE](https://github.com/vercel/next.js/security/advisories/GHSA-2xp9-vwfh-vxw4), [Sharp/librsvg](https://github.com/lovell/sharp/security/advisories/GHSA-wq5f-xc86-pv6w), and the PostCSS incomplete-fix record above. Published package metadata and complete initial/final advisory IDs are retained locally.

### Backend

Each candidate was verified against official PyPI per-version metadata for publication, non-yanked files, Python compatibility and current active advisory data before resolution. `uv lock --upgrade-package NAME==VERSION` targeted the affected entries rather than upgrading the whole graph.

| Package | Accepted lock | Secure lock | Primary basis |
| --- | --- | --- | --- |
| aiohttp |3.13.5|3.14.3|[Latest affected parser boundary](https://github.com/aio-libs/aiohttp/security/advisories/GHSA-cq5v-8q36-5273); includes prior fixes. |
| anyio |4.13.0|4.14.2|[TLS hostname boundary](https://github.com/agronholm/anyio/security/advisories/GHSA-82r6-8w77-94w6) and worker-pipe fix. |
| fsspec |2026.3.0|2026.6.0|[Reference filesystem template execution](https://github.com/fsspec/filesystem_spec/security/advisories/GHSA-27vj-qcqg-25rc). |
| idna |3.11|3.15|[Complete resource-limit fix](https://github.com/kjd/idna/security/advisories/GHSA-65pc-fj4g-8rjx). |
| Mako |1.3.11|1.3.12|[Windows traversal](https://github.com/sqlalchemy/mako/security/advisories/GHSA-2h4p-vjrc-8xpq). |
| multidict |6.7.1|6.9.1|[C items-view reference leak](https://github.com/aio-libs/multidict/security/advisories/GHSA-54p9-h82j-f925). |
| pydantic-settings |2.13.1|2.14.2|[Nested secret symlink boundary](https://github.com/pydantic/pydantic-settings/security/advisories/GHSA-4xgf-cpjx-pc3j). |
| sentence-transformers |5.4.1|5.6.0|[Local-model trust bypass](https://github.com/advisories/GHSA-jhr6-gm9c-rqjv). |
| setuptools |81.0.0|83.0.0|[Source-distribution exclusions](https://github.com/pypa/setuptools/security/advisories/GHSA-h35f-9h28-mq5c). |
| soupsieve |2.8.3|2.9|[Complete selector resource fix](https://github.com/facelessuser/soupsieve/security/advisories/GHSA-gjv8-xp57-g29c), including prior fixes. |
| starlette |1.0.0|1.3.1|[Form limits](https://github.com/Kludex/starlette/security/advisories/GHSA-82w8-qh3p-5jfq), including earlier URL/method fixes. |
| torch |2.11.0|2.13.0|[Published affected/fixed range](https://github.com/advisories/GHSA-rrmf-rvhw-rf47). |
| transformers |5.5.4|5.10.1|[Tokenizer write boundary](https://github.com/advisories/GHSA-xrqw-3rrv-vx5w); current advisory query also excludes the older custom-generation range. |
| urllib3 |2.6.3|2.8.0|[Latest matched redirect boundary](https://github.com/urllib3/urllib3/security/advisories/GHSA-vxq7-64xx-v4gw), including prior fixes. |

Transformers5.10.0 is yanked: upstream describes an accidental old-main release missing fixes.5.10.1 is the first non-yanked published candidate at/above that security floor. The empty `fixed_in` list on GHSA-x9r9-c232-4q39 does not imply every later release remains affected: its current range ends at5.8.1; actual final pip-audit reports no match. No finding was ignored.

Only the two affected direct dependency minima changed in pyproject: pydantic-settings>=2.14.2 and sentence-transformers>=5.6.0. Existing FastAPI0.135.3 already permits Starlette>=0.46.0 without an upper bound, so no FastAPI upgrade was necessary. All other Python versions are retained except six Torch-mandated Linux companions: cuda-toolkit13.0.2→13.0.3.0, nvidia-cublas13.1.0.3→13.1.1.3, nvidia-cudnn-cu139.19.0.56→9.20.0.48, nvidia-cusparselt-cu130.8.0→0.8.1, nvidia-nccl-cu132.28.9→2.29.7 and triton3.6.0→3.7.1. No new stack/broker or application algorithm was introduced.

## Actual production audit results

Official [pip-audit2.10.1](https://github.com/pypa/pip-audit/releases/tag/v2.10.1) wheel was downloaded from files.pythonhosted.org and verified against official PyPI SHA256 `99ef3f600a317c1945f1e89e227ef26e1c2d618429b8bd3fa6f4f7c440c4611a` before installation in the new C `.cache/f1-security/audit-tool` environment. Tool and its dependencies were not added to the app/global/original environment. Version output is exactly `pip-audit 2.10.1`.

```text
uv export --frozen --offline --format requirements-txt --no-dev --no-hashes --no-emit-project
python -m pip_audit --strict --no-deps --disable-pip --progress-spinner off --desc off -r production-linux-py312.txt -f json -o pip-audit-final.json
pnpm audit --prod --audit-level high --json
```

The complete uv export was filtered using standard Requirement markers for Linux/amd64/CPython3.12.15. Every production transitive requirement is explicitly pinned;104 unique package/version entries were audited. `--no-deps --disable-pip` prevents redundant package installation/resolution for this complete locked graph, not vulnerability checks. pip-audit recommends hashed input; the original uv.lock retains artifact hashes and the subsequent frozen install validates those bytes.

Final actual pip-audit: **104 packages,0 findings,0 skipped,exit0**. Final pnpm: **66 production dependencies,0 advisories at every severity,exit0**. Complete local evidence is in `.cache/f1-security` and `.cache/q2-dependency-audit`; no secret/private payload was queried. Neither command used ignore/fix flags.

## Isolated runtime and compatibility evidence

`uv sync --frozen` created only this checkout's new backend .venv:97 packages, Python3.12.13. `pnpm install --frozen-lockfile` created only this checkout's node_modules:460 packages, pnpm9.15.9/Node22.19.0. The original dependency environment was used read-only to locate/bootstrap the separate runtime; no sync/install targeted it. .venv/node_modules/.next were verified ignored, and Git status was clean after the dependency commits.

Initial complete backend command, explicit Git Bash path and saved strict D0 source:

```text
C:/Program Files/Git/bin/bash.exe C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/f1-security/run-backend.sh
backend/.venv/Scripts/python.exe -m pytest -q --tb=short
```

**970 passed,0 failed,0 skipped in514.00seconds.** Actual source imports resolve to dependency-security/backend/src; tzdata2026.5 is from the new runtime. D0 project/run `hyperion-test-ae034d04c433` / `ae034d04c433` was generated by the unchanged helper, with loopback/Compose/connected identity verified by unchanged fixtures. Exact ID/project/env path was saved before tests and teardown. Only that project's PostgreSQL/Redis/network and `/tmp/hyperion-test-ae034d04c433.WJMU9n.env` were removed by the unchanged helper. Exact container/network/volume label queries returned empty; cleanup exit0. No SQL skip, fallback or live target.

Initial pre-refresh frontend: **138 tests/16 files passed**, typecheck passed, lint passed, production build passed all7pages. `next lint` deprecation and old Browserslist data warnings were recorded without unrelated upgrades. These checks predate the accepted U4/R3 refresh and are prefix evidence only. These prefix results are supplemented by the final adopted-source checks below.

### Real Linux model proof

Task-only image source was archived from exact own `adc70bbb2a6865ba2591f4edb4b5a48405ff87ed`; backend dependency bytes are unchanged by006148e. Explicit allowlisted160-file context contains source, locks, exact11-file public model and sibling license/attribution only; no .env/.git/private capture/runtime/log/backup file. Source/archive/context hashes are retained in runtime-inputs.json. Backend uv.lock SHA256 is `b43b4d8706ab6311e2257b738ef52d8d0344dcf131ce2d7663ad596b0bec84cf`.

Frozen Linux install used uv0.11.7/Python3.12.15 with `uv sync --frozen --no-dev --no-install-project --no-build`. Actual build completed exit0 in278.8080208seconds. Image `hyperion-f1-security-runtime:adc70bb`, ID `sha256:0d20edcd270c5ab2ce82518da346160ec514e304f47b2c9407cb46c358c4aa77`, **2,998,870,456bytes**, linux/amd64, named UID/GID10001. Exported amd64 manifest `sha256:00b73503cc4a27ffed6b463854962081acec8567c23b7a3eff70e8dbc735e441`, config `sha256:c8da8781d36c50b12daef1a1029e5db690f474c98cc0004e4e4d438a2559d67b`.

Actual probe used `docker run --rm --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,size=256m --cap-drop ALL --security-opt no-new-privileges --pids-limit256 --cpus2 --memory4g`, no host mounts/ports/socket. Exit0 in14.9350134seconds:

- Exact11 files/91,578,367bytes retain the canonical338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d manifest and pinned model revisionc9745ed1d9f207416be6d2e6f8de32d1f16199bf. Source/lock hashes and module origin were asserted.
- sentence-transformers5.6.0/transformers5.10.1/torch2.13.0 with unchanged hub1.11.0/tokenizers0.22.2/safetensors0.7.0 load locally on CPU under namedUID10001. Synthetic input yields384finite values, normalized norm1.000000020694947. No historical vector stamping, remote model/code fetch or learned-policy change.
- Missing directory and changed README both fail verified identity/load, including after a successful load. The original artifact remains verified afterward.
- tzdata2026.5 with PYTHONTZPATH empty/TZPATH=[] gives London winter12:00+00:00 and summer13:00+01:00 for the two fixed UTC-noon samples.
- The updated loader did not emit the older embeddings.position_ids warning. No warning filter, source/model rewrite or deletion of historical failed/warning evidence occurred. This probe does not claim bitwise equivalence across all hardware/library versions.

A second metadata-only, network-disabled container proved the actual installed Linux package graph exactly equals all104 audited pins, with no missing or additional package. `final-hash-proof.json` proves uv.lock, both frontend audited inputs and encoder/config bytes unchanged across the accepted-source merge; the only pyproject change on adoption is the preserved Ruff section. This permits reusing the exact audited/model-probe evidence without relabeling the old task image or repeating a large build.

The --rm probes left no task container. Public image/cache/model inputs are deliberately retained. Historical Python/uv base digests qualify this dependency comparison only; final Q2 must refresh/qualify operating-system and Node security patch inputs before shipping. No full application/package/restore, public ingress or private release is certified by this image.

## Final accepted-source checks, cleanup and author review

At exact merged067e23e8, the NEW secure runtime ran the complete affected R3 selection:

```text
python -m pytest tests/recommender tests/decision tests/profile tests/data/test_ranking_adapters.py tests/data/test_run_inputs.py tests/data/test_run_routes.py tests/data/test_run_trace_references.py tests/data/test_run_quota.py tests/data/test_private_api_fixture.py -q --tb=short
python -m pytest tests/evaluation/test_export_baseline.py -q -k 'not immutable_legacy_sql_capture' --tb=short
python -m ruff check .
python -m ruff format --check .
python -m mypy
pnpm install --frozen-lockfile
pnpm test
pnpm typecheck
pnpm lint
pnpm build
```

Results: **336 backend tests passed in100.52seconds**; baseline compatibility **9 passed/1 deliberate SQL-capture deselection in8.90seconds**. This deselection is not called SQL coverage; the complete970-test prefix already ran without skips. Ruff clean, **257 files formatted**, configured strict mypy **135 source files clean**. Final adopted U4 frontend **173 tests/23 files passed** (Vitest17.96seconds); typecheck, lint and production7-page build pass. pnpm command durations were install2.10s/test19.37s/types6.60s/lint6.50s/build30.52s. No full970-test repetition was justified after the explicit source refresh; Q1 still owns its fresh whole integrated workflow/browser gate.

Final SQL run used only generated D0 run43aaa7018e5a/projecthyperion-test-43aaa7018e5a, saved before teardown. The unchanged guard verifies loopback/nondefault port, generated role/database/project/sentinel, actual Compose labels and connected identity. Exact environment `/tmp/hyperion-test-43aaa7018e5a.Krl5X5.env`, both own containers and default network were removed by unchanged D0 down. Exact container/network/volume label queries are empty; both this and prefixae034d04c433 environment files were independently confirmed absent with explicit Git Bash. No task container/worker/test process remains. Public task image/cache/tool/model copies are retained for Q2 reuse. Original Hyperion PostgreSQL/Redis and both unrelated Sentinel PostgreSQL services still have their original2026-10-15T09:36:02Z start times. No prune, host tuning or unrelated stop occurred.

One final author self-review checked the own four-file dependency delta, minimum fixed/non-yanked releases and parent constraints, unchanged unrelated lock versions, actual audit/install graph equality, unchanged model identity, merge preservation, complete check evidence and cleanup. No application compatibility correction was needed. The intermediate incomplete PostCSS fix, yanked Transformers candidate, console-only Unicode diagnostic failure and detected/restored pre-commit description encoding change remain qualified; no failed command is relabeled a pass. The final product diff contains no encoding-only description change.

Hash-verified Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` produced zero findings for both own staged dependency commits. Final report-inclusive committed delta scan and clean HEAD are supplied with the exact commit in the coordinator handoff. No new allowlist/baseline, unredacted output or private capture entered the scan scope.

This completes the author's F1 dependency-security scope for independent review. Full Q2 packaging, current OS/Node image patch selection, durable journal/backup/restore proof and Q1/Q3 release gates remain separate required work. No private-release completion, public exposure or publication is claimed.
