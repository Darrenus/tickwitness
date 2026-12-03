# Dataset backup rehearsal v1

Status: design to be frozen before implementation, 2026-12-03 Asia/Singapore.
S16-02a / [#47](https://github.com/Darrenus/tickwitness/issues/47), FIRST6h of its
original12h. Forecast6h = contract1.5 + bounded remote rehearsal2 + negative
verification/evidence1.5 + runbook/decision1. These are forecasts, not actual hours.
S16 original32h =0accepted +6selected +26UNCOMMITTED (#46 original12 +#47 remaining6
+#48 original8). S15 original34h =20accepted +14UNCOMMITTED (#43 remaining6
+#45 original8); this slice does not consume that remainder.

This contract and [ADR0063](../adr/0063-dataset-backup-rehearsal.md) must be the
ONLY files in an initial docs-only commit, actually pushed and exactly read back
at that remote revision BEFORE script, test, workflow or product implementation.
Initial implementation and its own remote verification remain PENDING.

## Maintainer task, readiness and deliverable

The planned beta recovery gate requires a minimal Catalog/CAS recovery exercise.
The accepted [dataset fault qualification](dataset-fault-budget-v1.md) recovers
R01/R02 by re-publishing known fixture inputs into a NEW store. That is useful
operator recovery, but it does not demonstrate recovery from an actual backup.
The [operations requirements](../operations/security-and-operations.md) prohibit
copying an open SQLite file and calling it a recoverable backup.

Timebox a refutable operational experiment using the existing installed core
wheel, existing LocalDatasetStore readers and fixed synthetic fixtures. Implement
only a standalone rehearsal driver, appropriate regression for that driver,
existing CI integration, evidence and a runbook. There is NO change to `src/`,
stable CLI, SDK, application services, Catalog schema, evidence format or product
backup/repair API in this slice. Driver outcomes are operational observations,
not new domain states or public error contracts. Finishing this spike does not
finish #47, the S16 recovery gate, beta, RPO/RTO or a supported recovery service.

This selected technical experiment needs no external participant or independent
security reviewer. The real #45 task trial and #46/#48 adoption/release gates
retain their actual unmet dependencies; no simulated participant is introduced.
If the frozen experiment is infeasible in6h, preserve the attempted evidence and
recommend a bounded next decision within #47's remaining6h. Do not enlarge this
slice or silently weaken its oracle to obtain a passing result.

## Fixed trust and authority boundary

All source, backup, restored and fault roots are freshly generated, exclusively
owned synthetic fixtures inside one harness-private0700 temporary parent. Their
names and contents come from this driver, never arbitrary user paths, archives,
callback code, operator-supplied inventories or downloaded recovery scripts.
Only trusted cooperating local POSIX processes participate. No hostile-owner,
network filesystem, container escape, physical crash or power-loss claim.

Only the DatasetStore namespace is accepted: root exactly `catalog.sqlite3`,
`objects`, `manifests`; `objects` contains exactly `sha256`; manifests and CAS use
the existing restricted lowercase SHA filenames. Reject ANY additional root
namespace, including reservations, outcomes, intents, protocols, registries,
Job/control/resource data and lock/marker files. Never open an old qualification
Catalog, construct its store, or treat another store's similar CAS layout as a
DatasetStore. Unknown namespaces are refused BEFORE Catalog/CAS file IO.

No research authority, protocol, ledger, Job, campaign, retry claim or research
budget is backed up or restored. A restored dataset supplies no replay admission
or permission to replace a research authority. No native execution, network,
research reservation, refund, budget reset or committed-result rerun. Original
shared5/8/11, golden, PR94, reference24+21=45 and600/10/2 remain unchanged.

## Source admission, full validation and SQLite backup

1. Open the actual source root directory without following links and acquire
   nonblocking EX `flock` on that opened directory inode, before Catalog/CAS IO.
   Record device/inode and gate result. This is the SAME gate that existing
   LocalDatasetStore constructors/readers/publishers acquire SH. A separately
   owned holder in B02 must really conflict on that inode. A busy gate refuses
   without opening Catalog, manifests or CAS; guard/counter evidence establishes
   this ordering. No new lockfile or stale-PID ownership inference.
2. While holding EX, require the exact namespace above and NO
   `catalog.sqlite3-wal`, `-shm` or `-journal`, both before and after inspection.
   Require safe same-owner regular files, nlink1, no symlinks, hardlinks, special
   files, group/world-writable entries or unexpected nested entries; pin opened
   directory identities and file identity/size/mtime/ctime through each read.
   This is a cooperative fixture protocol, not hostile concurrent replacement
   protection. An incomplete or unsafe source produces no backup publication.
3. Validate the existing Catalog application ID `0x54574453`, user_version1,
   exact supported datasets schema and every ordered row. All cataloged datasets
   must have a valid physical manifest. Every physical manifest, including valid
   unindexed ones, must be canonical, hash-bound v1, with the exact existing
   raw/normalized/report roles, restricted references and declared sizes.
   Reject a nonempty unversioned Catalog or unknown version rather than migrate,
   reinitialize or reinterpret it. This is current-format verification plus
   explicit refusal, not general legacy-format support.
4. FULLY hash every physical CAS object, including referenced payloads and safe
   orphans; validate every physical manifest closure and canonical report.
   Preserve every allowed physical manifest and object in the backup, with the
   logical Catalog unchanged. Do not reduce to Catalog-reachable objects, drop
   unindexed manifests/orphans, repair missing content or infer content validity
   from a retention READY plan. Retention deliberately stats protected payloads;
   this rehearsal needs full content verification.
5. With EX retained, open the validated closed source Catalog using the explicit
   read-only immutable SQLite URI. Use a real `sqlite3.Connection.backup` to a
   new staging Catalog; record invocation, source/destination, progress and
   terminal completion. Bound backup progress/admission by the shared deadline.
   Opening a source connection and copying its live DB pathname is forbidden.
   Never separately raw-open/hash and then close the Catalog inode while any
   SQLite connection to that Catalog is live: preserve the existing POSIX
   advisory-lock warning. Catalog raw inventories/hashes occur before SQL opens
   or after every related connection closes, while EX remains held.
6. Copy the fully verified immutable manifest/CAS bytes to the private staging
   backup, close all SQLite handles, validate destination schema/logical rows and
   all content again, check no sidecars and recheck the source namespace and
   fingerprints. Sync the staged files/directories before publication. Preserve
   source and backup DB images independently; a supported SQLite backup need NOT
   produce the same physical DB bytes as its source. Logical Catalog equality
   and exact manifest/CAS bytes are separate required oracles.

The driver may reuse existing trusted implementation helpers or reproduce their
small checks in the experiment; it must not alter product internals. Existing
reader methods open a separate root descriptor and take SH, so do NOT call them
under a separately held EX and then misinterpret their expected conflict.

## New-root restoration and ordinary readback

Backup and restoration destinations must be NEW immediate children of the
known-private parent, disjoint from the source and all prior evidence. Refuse
known existing empty/nonempty destinations and explicit repeats without changing
their entries or bytes. Build in a private sibling stage and publish only a
complete validated tree. This harness may use a directory rename ONLY under its
declared exclusive private-parent/no-concurrent-creator assumption. It makes no
generic portable no-replace or hostile-race-safe publication claim. No `replace`
of an existing destination and no merge/overwrite/in-place repair.

Restoration copies the already closed, validated backup Catalog image and exact
physical manifest/CAS inventory into a NEW root; it does not re-publish fixture
inputs to reconstruct missing data. Independently validate the restored tree,
logical Catalog and complete content before publication. Record whether each
operation published, which complete/partial stage remains and what was synced.

After releasing EX and closing all private snapshot SQLite handles, read the
source and restored datasets through existing LocalDatasetStore construction,
`list_datasets`/`get`/`read_artifacts`. Source construction MUST use `create=False`;
it is never initialized or opened RW as hidden backup preparation. Indexed IDs, canonical manifests and every
raw/normalized/report byte must agree. Verify the full physical inventory
separately, since ordinary readers do not enumerate unindexed/orphan evidence.
Record any normal supported initialization needed for WAL compatibility and
normal reader WAL/SHM effects as SEPARATE declared phases. Never manually unlink
WAL/SHM/journal files or hide a checkpoint/preparation inside a read-only phase.

Source byte/fingerprint invariance is checked for the EX-held backup phase.
Do not extend that claim across separately declared ordinary SQLite lifecycle
phases. Preserve their before/after sidecar inventories, DB images, logical rows
and immutable payload identities; a permitted metadata effect is not silently
reported as zero writes. If a source public read leaves sidecars, preserve them
and the raw files; do not reopen that source immutable or silently quiesce it RW
to obtain new logical rows. Previously captured rows retain their earlier phase
provenance; an unavailable later logical observation remains UNKNOWN. The backup
itself remains a closed preserved original; any ordinary compatibility/RW
preparation applies ONLY to the restored working copy and is declared before
subsequent `create=False` readback.

## Frozen eight-case matrix

All faults and direct fixture construction are explicitly labeled. They do not
change old evidence or pretend to be spontaneous production incidents. Each
case preserves source/baseline, actual attempted operation, failure boundary and
observations BEFORE any cleanup. Case IDs/order and variants are fixed:

| Case | Fixture/operation | Required observation |
| --- | --- | --- |
| B01 complete_roundtrip | Two indexed datasets sharing a physical CAS object, one valid unindexed physical manifest with its closure and one safe orphan; perform real SQLite backup and NEW-root restoration | Exact logical Catalog/indexed IDs and all public-reader bytes match; every physical manifest/CAS entry preserved and fully hashed; source backup-phase fingerprints unchanged; DB physical equality not required |
| B02 exclusive_gate | Separate owned process really holds EX on actual source root inode, reports ready/PID/device/inode | Backup refuses nonblockingly BEFORE Catalog/CAS file IO; persist zero attempted reads there, no published target; explicitly release/reap holder, preserve its actual exit |
| B03 sidecar_present | Separate variants add an explicitly declared synthetic WAL, SHM or journal marker to fresh closed fixtures | Each refuses before SQLite open/CAS payload read and publishes nothing; preserve marker/source bytes; these markers test the admission rule, not real WAL recovery |
| B04 content_invalid | Separate variants remove one referenced CAS or flip one byte without changing size in a referenced CAS | Whole backup refused, no target publication or silent repair, damaged originals retained; fully hashing retained content must expose corruption |
| B05 unsupported_catalog | Separate nonempty user_version0 and unknown user_version2 Catalog fixtures | Explicit refusal, no initialization/migration or published target; original Catalog/content preserved |
| B06 mixed_authority_root | Add a declared synthetic reservations namespace to an otherwise valid DatasetStore | Whole root refused BEFORE Catalog/CAS file IO; marker preserved; never instantiate/read a research authority or copy mixed namespaces |
| B07 existing_destination | From a valid actual backup, attempt NEW restore, then explicit same-target repeat and separate known existing empty/nonempty destination variants | First NEW restore can complete; repeat and both existing variants refuse before writing them; existing destination bytes/entries remain exactly unchanged |
| B08 interrupted_publication | Separate restore variants: injected ENOSPC after a real copied-file prefix BEFORE stage publication; injected EIO at private-parent fsync AFTER complete stage rename | Prepublish: NOT_PUBLISHED, known partial stage effects retained in evidence before bounded private cleanup, no final target. Postpublish: complete target retained, IO_UNCONFIRMED/durability UNKNOWN, never successful restoration; independent content readback cannot upgrade durability |

B01 is the positive case, B02--B07 are explicit negative cases, and B08 preserves
the required inability to conclude durability. An expected refusal can make the
rehearsal observation correct; it does not make the backup/restore operation a
success. The selected outcome vocabulary is local operational evidence:
`COMPLETED`, `REFUSED`, `NOT_PUBLISHED`, `IO_UNCONFIRMED`, `NOT_RUN` or `UNKNOWN`,
with phase, diagnostic and publication/durability fields recorded separately.
Unexpected exceptions, partial coverage or inability to induce a required
boundary make overall acceptance false. No all-success/rollback fiction.

## Frozen operational budget and evidence

Exactly8 case IDs above. At most24 charged child invocations including identity
and the actual holder; at most32 charged backup/restore operation admissions
across those children; at most8 charged SQLite backup-call admissions and8
charged restore attempts, including explicit repeats and known-existing targets
that refuse before publication. These caps bound CHARGED admissions; separately
record actual starts, completions and publication observations. Unknown actual
execution is not zero and cannot restore quota.

Charge counters BEFORE preparation/start/call. The parent supervisor reserves
each child's declared operation/SQLite-backup/restore ceilings from those same
shared caps BEFORE launch; the child checks each remaining granted admission
before its operation. Retain the entire parent grant after startup error,
timeout, partial execution or failed evidence persistence; do not refund or
reuse an index based on a missing/last child report. Record a charged startup
failure even when no PID exists. These are experiment limits, not research
slots or a new product quota.

Each child ordinary wait is at most30s and clipped to the remaining shared180s
monotonic supervisor admission/wait deadline. No new operation, recovery or child
starts after exhaustion; backup progress callbacks also check remaining time.
Holder ready/release ordinary waits are each at most2s, clipped to that same
deadline. Cleanup/reap for a genuinely owned live child is separately bounded5s
per child and recorded; it can extend observed wall time beyond the admission
deadline. No stale-PID signaling or unbounded `communicate`/wait on failure. These
controls do not preempt kernel IO, fsync or guarantee physical runtime limits.

Each fixture snapshot has at most64 manifest+CAS entries, at most1MiB per Catalog
or CAS object,16KiB per manifest, and8MiB total Catalog+manifest+CAS bytes. Bound
actual reads/copies and scans; reject excess before publishing any partial
subset. Preserve at most64MiB total raw images and8MiB total helper transcripts,
with at most1MiB combined stdout/stderr per child and1MiB outer report. Hitting a
bound preserves the known prefix and an explicit incomplete/limit failure;
never accepted=true, never silently truncate a complete-looking record.

Persist a separate operational report and complete records tree: interpreter
and installed distribution identity, actual sdist/source driver SHA, full helper
entry/argv, admission/start/wait/cleanup facts, counters, elapsed times, actual
stdout/stderr/exit, case/variant outcomes, fault origins/hits/errno, holder
identity, SQL backup progress, logical rows/schema, full inventories/hash/size
facts and bounded raw Catalog/manifest/CAS images before/after each relevant
phase. Include source/backup/restored and failed-stage images needed to verify
the conclusions. Record each ordinary preparation/read separately. No accepted
boolean substitutes for those oracles; no transcript is a canonical research
receipt, signature, independent security review or identity attestation.

## Remote integration, preservation and exit

All project execution, imports, tests, lint, formatting, typing, building and
installed/native runs remain REMOTE GitHub Actions CPU ONLY. Reuse the SAME four
existing controls jobs after the dataset-fault exercise. Each uses the actual
independent installed core wheel; source-wheel profile selects the driver from
the actual matching sdist. A new SEPARATE backup-rehearsal artifact preserves its
report and complete records even on failure. Keep all17 Engineering checks,
existing15min controls jobs and every existing child/control/CI limit unchanged.
Do not borrow capacity by raising caps, repeating completed research or dropping
accepted regressions. A script budget failure remains visible evidence.

Binary-hash the entire existing controls, retention and dataset-fault record
trees before and after this exercise, including their manifests, and compare
their complete regular file sets. Do not open their Stores or SQLite Catalogs.
Keep their drivers, schemas, artifacts and original research histories intact.
Historical CLOSED evidence is immutable. Existing guards must forbid network,
native adapters, research authority/reserve/publish entry points during the new
exercise; fixture DatasetStore publication is the separately declared setup.

Own focused driver tests and fresh full existing remote checks are required.
Read actual payloads, original transcripts and independent raw inventories;
do not infer success from a green status/report flag alone. Documents/runbook
must distinguish successful content recovery, refusal, known partial effects
and durability uncertainty. Defer a stable operator interface, broader store
families, versioned migrations and production recovery guarantees to later
explicit refinement of the unchanged parent plan.

M1 stays DISABLED/not integrated; M2 unsupported. Independent security reviewer
UNASSIGNED/NOT_PERFORMED; external real humans0 attempts/0 successes/PENDING,
#24 OPEN, no activation or30-day reuse window. No AWS start, host qualification,
original24 rerun, old-host export/ACK, outreach, listener, release or beta claim.
CI, AI and owner acceptance do not replace a real external human or independent
security review. #47 stays OPEN after this bounded first6h spike.
