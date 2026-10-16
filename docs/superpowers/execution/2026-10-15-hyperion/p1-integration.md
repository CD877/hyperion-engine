# P1 implementation and final HTTP acceptance — complete

The same Astra reviewer closed the actual gate after inspecting every sample,
the genuine 900-run/90-day fixture, all 141 product hashes, 11 model files,
real TCP protocol, original guarded pool of two connections, response/status/
quota assertions, protected snapshot and exact cleanup. The unchanged protocol
passed: 100 measured GETs plus five warmups gave p95 **401.2685 ms ≤ 500 ms**;
100 measured POSTs plus five warmups gave p95 **3569.2181 ms ≤ 5000 ms**. GETs
built no profiles; all 105 POSTs returned 201 with paid quota zero. No P1 issue
or evidence request remains.

Measured source remains `9063018057ba087803636f4c4149f874f79028d3`. The report-only
commit `c479247c624a6f2244c9a2f401ba2d7095e7a9dc` was mechanically adopted as
`8559048a201b2dcc92111d586f671df2e7247e04` onto clean d1e717e. Its report blob
matches SHA256 `b6ef2fdf90e19f56669f3b75dd70171845245f2006ca601f7931cedc56e73103`.
No product code changed. See [same-reviewer closure](p1-http-latency-task-review.md).

Actual final receipts have these SHA256 identities:

| Receipt | SHA256 |
| --- | --- |
| http.json | 70656daf1d2146b647c9823ca30f40430a68f287ce592472161eaddedf7801a8 |
| result.json | b28625bae70298e250d2675a02070d6eb58a8a303dda20d7e4e9f5976b251f58 |
| cleanup.json | 698aae6a0c126ad264a105b200d3842028a88dc351e5f714b3522e977066fc0f |

The exact 2bbd61e42cd2 target resources, PID and generated environment file are
absent after awaited app shutdown, socket close, pool disposal and guarded D0
teardown. The retained snapshot is 111,486,279 bytes, SHA256
`e80884b1b4f3f5ba07d9c39f676a353d2faba70ec7dbe9bd6261c0ce70f52b36`.
Its parent DACL is protected; the file inherits only the current account and
SYSTEM, exactly two principals. The shared GIN is 5,054,464 bytes, separate from
the 1,032,192-byte postload diagnostic index. Historical source 1d1ff40 retains
its 224.0546875 MiB storage pass and failed HTTP measurements; this fixture does
not recertify storage. Final common-source Q1, refreshed image/input mapping,
genuine Steam, Q3 artifacts and overall M2 remain separate gates.

## Historical integration checkpoint

# P1 performance implementation integration; final gate pending

Reviewed selected source `X:/Projects/Hyperion-worktrees/http-latency`, base `82b82fb5444f1b77bb789650b38c867bd32d0c95`. The single fresh combined Astra review approved initial clean `0bbd9f4416be94cb24bf6481eb031e1890567148`, then the same reviewer approved the bounded `0bbd9f4..9063018057ba087803636f4c4149f874f79028d3` read-validation fix. No implementation defects remain; minor P1-R1 unsupported payload-size wording is corrected. See [review](p1-http-latency-task-review.md) and [causal/tests/failures](p1-http-latency-report.md). Implementation acceptance does not pass the pending final HTTP gate or M2.

Four original nonmerge commits were mechanically cherry-picked onto accepted82b82fb, without conflict, ending at `e3e2123b0a022ff14d3b4f738012e02098c695d2`: `87ad2e3→feeb3e5`, `7afd788→6276c0f`, `0bbd9f4→359e01e`, `9063018→e3e2123`. All nine owned paths exactly match reviewed9063018; range diff checks pass. The coordinator authored no product fix. The reviewer verified actual187 affected and82 merged-Q2 checks, migration0012→0013→0012→0013, plus62 read-fix checks. Final common-source Q1 remains required; these historical scopes are not a fresh full aggregate.

Changes reuse fixed validation schemas, add the explicit shared-public tag-key normalizer/GIN migration0013, and reuse one immediately returned validated StoredContent inside envelope creation. Both complete owner/candidate/digest validation boundaries remain. No runtime DDL, policy/scoring/seed/provenance/cap change, cross-request data cache, quota/history change or host/DB tuning was introduced. Shared index1032192B is separate from per-user storage.

The first genuine10-run read preflight failed:30 measured+5warmups all200, zero profile builds, p95568.4768ms. CPU evidence identified three full canonical validations perGET. The bounded third-validation removal then passed a fresh30+5 preflight: p50234.7395ms/p95389.1944ms/max397.3848ms, same54986B body, all200/zero builds. These preliminary checks do not replace the retained900-history100GET+100POST final gate. Both sets of values remain preserved. Actual900 storage PASS224.0546875MiB and old full HTTP failure GET546.658/POST8237.231ms remain identified with source1d1ff40; neither is relabeled as this new source.

New strict target2bbd61e42cd2 is building90×10 genuine service successes on frozen9063018. Final timed samples wait for the coordinator's explicit heavy-build-complete barrier. The corrected ignored runner restores the original guarded pool2 binding after preliminary app shutdown and records phase/connected identity proof. Source/environment/model/runner/sample/count/cleanup receipts are required before final gate acceptance. No result is inferred from an active fill.

Final application images may now be built from the exact accepted integration source with explicit schema0013 migration and targeted readiness/smoke proof. Existing datastore security/restore qualifications retain their original source/image mapping. Genuine Steam, final common-source Q1, complete Q3 and whole-branch review remain pending; M3/M4/public remain unassessed. No original data or configuration was modified and no public distribution is authorized.

Actual checksum-verified Gitleaks8.30.1 scan of literal committed range `82b82fb5444f1b77bb789650b38c867bd32d0c95..097297ca0d94bd2d4b49c8c3df987dfef5e1c0de` inspected **6commits/79315bytes**, exit0 and zero findings. Redacted receipts are in C staging `.cache/p1-integration/82b-to-097297c.{log,json}`. No allowlist/scanner override was used. This later result-only note lies outside the committed range and receives its staged hook check; source/test/image records remain distinct from evidence-only commits.
