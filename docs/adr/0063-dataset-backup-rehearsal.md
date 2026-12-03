# ADR0063: Rehearse a closed DatasetStore backup before exposing recovery APIs

Date: 2026-12-03 Asia/Singapore. Status: design awaiting actual docs-only remote
freeze/readback; implementation, own remote verification and acceptance PENDING.
S16-02a / #47, first6h of original12h.

## Context

Owner accepted PR127, normally matching-head merged by Darrenus at05:48:48Z as
42dd6f2f9f14bb19c63bd55465ecca865d0ee420, same tree
ef55cbfae98af73379f53c538304b1fef8288ef1. S15's refined CLI error story is accepted;
its remaining14h are uncommitted. An actual human task trial still lacks its
participant. Existing onboarding/intake material is already available; more CLI
decoration or another synthetic human trial would not satisfy that dependency.

The original S16-02 technical recovery work can be independently refined without
declaring beta. Existing DatasetStore fault exercises replace damaged inputs by
known-source publication. They do not establish a real Catalog/CAS backup and
restore. SQLite backup, full physical closure preservation, source coordination,
unknown format refusal and publication uncertainty need direct evidence before
a stable recovery interface can be promised.

## Decision

Actually push and exactly read back ONLY this ADR and the
[rehearsal contract](../contracts/dataset-backup-rehearsal-v1.md) before any code.
Use first6h as a bounded operational spike, with a standalone driver, remote
regression/integration, evidence and runbook; leave `src/` and public CLI/SDK/API,
schema and product errors unchanged. Preserve the parent #47 remaining6h.

Use only fresh synthetic trusted POSIX DatasetStores inside an exclusively owned
private temporary parent. Take nonblocking EX on the same directory inode used
by existing SH readers before Catalog/CAS IO; reject sidecars, mixed authorities,
unsupported schema and unsafe entries. Fully verify ALL physical manifests and
CAS, including valid unindexed manifests and safe orphans. Retention READY is
insufficient because protected payloads there are stat-only.

Perform actual SQLite `Connection.backup` and new-root restoration, comparing
logical Catalog plus exact manifest/CAS bytes. Do not equate SQLite database
physical bytes with logical backup correctness. Avoid separately raw-opening and
closing Catalog descriptors while SQLite handles are live. Ordinary public
readers run after EX release; source construction remains `create=False` with
no hidden RW quiescence. Allowed SQLite sidecar effects are separately recorded,
rather than falsely called read-only byte invariance. Any declared compatibility
RW preparation applies only to the restored working copy.

Freeze eight cases and caps before implementation:24 charged children,
32 charged operation admissions,8 charged SQLite backup admissions,8 charged
restore attempts,30s per-child ordinary wait and180s shared admission/wait budget;
bounded holder/cleanup and byte limits are explicit in the contract. Keep the
existing four controls jobs/15min caps and full17-check Engineering suite.
Parent-precharged child grants remain charged after missing results/timeouts;
actual calls/publications are separately observed, unknown is not zero.
Preserve complete old controls/retention/fault trees by binary inventory, without
opening old Stores. Add a separate always-retained experiment artifact.

## Alternatives and consequences

A public backup command now would prematurely freeze interfaces and recovery
promises. A generic copytree of an open SQLite file would violate operations
requirements. Restoring whole research stores from stale snapshots could bypass
append-only admission and retry claims, so research authority/ledger/registry/
Job backup is excluded. A known-source reimport would duplicate existing fault
recovery and fail to answer the backup question.

Private-parent publication is a declared trusted no-concurrent-creator rehearsal,
not generic race-safe no-replace support. Known existing destinations are refused.
Prepublish partial effects and postpublish fsync UNKNOWN are retained honestly;
content readback cannot certify durability. A failed/incomplete spike produces
evidence and a remaining-budget decision, not a passing recovery gate.

S16 original32h remains0accepted+6selected+26UNCOMMITTED; S15 original34h remains
20accepted+14UNCOMMITTED. No actual effort, #47 completion, beta, RPO/RTO, product
recovery support, new release or independent human validation is claimed.
Original research budgets/history stay unchanged; all project execution is
remote. M1 disabled, M2 unsupported, security NOT_PERFORMED and external-human
0/0/PENDING remain; no AWS host qualification or old CLOSED evidence rewrite.
