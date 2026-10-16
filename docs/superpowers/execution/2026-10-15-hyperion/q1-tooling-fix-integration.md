# Final common-source Q1 tooling repair — integrated

The same Q1 Sol reviewer approved the bounded fix at
`07107b1859d735d5131a82e64863b2cdebb112de`, closing Q1-T1. Starting from clean
`4b02ecc7066d4a0c2cbc16610544c525c0f8a459`, the coordinator mechanically adopted
the earlier report-only257a3b3 as cb546ac, initial tooling82f062c as091f29a,
and Q1-T1 closure07107b1 as
`49581648d9b63475f3524b596c6bb5bb8e7f17d4`. All four owned files match the
reviewed producer exactly; the worktree and whitespace checks are clean.

The initial unfiltered backend run remains RED: 1,029 passed, six failed,
one setup error, zero skipped, 1,036 total in432.06seconds. Four hostile OpenID
tests received404 because the runner injected its browser-only provider URL.
Two parent tests failed because nested pytest processes inherited disabled
plugin autoload without explicitly loading pytest-asyncio. The socket-allocation
setup error was actual WinError10055 and remains causally unclassified.

The narrow tooling repair scopes the provider URL to browser mode and makes
both nested processes explicitly disable ambient plugin loading while loading
their required async plugin. Their production/auth/guard assertions, source
isolation, NullPool and finally cleanup remain unchanged. Restricted optional
backend test selectors accept existing test files/nodes, reject options before
Docker, and leave the no-argument full suite unfiltered. No production source,
application dependency, deployment or container input changed.

The seven affected nodes plus a selector regression passed in a strict fresh
target: eight tests in27.69seconds. The prior Win10055 node's isolated pass is
not evidence of a causal fix. Same-reviewer feedback then caught duplicate
plugin registration under ordinary callers; the two explicit environment
assignments and a pure regression closed it. Both actual child launch builders
were exercised with the parent flag absent. Two harmless collection probes
reached the expected missing-target exit4 without duplicate registration;
they made no SQL/Docker/backend-fixture claim. See
[same-reviewer closure](q1-workflows-task-review.md) and [evidence](q1-report.md).

Frozen source/C report SHA256 is
`05770d73af2ba4cd0eea7506c5b6dc1bd446d4ea4adce32b22d20c4723cd6388`.
Postcommit attestations are separate. Actual producer scans cover the initial
fix commit7,336bytes and closure commit5,968bytes with zero findings. All exact
owned targets/scratch were removed; original services were preserved.

The final application inputs remain cb1f78a, with an empty comparison for
backend/src, the entire frontend, infra, scripts, pyproject and uv.lock. The
approved210-input manifest and qualified cb1 images remain applicable. A fresh
unfiltered full backend run and then the actual30-browser matrix are delegated
against exact4958164. This integration records the repair; it does not claim
those unfinished acceptance runs or overall private readiness passed.

Actual coordinator scan: pinned Gitleaks8.30.1 inspected literal committed range4b02ecc7066d4a0c2cbc16610544c525c0f8a459..2a22d78cff5d7b0d296b7ef53dc0de02dc970a65:four commits/49,476bytes, exit0/zero findings. C .cache/q1-tooling-integration/4b02ecc-to-2a22d78.{log,json}; JSON SHA25637517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570. Normal staged hook32,370bytes/zero findings. This later result-only note lies outside the scanned range; application source remains cb1 and acceptance test inputs4958164.

## Final common-source acceptance — passed

The same Q1 reviewer approved actual receipt closure at tested candidate
49581648d9b63475f3524b596c6bb5bb8e7f17d4, exact-tree merge9612b4a and tree
79e146936e38354e04afc6cd0bc6bcb54c3aac11. The unfiltered backend passed1038
with zero failures/errors/skips in425.26seconds. The default browser runner
passed27 prechecks, one fresh build and all30 cases in258420.253ms, without
filters, retries or skips. Original auth, semantic correction, export and free
recovery journeys passed. Both exact owned targets and nested legacy resources,
environment files, scratch and listeners were removed; original services remain.

Report-only9f94aaf280ab9481d3305837ab62057624ebd4db was mechanically adopted as
b2b82e476e72279db98187179b00d83effa4f604. Its source/C report SHA256 is
288bd57a3f600104e32f5209cbe50861d49fad6d842b400a3aa1f9f76a21bb11;
the same-reviewer closure hashes to
0c10e126e703a157388fcf959eeac282f418b25eb763332bc38300e29b6a08af.
Actual backend/browser receipts hash respectively to
e3fe399915acaaa650e1010ab8845f68e6e3203b3c31bd5c48127bfcffe19fe7 and
3648445d49c52d04f812841b7f09580cc8ead238503717fccc8970e69bd7fa07.
The producer's actual one-report-commit scan inspected8,329bytes with zero
findings. Later document identities are not represented as new test executions.

The earlier full RED and unclassified Win10055/reset500 remain preserved;
nonrecurrence is not a causal fix claim. This closes the local common backend/
browser gates. Genuine Steam, real account workflow and final release artifacts
remain distinct; private readiness is still false pending that evidence.