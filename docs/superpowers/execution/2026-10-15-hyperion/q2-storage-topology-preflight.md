# Q2 storage topology preflight — read only

The coordinator inspected local storage to avoid an unnecessary missing-storage approval gate. No destination was created, mounted, written, configured or qualified; no existing ACL changed. Ordinary sandbox CIM enumeration was unavailable, so scoped read-only escalation obtained topology. This was not an automatic approval-review rejection.

Actual Get-Partition mapping:

| Drive | Storage disk number | Partition | Filesystem | Approximate free bytes |
| --- | --- | --- | --- | --- |
| C: | 1 | 3 | NTFS | 2,963,578,150,912 |
| X: | 2 | 2 | NTFS | 2,683,268,407,296 |
| I: | 0 | 2 | NTFS | 138,638,692,352 |

G: reported FAT32,16,106,127,360bytes capacity and zero free; it is not a candidate. No drive contents, credentials, volume serial numbers or unrelated user files were inspected. Inventory and partition commands completed successfully under read-only escalation.

Q2 can propose operator-configurable primary and recovery journal directories on separate physical disks, for example dedicated new directories outside the product repository/build/DB-backup tree on X: and I:. These are readiness candidates, not already selected runtime destinations. Create only specifically named new paths after verifying absolute scope and preserve existing contents/ACLs. Package scripts must accept explicit paths and qualify effective host/runtime-only ACLs, regular-file/no-link/alias checks, OS locks/fsync and independent-copy recovery. Docker Desktop bind-mount behavior must be tested, not assumed from NTFS topology or chmod inside a container.

An independently recoverable copy must remain available when the primary journal/DB restore source is unavailable. Prove that with the actual private restore drill and protected latest-history provenance before admission. Distinct disks can address a single-disk failure; they do not prove recovery after destruction/loss of the entire machine. Document that fault boundary explicitly and do not advertise host-loss/offsite recovery without actual evidence. A8's no-resurrection/independent-copy requirements remain binding; this inventory does not pass Q2 or M2.
