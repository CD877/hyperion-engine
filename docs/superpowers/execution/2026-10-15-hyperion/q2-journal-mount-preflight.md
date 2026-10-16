# Q2 journal mount mechanism preflight — 16 October 2026

**The tested Docker Desktop Windows NTFS bind mechanism supports the accepted D5 journal checks, including private host ACLs, persistent Linux ownership/modes, file/directory fsync calls, two-container mutex exclusion and recovery from the surviving synthetic copy.** A controlled mount-root ownership step is required. This is bounded mechanism evidence, not power-loss durability, final package/DB restore, latest real operator-history provenance, host-loss/offsite recovery or M2 acceptance.

Read the full journal-mount brief, activation handoff, runtime/topology reports and actual accepted D5 journal/runbook. Exact selected read checkout `X:/Projects/Hyperion-worktrees/private-release`, branch `codex/hyperion-private-release`, HEAD `6c41e641586f09d3fb78cd54e947ac42002ba90e`, was verified clean before export. The brief's older illustrative head was superseded by this explicit dispatch. Later integration movement was not adopted.

No helpers/subagents, product edits/commits, app/API/worker/database processes, migrations, provider/network calls, model inference/download/build, daemon/host-setting changes, operator histories or operator journal destinations were used. Original Hyperion and unrelated services were preserved. Only explicitly new task roots received ACL/ownership changes.

## Exact source, runtime and scratch scope

- Reused qualified Linux/amd64 backend dependency image **`sha256:190960cbe20be144047cc86a0d47e61e00938ccaeace49b35998035a2d087f2f`**, named UID/GID10001. Old1569c2b runtime source/archive was preserved, not relabelled as current. `--entrypoint python` prevents the image's old default encoder probe from running.
- Exported only accepted `backend/src`, `backend/pyproject.toml`, `backend/uv.lock` and lifecycle runbook through `git archive 6c41e641586f09d3fb78cd54e947ac42002ba90e`; archive SHA256 **`d0b8b52b7bac22bf0392208b27730555bed02d4cd7443e8e4710994450e45a3e`**. Mounted that separate archive read-only at `/task/source`; `PYTHONPATH=/task/source/backend/src` explicitly selects it.
- Actual imported module `/task/source/backend/src/hyperion/privacy/journal.py`, SHA256 **`a39ace127c3db58ae74ee1913ec83f248a085f9dbbc817880846aff46a198180`**, was asserted in the probe and lock holder. No `hyperion.db`/`hyperion.main` import occurred. Source hash remained unchanged after cleanup.
- Accepted pyproject SHA256 `f1dd4b3bb766af198810dd5ea4246c62a2ca03000a0a65c6beb3b6a5b2d9bbfd`, uv.lock `2fc0d67f33491ca7d1f8f5efa7fad0ec5fad423926bf743db997411bcb1cf608` exactly match the qualified dependency image's locked inputs. No install or resolution repeated.
- Random task ID **`de2151b27396`**. Retained source/tools/sanitized evidence root: `C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q2-journal-mount-preflight/de2151b27396`.
- First writable binds were only new `primary`/`recovery` children of that C task root. Absolute containment and absence were checked before creation. Each received protected current-user owner/DACL, FullControl Allow entries for current user and SYSTEM only; no parent ACL changed.
- Only after the C mechanism passed, created absent exact `X:/Hyperion-Q2-Journal-Preflight-de2151b27396` and `I:/Hyperion-Q2-Journal-Preflight-de2151b27396`, with the same private host ACL and exact task-owner markers. Fresh `Get-Partition`/`Get-Volume` confirmed X=physical disk2/partition2/NTFS and I=disk0/partition2/NTFS. These are task scratch, not selected production destinations.

## Empirical filesystem and admission results

Fresh Windows-created C mount roots appeared in Linux as **UID/GID0:0, mode0777**. Files/directories created by runtime UID10001 correctly appeared as10001:10001,0700 directories/0600 files. chmod/chown on those owned children succeeded and persisted in a second container. Actual D5 `_private`, regular-file/no-link/no-alias path checks, initialize/check and fresh-process check passed on their real paths; primary/copy were distinct files.

Attempting to harden the Windows-created mount roots directly as UID10001 produced **PermissionError errno1, Operation not permitted** for both chmod and chown; roots stayed0:0/0777. D5's immediate private journal paths already passed, but the containing mount roots also needed an explicit setup boundary.

One exact task-owned offline helper ran as UID0 with **all capabilities dropped except CAP_CHOWN**. It first chmodded each new mount root0700 while still owner, then chowned it10001:10001. No root filesystem write or host parent/ACL change was needed. This succeeded on C and X/I. Following UID10001 containers observed persistent10001:10001/0700 mount roots and retained private journal children. CAP_CHOWN was not present in any journal/app-like probe and the helper was removed after exit. The final package should make this a controlled new-root initialization step, preserving existing destinations and histories.

| Check on real task binds | Observed result |
| --- | --- |
| File `os.fsync` and directory/mount-root `os.fsync` | Successful on C and X/I; no syscall failure reported |
| Raw cross-process `flock` on bound file | Contender blocked |
| Accepted `Journal.initialize()` then `check()` | PASS, fresh explicit empty task history only |
| Reopen from a new UID10001 container | D5 check PASS, journal dirs0700, journal files/primary lock0600, matching owner |
| Effective unrelated UID10002 read | Both X/I journal reads denied with EACCES errno13; D5 returned privacy_unavailable |
| Host Windows ACL after Linux writes/chmod/chown | All24 created items permitted only current user/SYSTEM; original four task-root SDDL unchanged |
| Aliasing/links | Distinct primary/copy, samefile false, actual D5 ancestor/file checks passed; observed journal objects regular with no symlink/junction |

Initialization called the actual accepted `Journal.initialize` storage method directly so no CLI DB imports or service lifecycle ran. Preconditions were concrete: new random task roots, absent journal children, no task writers/database/backup set, stopped/offline helper context. This never initialized missing operator history as empty. Evidence `bind-probe.json`, `bind-recheck.json`, `bind-root-harden.json`, `bind-root-init.json`, `disks-root-init.json`, `disks-probe.json`, `disks-recheck.json`, `unrelated-uid-deny.json`, `acl-before.json`, `acl-after.json`, `disk-acl-before.json` and `final-host-acl.json` retain exact stats, syscall results and ACL observations.

## Actual two-container mutex proof

On the qualified X/I binds, container A acquired the accepted `Journal.locked()` mutex and emitted LOCK_HELD. Separate container B mounted the **same exact host directories** and called actual `Journal.check()`; it returned privacy_unavailable after **5.016604119seconds**. Both reported lock inode **281474977478395**, device71. Thus the proof covers independent API/worker-style container namespaces, not only two processes in one container.

The holder was identified by its exact recorded container ID plus `io.hyperion.task=de2151b27396`/purpose labels before `docker stop --time 5 ID`. Its SIGTERM handler released the context; `--rm` removed it. A third fresh container then passed D5 check. Separately, a same-container second-process D5 contender waited6.036403652seconds including startup and failed closed while the lock was held. Evidence: `cross-container-holder.json`, `cross-container-contender.json`, `holder-id.txt`, `holder-stop.txt`, `post-lock-recheck.json`, `disks-append.json`.

## Minimal latest-copy recovery with primary mount absent

Real D5 `append` wrote exactly one synthetic generation+UTC record to the new X/I histories; duplicate append retained one record. Actual check/contains/generations passed. Both histories were104bytes with SHA256 **`b9fe513aa04bef2daeeb4e7d9e9273fcd996fd8e68d80a2f3f3f750d511fdc64`**. The synthetic receipt records the UUID/time; no account/provider/gameplay data exists in this journal.

A new offline recovery helper mounted **only the I copy**, plus read-only source/tools and an empty tmpfs; the X primary mount was entirely omitted. Actual D5 check against the absent original primary returned privacy_unavailable. The surviving copy matched the already-recorded latest receipt checksum. The helper copied those exact validated bytes to a new quarantined0700/0600 tmpfs target, created/fsynced its lock and fsynced directories; it did **not** run empty-history initialization, truncate a history, invent an intent or modify D5. Actual D5 check/contains/generations against the recovered primary and original surviving copy passed with the exact same one-record checksum.

Evidence `copy-recovery.json` and retained `synthetic-history.jsonl` establish availability of this known latest task history when the primary is inaccessible to the helper. No host disk was unmounted or service interrupted. The recovered target was ephemeral tmpfs, not an approved permanent replacement destination. This does not establish real operator latest-history provenance, abrupt physical disk/power failure, loss of Docker's VM, whole-host loss or any SQL erase/restore/reconcile behavior. Final Q2 must still qualify actual chosen destinations and the full DB restore/quarantine/reconciliation/app-worker retrieval sequence.

## Reproducible command shape and retained tooling

Task `tools/probe.py`, `recheck.py`, `harden_roots.py`, `init_roots.py`, `append.py`, `recover.py`, `deny.py`, `hold.py` and `contend.py` are preserved, outside product source. Ordinary commands used this exact argument shape, with the task paths above substituted:

```powershell
$image='sha256:190960cbe20be144047cc86a0d47e61e00938ccaeace49b35998035a2d087f2f'
$root='C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q2-journal-mount-preflight/de2151b27396'
$primary='X:/Hyperion-Q2-Journal-Preflight-de2151b27396'
$copy='I:/Hyperion-Q2-Journal-Preflight-de2151b27396'
$common=@('run','--rm','--label','io.hyperion.purpose=q2-journal-mount-preflight',
 '--label','io.hyperion.task=de2151b27396','--network','none','--read-only',
 '--cap-drop','ALL','--security-opt','no-new-privileges',
 '--mount',"type=bind,source=$root/source,target=/task/source,readonly",
 '--mount',"type=bind,source=$root/tools,target=/task/tools,readonly",
 '--mount',"type=bind,source=$primary,target=/mount/primary",
 '--mount',"type=bind,source=$copy,target=/mount/recovery",
 '--env','PYTHONPATH=/task/source/backend/src','--entrypoint','python')
docker @common --name hyperion-q2-journal-disks-init-de2151b27396 --user 0:0 --cap-add CHOWN $image /task/tools/init_roots.py
docker @common --name hyperion-q2-journal-disks-probe-de2151b27396 $image /task/tools/probe.py x-i-binds
docker @common --name hyperion-q2-journal-disks-recheck-de2151b27396 $image /task/tools/recheck.py
docker @common --name hyperion-q2-journal-append-de2151b27396 $image /task/tools/append.py
docker @common --name hyperion-q2-journal-deny-de2151b27396 --user 10002:10002 $image /task/tools/deny.py
docker @common -d --name hyperion-q2-journal-holder-de2151b27396 $image /task/tools/hold.py
# After holder logs LOCK_HELD:
docker @common --name hyperion-q2-journal-contender-de2151b27396 $image /task/tools/contend.py
# Verify exact holder task/purpose labels; stop its recorded ID, then recheck.
```

C used the same shape with its exact new primary/recovery children, and initially `probe.py windows-bind` before root hardening. Initial C probes also set pids-limit64/memory512m. Copy recovery omitted the primary `--mount` entirely and added `--tmpfs /tmp:rw,nosuid,nodev,size=32m`, executing `recover.py SYNTHETIC_GENERATION EXPECTED_SHA256` from `disks-append.json`. All probes used no network, ports, Docker socket, inherited secret values or writable source. No named-volume control was necessary or created because direct bind qualification succeeded.

## Cleanup and remaining acceptance

Before deletion, task-owner markers/absolute exact X/I names, C containment, both history hashes and zero task containers were verified. The104byte synthetic history was preserved under evidence. Removed only the exact four new C-primary/C-recovery/X/I mount roots using native PowerShell LiteralPath operations; all were confirmed absent. Source/tools/evidence remain. No named volumes, task containers or running helpers remain. No prune, unrelated kill, original source/old runtime archive/private22 access or operator history operation occurred.

Original IDs `2f716a7d059f` Hyperion PostgreSQL, `2d8d1f0c902c` Hyperion Redis, `098293f0718d` Sentinel champions PostgreSQL and `81c28f4e4363` Sentinel KB PostgreSQL retained healthy uninterrupted16-hour uptime. Exact cleanup is recorded in `evidence/cleanup.json`.

The concrete supported preparation mechanism is: privately ACL-protected **new** Windows host roots, controlled Linux metadata initialization on those exact roots, then capability-free named UID10001 journal/runtime access. Two physical disks and this copy-only rehearsal address a limited primary-storage-unavailability boundary. Do not claim offsite/host-loss recovery, hardware power-loss flush guarantees, final D3/activated-source behavior or full private-release readiness from this result. Full Q2 remains a separately reviewed product/runtime/restore gate at its final selected head.
