# Current evaluation ACL isolation — accepted integration

The same R6 Sol reviewer approved the narrow fix at
`dd5fc13f11220b335be5d2ca2d0e842bb0414813`, with no new important finding.
Starting from clean `8559048a201b2dcc92111d586f671df2e7247e04`, the coordinator
mechanically adopted the two owned commits: code/test `71e1901` became
`2e7154b`, and report `dd5fc13` became
`cb1f78ac094ea2e5ed400e001ad1ee08095961b9`. All four owned files exactly match
the approved producer blobs. The worktree and whitespace checks are clean.

The current evaluation CLI imports its permission helper from the typed current
package. Its function body is AST-identical to the frozen exporter helper;
path guards, Windows permission verification, POSIX chmod and failure behavior
remain intact. The frozen exporter is unchanged. No typecheck scope, policy,
ranking, authentication, persistence, privacy, dependency or container control
was relaxed. See [review](r6b-evaluation-task-review.md) and
[producer evidence](r6b-typecheck-fix-report.md).

The meaningful regression fails on the old runtime import and passes after the
extraction. The author ran seven affected CLI/permission checks, strict mypy
over 142 current files, and scoped Ruff/format checks successfully. The reviewer
independently compared the committed function bodies. The historical Q1
57-error typecheck result remains unreproduced and unresolved: two bounded fresh
comparisons passed before the fix while resolving the legacy exporter. Neither
the producer nor integration claims a demonstrated 57-to-zero causal result.
The final Q1 common-source typecheck and full backend/browser matrix remain
required and are now delegated against exact cb1f78a application inputs.

Only two backend runtime COPY inputs change: the current evaluation runner and
the new private-directory helper. All 140 other existing current source blobs,
the frozen exporter, locks, model and protected captures remain unchanged.
Q2 is refreshing images and manifests from exact cb1f78a; the older adbd17e
images remain historical. Q3 is refreshing its application input manifest from
the same source. P1's final timing still names measured source 9063018; the ACL
change does not relabel that process or its evidence. Its HTTP, generation,
persistence and encoder components remain byte-identical.

The source/C producer report SHA256 is
`14220d7c904b1eac651c4a94986292f931db7067fe78e081428badcf3a645c40`.
The separate C attestation records clean producer head and its actual pinned
Gitleaks scan of the two owned commits after merge206be0a2, approximately
17.26 KB with zero findings. No SQL, model audit, saved-output reranking,
900-run fixture or HTTP measurement was repeated for this change. Overall
private-release acceptance still requires the remaining common checks, runtime
mapping, artifacts and genuine Steam flow.

Actual coordinator scan: checksum-verified Gitleaks8.30.1 inspected literal committed range d1e717e7834514fdc3de8758ab1205dbf115f948..8e55bf5b420251e95231ea1098bb863aacdaa37e: four commits,48,192bytes, exit0, zero findings. Report JSON SHA25637517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570; C .cache/r6b-typecheck-integration/d1e717e-to-8e55bf5.{log,json}. Normal staged hook inspected19,833bytes with zero findings. This later result-only note lies outside the scanned range; application source remains cb1f78a.
