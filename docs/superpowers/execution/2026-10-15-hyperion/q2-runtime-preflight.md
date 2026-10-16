# Q2 tooling/runtime prefix — 16 October 2026

Scope: task-only Linux runtime preparation, not final product packaging or private-release acceptance. Exact accepted read source is `X:/Projects/Hyperion-worktrees/private-release`, branch `codex/hyperion-private-release`, HEAD `1569c2bc4666466909cb5e0daa347b3efd9411b8`; branch/head matched dispatch and the initial status was clean. Inputs were exported with `git archive` from that exact commit, never from D5 working files. All authored tooling, public copies and logs live under `C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q2-runtime-preflight`; this report is the only authored execution document. No product edit/commit, app/API/worker/database startup, migration, restore, provider call, remote model download, ports, journal initialization, ACL change, host-global install or daemon configuration change is part of this prefix.

Read latest Q2 brief/preparation/storage topology, encoder preflight, coordinator seams, A7 pooled measurement and D5 report. Read `docs/runbooks/private-data-lifecycle.md` at proposed D5 `853fe0d29176a7f2064d4125f95b63558bce9466` only as an interface; no D5 implementation was staged or executed. D5 was awaiting review during the first attempt and the coordinator subsequently confirmed accepted integration08548 on resume. This prefix intentionally retains archived1569c2b; no implicit newer-head adoption.

## Verified input inventory

The exact source archive contains only `backend/src`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/README.md`:134 files, archive SHA256 `4b3052a2909f75566f59697295f1786e7790d092776543e8b7f2317cbcbb1dcd`. Full per-file sizes/SHA256 are retained in task `evidence/source-hashes.json`.

| Input | SHA256 |
| --- | --- |
| `backend/src/hyperion/catalog/encoder.py` | `4385db8d512973fd914c0da4285f299b4013fb8b01d7c5a0698226327f7ee448` |
| `backend/src/hyperion/config.py` | `2c3529a76725473460faa539e9c56437b674da0fd035d3f8c2b637c9d89d931a` |
| `backend/pyproject.toml` | `f1dd4b3bb766af198810dd5ea4246c62a2ca03000a0a65c6beb3b6a5b2d9bbfd` |
| `backend/uv.lock` | `2fc0d67f33491ca7d1f8f5efa7fad0ec5fad423926bf743db997411bcb1cf608` |

Staging copied exactly11 approved existing public model files,91,578,367 bytes, from `C:/Users/owner/.cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/snapshots/c9745ed1d9f207416be6d2e6f8de32d1f16199bf`. Every source size/hash and copied hash matched the prior manifest; canonical manifest SHA256 is `338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d`. `evidence/model-manifest.txt` retains exact file hashes. No model substitution, upstream weight download or historical vector stamping. The build context's explicit allowlist excludes .env/.git/cache/backups/logs/private captures; staged-source audit found zero forbidden members. No host path is mounted into the runtime probe.

Official [pinned upstream file listing](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/c9745ed1d9f207416be6d2e6f8de32d1f16199bf) declares Apache2.0. Its recursive metadata API yielded33 entries with no LICENSE/NOTICE/COPYING path (`evidence/upstream-tree.json`, SHA256 `6a3f045cbd3abfcfc6f2bfff50cdd8c9cafdc877ece93f09dc90cb75f5647541`). The unchanged payload README retains upstream attribution/citations. Downloaded [official Apache2.0 text](https://www.apache.org/licenses/LICENSE-2.0.txt) to sibling `context/licenses/Apache-2.0.txt`, SHA256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`, with an explicit attribution/source record. Both are outside the fixed11-file model directory. No upstream NOTICE was invented. This addresses model text sourcing only; complete final application/dependency notices remain packaging work.

## Docker target and immutable image inputs

Docker Desktop4.71.0, Engine/CLI29.4.1, context `desktop-linux`; server Linux/amd64,16CPU,16,729,182,208bytes memory, overlayfs. Existing live `hyperion-postgres`, `hyperion-redis` and unrelated Sentinel services were inventoried only. The pinned baseline pgvector/Redis images were already cached; they were not started/stopped/reconfigured.

Resolved with `docker buildx imagetools inspect` against official registries, then used immutable **linux/amd64 manifest** digests:

| Image/tag observed | Index digest | Selected amd64 manifest |
| --- | --- | --- |
| `docker.io/library/python:3.12-slim-bookworm` (3.12.15) | `sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258` | `sha256:2ed6491b93cd49272ee6de2b5a38440c3448360322c089fc23e370722d74179d` |
| `ghcr.io/astral-sh/uv:0.11.7` | `sha256:240fb85ab0f263ef12f492d8476aa3a2e4e1e333f7d67fbdd923d00a506a516a` | `sha256:733b4042187702f832f7fdecb3aff14a61b288c4ca37af188bb5715c1caebaf8` |
| `docker.io/library/node:22.19.0-bookworm-slim` | `sha256:4a4884e8a44826194dff92ba316264f392056cbe243dcc9fd3551e71cea02b90` | `sha256:cff78eb5aa1cf27dc2b6aeea9d31366415a43e9a9ea0ddec00d780b2b66fad0f` |

Python manifest annotations identify official docker-library/python revision `2a3b794c223ab067d122719541cdd54a068732a5`; Node identifies docker-node revision `8a6ee0d86da85db74f5bcf99c9dc6ef87203592f`. These are exact preparation inputs, not an assertion that every future package version should retain them without review.

## Execution and evidence

Task `context/Dockerfile` uses Python/uv digests above and `uv sync --frozen --no-dev --no-install-project --no-build`, with `UV_PYTHON_DOWNLOADS=never`. It installs locked wheels into an image-local virtualenv; no lock resolution/upgrade or host install. Exact source loads through PYTHONPATH; the project is deliberately not built/installed in this prefix. Cache mount is Docker build-cache ID `hyperion-q2-uv-0117`. Linux torch2.11.0 brings locked CUDA dependencies even though inference uses CPU; actual size and duration below qualify reuse rather than claim a minimal CPU image. Public runtime cache is retained for the final owner.

Build command from C staging root:

```powershell
docker build --platform linux/amd64 --progress plain --iidfile .cache/q2-runtime-preflight/evidence/runtime-image-id.txt --tag hyperion-q2-runtime-preflight:1569c2b --file .cache/q2-runtime-preflight/context/Dockerfile .cache/q2-runtime-preflight/context
```

The first attempt was interrupted during image export. On resume, exact image/tag and iidfile were absent, no task container existed, and `docker buildx history inspect 8lr1y15h4ppjv472csbt7soo1` reported **Canceled**,3m51s,16/16 build steps. The frozen install had completed104 packages; its173.6-second build step survived in cache. All134 staged source hashes, archive checksum and every staged model checksum were reverified unchanged. Resuming the identical build used cached source/model/dependency steps; it did not repeat the large wheel installation. `evidence/interrupted-build.log` preserves the incomplete attempt; `evidence/resumed-build.log` and `build-result.json` record the resume. No incomplete build is a pass.

Offline probe command (the exact image ID replaces the shell variable from the recorded iidfile):

```powershell
docker run --rm --name hyperion-q2-encoder-1569c2b --label io.hyperion.purpose=q2-runtime-preflight --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,size=256m --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --cpus 2 --memory 4g --env OMP_NUM_THREADS=2 --env OPENBLAS_NUM_THREADS=2 --entrypoint sh $taskImage -c 'uv --version && python /opt/hyperion/probe.py'
```

The task probe imports only accepted encoder/config, validates the exact source/lock hashes above and module path, runs as UID10001, uses synthetic in-process required settings, and starts no app/session/provider/database. Temporary missing/mutated models exist only in the container tmpfs and are removed. Results, final image identity/size, cleanup and limitations follow below.

### Actual results and task-image correction

The cached resume completed successfully in160.7578174seconds (export134.4s, unpack25.2s). That first exported image was `sha256:5b6a52085eb68ba98265b5850d4e63b160d2466be3faaa8e3f6b978a419856ad`,2,983,345,731bytes. Its real offline probe **failed** on PyTorch import: numeric UID10001 had no passwd entry, so `torch/_inductor/runtime/cache_dir_utils.py:default_cache_dir` called `getpass.getuser()` and raised `KeyError: getpwuid(): uid not found: 10001`. Failed output/result remain `evidence/failed-uid-probe.log` and `failed-uid-probe-result.json`.

A separate offline, read-only diagnostic confirmed UID10001, absence of that passwd entry, installed useradd/groupadd commands and the exact installed cache-path source (`evidence/uid-diagnostic.log`). One task-Dockerfile correction added named group/user hyperion at GID/UID10001 after all dependency/source/model layers. No environment spoof, dependency change, product fix or extra mount. Cached rebuild completed in1.3943873seconds. Final package must create a real non-root runtime identity and qualify its writable cache locations; numeric USER alone failed with this lock.

**Final backend tooling image:** `hyperion-q2-runtime-preflight:1569c2b`, Docker-reported image ID/RepoDigest `sha256:190960cbe20be144047cc86a0d47e61e00938ccaeace49b35998035a2d087f2f`, size2,983,349,543bytes, Linux/amd64, USER10001:10001. Exported amd64 image manifest is `sha256:7f0dd677386537f099f733efed2fc8592b8e8a89d42f1943a71206f965471e3b`; config digest `sha256:a49790a21a625ceba2eea7c9ea69b0b4dd79843d77c5e841faae2d5da58c5e21`. This is a local task image, not a pushed production artifact. `evidence/runtime-image-id.txt`, `runtime-image-inspect.json`, `uid-fixed-build.log` and `uid-fixed-build-result.json` retain exact output. Final task Dockerfile SHA256 is `546bba3520e28d665d7f7acecf853fd55c79a4b9f262cd7af753f869c3d17c3f`; probe SHA256 `866946f3212bd95c7846496ba60c93bd3542e30c52ef7609cdc4c5b67ac665bf`.

**Final offline probe PASS**, exit0 in11.7618977seconds, `--network none`, UID10001, read-only root, no host mounts/ports and temporary256MiB tmpfs only:

- Exact module `/opt/hyperion/backend/src/hyperion/catalog/encoder.py` and all four selected source/lock hashes matched.
- Python3.12.15, uv0.11.7; installed sentence-transformers5.4.1, transformers5.5.4, huggingface-hub1.11.0, torch2.11.0, tokenizers0.22.2 and safetensors0.7.0 matched locked versions.
- Exact11-file model identity matched accepted ENCODER_VERSION; CPU synthetic inference produced384 finite values, normalized Euclidean norm **1.000000020694947**. No remote cache resolution was possible. This is functional offline proof, not device-independent bitwise numerical equivalence or historical-vector provenance.
- Missing directory and modified README in a temporary copied model both yielded unavailable verified identity and `verified_local_encoder_unavailable`, including after a successful load. The original in-image model remained verified after negative checks.
- tzdata2026.5, `PYTHONTZPATH=""`, actual `TZPATH=[]`: UTC2026-01-15T12 converted to London12:00+00:00; UTC2026-07-15T12 converted to13:00+01:00.
- Loader reported **UNEXPECTED embeddings.position_ids**. The prior fixed-snapshot inspection records this explicit historical position-ID tensor; preserve the warning/output rather than claim a warning-free or numerically identical load. No source/model rewrite was made to hide it.

Exact output/result: `evidence/offline-probe.log`, `probe-result.json`. The probe started neither application nor worker and imported no database engine.

### Node/pnpm runtime cache

After the backend probe exited, one separate task-only tooling build used the pinned official Node amd64 manifest above and `npm install --global pnpm@9.15.9 --ignore-scripts --no-audit --no-fund` **inside that image only**. Its empty build context includes no frontend or backend/private source. Task `Node.Dockerfile` SHA256 is `c2547dcd38d588ecb97dbdd15814a3347255a8da8b0f3b964d14765b75206c45`.

```powershell
docker build --platform linux/amd64 --progress plain --iidfile .cache/q2-runtime-preflight/evidence/node-image-id.txt --tag hyperion-q2-node-preflight:22.19.0-pnpm9.15.9 --file .cache/q2-runtime-preflight/Node.Dockerfile .cache/q2-runtime-preflight/node-context
docker run --rm --name hyperion-q2-node-versions --label io.hyperion.purpose=q2-runtime-preflight --network none --read-only --cap-drop ALL --security-opt no-new-privileges $taskNodeImage
```

Build exited0 in9.1002042seconds and offline probe exited0 in0.8756444seconds; offline output was exactly `v22.19.0` and `9.15.9`. Final local image `hyperion-q2-node-preflight:22.19.0-pnpm9.15.9`, Docker-reported ID/RepoDigest `sha256:c8da524560cff1da999a536315869a3d17a0947cf1b479923650282aee2c9dda`,89,001,495bytes, USERnode. Exported amd64 manifest `sha256:e2ba970592bacbb2988d999e2d73cb46654c280cddbe95bf86e044d278c5d2ff`, config `sha256:c49f3588cab4b9076222afb98ecd03c5188d799fff4296c02beb261d8008b58a`. Exact build/probe duration and output are in `evidence/node-build-result.json`, `node-build.log`, `node-probe-result.json`, `node-probe.log`, `node-image-inspect.json`. No frontend install/build or frozen frontend dependency proof is claimed; this warms the exact tooling layer only.

### Cleanup and retention

Every diagnostic/probe used `--rm`; `docker ps -a --filter label=io.hyperion.purpose=q2-runtime-preflight` returned no containers after completion. No task build remains running. No global prune, image deletion, unrelated kill or service stop occurred. Original Hyperion PostgreSQL ID2f716a7d059f and Redis ID2d8d1f0c902c remained healthy with uninterrupted uptime. Public task images, source/model/license inputs and qualified Docker cache are deliberately retained for the final packaging owner. No journals, runtime host mounts or operator storage candidates were created. The source archive/model copies are public/code-only; ignored private22 baseline artifacts were never accessed by this prefix.

## Remaining ownership and acceptance boundaries

- D5 inspected interface paths are `/var/lib/hyperion-erasure/journal/intents.jsonl` and `/var/lib/hyperion-erasure-recovery/journal/intents.jsonl`. Initialization requires stopped/quarantined API+worker and an explicitly confirmed empty backup set; existing mount roots with absent journal children. These are interfaces only here; no journal or host candidate directory was initialized.
- C/X/I being separate NTFS disks does not prove host ACLs, non-root container UID ownership, bind-mount mode/fsync/locking semantics or latest independent-copy recovery. Q2 must qualify actual selected storage and recovery failure domains, quarantined journal replay and real DB archive restoration after accepted D5 integration. Nothing in this image-only proof certifies host-loss recovery.
- A7 currently fails:600 successful distinct ordinary runs measured299.53125MiB private physical increment, already above250MiB. D3 owns bounded checked-reference deduplication. This prefix performs no tuning or replacement performance run; final900-run and active-HTTP p95 gates remain mandatory. Old39-query/2k/three-sample timings are not p95 evidence.
- Final owner must rebase packaging onto accepted D3/D5, preserve source/lock/model checks, add actual product images/operations/config tests, migrations/refusal, worker resume, safe restore lifecycle and independent review. Q1 browser/CI and actual human Steam authentication remain later gates. No full release, product runtime, application routes, restore durability or final secret-scan success is claimed here.
