# Q1 lifecycle harness integration

Integrated the reviewed Q1 lifecycle harness into `codex/hyperion-private-release`, starting from clean exact head `6c2f4819a562c282d552ea80a521296dfadc37bc`. The source checkout `codex/hyperion-browser-lifecycle-harness` was clean at `3a8d921881e23cd704732da02b176c5d0b94f565`, based on `62f0205ce3f588a0115fd2c0215c0899c0adfae0`.

Adopted only the three reviewed source commits, in order: `bca18ea01a8187408c640d669ae26a126f5d6b2e` → `c81e785`, `8ef9efe6a1cbb590b06bc486c6a5991dca1c07e2` → `ec28e46`, and `3a8d921881e23cd704732da02b176c5d0b94f565` → `b7a4bb1`. All five owned tooling/config paths and `q1-lifecycle-report.md` match exact reviewed source blobs. The C-side resolved-SHA attestation was not substituted for the committed report. No production backend, D0, auth spec body, package/lock or schema0009 seam changed.

Fresh scoped Sol review PASS at `3a8d921` reports no findings. The integration reran the narrow guard suite with the shared dependency-only Python executable and explicit selected-checkout `PYTHONPATH`: `tests/test_e2e_isolation.py` **11 passed in 0.33s**. `bash -n scripts/e2e.sh` passed. The review also independently exercised selected module imports, rate-limit compatibility and fail-closed factory ordering without SQL or app construction.

Inherited author evidence from the exact D5-based source includes two owned D0 runs. Each passed 21 targeted guard/compatibility tests, the frontend build and all three unchanged auth browser cases; the final run's browser cases passed in 3.6 seconds. Those runs exercised journal setup/verification/cleanup and the unchanged delayed-logout race with B's session preserved. The review verified the source's results; the integration did not launch D0, apps, a browser or SQL services. Synthetic local journal paths are not independently recoverable storage.

Copied the approved scoped review, current checkpoint, Q1 final handoff, and changed U4 handoff only if different. No raw cache or private payload was copied. Q1's full integrated journey/CI, actual Steam, Q2 physical storage/restore, M1 and M2 remain pending.

## Integration-range secret scan

Verified Gitleaks 8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Direct redacted `detect` scan of `f6fef58437199e7fdf741732855201946b42f12d..ed748ea7ea5aa9a9a7aa39f812a355d25550d52b` exited 0: 5 commits, approximately 43.75 KB, zero findings. The final scan-result bookkeeping is documentation-only and outside this range. Exact scan log and JSON report remain in the protected task-temp directory.
