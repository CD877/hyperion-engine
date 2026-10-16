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
