# Minimum reference recovery gate v1

Design for docs-only freeze, 2026-12-03 Asia/Singapore. S16-02b / #47 selects its
original remaining6h after owner accepted PR128, merged as
`dd34264765053e4882c9d370d84939d72aa3661a` at07:21:22Z. Forecast6h: contract1,
implementation2, remote qualification2, runbook/closing record1; not actual hours.
S16 original32h =6accepted +6selected +20UNCOMMITTED (#46 original12 +#48 original8).
S15 original34h =20accepted +14UNCOMMITTED. No capacity transfer or new story.

This contract and [ADR0064](../adr/0064-minimum-reference-recovery-gate.md) must be
the ONLY files in an initial docs-only commit, actually pushed and exactly read
back at that revision BEFORE implementation. Own verification/acceptance are
PENDING. PR128's CLOSED evidence is immutable and is not edited into new results.

## Purpose and acceptance boundary

Finish #47's minimum technical recovery scope: explicit old-format support or
refusal without overwriting originals; a real minimal reference backup/restore;
and usable incident/runbook evidence for interruption, corruption and budget
exhaustion. PR128 already demonstrated the fixed DatasetStore B01--B08 experiment.
Now turn the manual cross-record acceptance work into a bounded executable check,
and retain a separate actual released-format compatibility observation.

This is a finished bounded delivery, not another open-ended spike. New owner
acceptance can close #47's refined technical scope; no automatic02c, stable
backup service, general migration framework, product backup CLI/SDK/API, arbitrary
user-data recovery, whole research-store restore, beta or RPO/RTO guarantee.
S18/S19's larger migration/deployment/recovery work stays separate.

## Facet A: current-record consistency checker

New `scripts/check_minimum_recovery.py` uses only stdlib, with zero subprocess,
SQLite connections, native execution and network calls. Per invocation it reads
exactly four explicit current qualification RECORDS roots: controls, retention,
dataset-faults and dataset-backup; plus one declared profile: `core`,
`ubuntu-24.04`, `macos-26` or `source-wheel`. It never instantiates their Stores,
loads executable callbacks or treats a record path as permission to repair it.

This checks consistency of trusted current-CI records, not authorship, historical
authenticity, independent native execution or hostile-owner containment. Current
checkout/wheel/sdist/artifact provenance is additionally checked by actual CI and
artifact audits; do not invent source fields absent from an input format.

Required independent checks, rather than trusting an `accepted` boolean:

- Supported report kind/version, fixed profile/scope, complete regular-file set
  and original `artifact-files.json`; hash actual bytes and sizes. Reject links,
  special files and escaping references. Verify each input's ACTUAL supported
  format, helper entry/argv, exit and fixed-case references. Backup records
  provide binary stream refs/hash/size and require full byte verification. Older
  controls/retention/fault formats may instead retain normalized text in JSON:
  hash those actual files and check their saved text/exit fields, explicitly
  retaining that limitation. Do not invent original raw bytes by re-encoding
  text, or declare those accepted formats incomplete solely for lacking a
  binary-stream field they never promised.
- Pin the unchanged PR128 backup driver to
  `9c5a16107bd61910a4afa72497c1f03380d7271a0005156fbe619913f16beb76`;
  compare the actual full helper entry and report pin. B01--B08, that driver and
  their original operation limits are unchanged; this checker adds no rerun.
- Compare each of the THREE actual original record trees AFTER SDK against BOTH
  complete before/after inventories in the backup records, including original
  manifest bytes. Do not compare merely two self-reported flags or omit files.
  Archive transport may omit empty directories; distinguish actual regular-file
  checks from the separately recorded remote directory inventory.
- Reconcile11 children, charged grants19 operations/3 SQL backup/7 restore
  attempts, observed counters and retained precharge/launch/completion evidence.
  Actual must not exceed its grant; missing actual is UNKNOWN, never0. Preserve
  each profile's24/32/8/8 caps and64MiB image/8MiB transcript caps. These are
  operational qualifications, not additional research slots or a shared
  cross-profile research budget.
- Check B01's actual SQL completion evidence, logical Catalog comparison,
  complete physical3-manifest/8-CAS reference closure including one unindexed
  manifest and one orphan, source backup-phase invariance, exact public
  manifests/role bytes and separately declared normal SQLite lifecycle phases.
  Do not query SQLite or equate physical DB bytes with logical identity.
- Check the real holder PID/dev/inode/release/exit in B02; zero early payload IO
  in B02/B03/B06; the three sidecar variants; retained missing/corrupt originals;
  nonempty version0/version2 refusal; mixed-authority refusal; and B07's new
  target versus preserved repeated/existing targets. Check actual raw images
  and operation fields, not just case names.
- B08 must retain an actual copied-file prefix/ENOSPC before publication and a
  complete target with injected parent-fsync failure AFTER publication.
  `IO_UNCONFIRMED`/durability UNKNOWN stays UNKNOWN despite valid content
  readback. Per profile there are7 restore attempts,3 publications, only2
  COMPLETED restores and1 postpublish UNKNOWN; never call all3 successful.

Core transport-only evidence cannot become native qualification. Read only
actual current inputs: do not claim this facet independently replays every Job,
ACK, campaign or runbook mechanism. Its required facts come from the four roots;
accepted mechanism references elsewhere in the runbook are a separate category.

### Result and failure semantics

Produce a separate bounded versioned operational JSON report, with declared
profile, input/source pins actually available, required-check observations,
complete input inventory references/hashes, counters/limits, missing evidence
and limitations. It is not a research receipt or execution authority.

| Result | Exit | Meaning |
| --- | ---: | --- |
| `TECHNICAL_PASS_FIXED_REFERENCE` | 0 | Every required observation for the declared supported profile is complete and consistent within the fixed scope |
| `REJECTED` | 1 | Observed integrity mismatch or semantic contradiction, including corrupted bytes, known-profile scope mismatch, actual above charged, or upgrading the B08 failure to success |
| `INSUFFICIENT_EVIDENCE` | 2 | Missing/incomplete/unknown evidence, unsupported profile/version, IO that prevents a conclusion, or a resource limit; not a passing skip |

An expected B08 UNKNOWN with its complete fault/partial-effect evidence can
satisfy that negative test. Unknown provenance, missing raw bytes or unknown
actual execution cannot. A semantic contradiction already observed is not
erased by a later missing field. Save the known prefix, each reason and any
later inability to inspect; never silently truncate into a complete report.
Output IO failure is visible failure, never an exit0 without its promised report.

Each invocation:4096 regular files and4096 directories (8192 entries total)
across all four roots;64MiB/file, JSON<=8MiB;
256MiB total ACTUAL bytes read;30s ordinary monotonic deadline; report<=1MiB.
Charge before reads and bound scans BEFORE building an unbounded list; no
reset/refund after partial IO. Before and
after the checker, hash complete input regular-file sets including manifests,
even on a failure where possible. If an input cannot be read or a bound stops
inspection, preserve the inspected prefix and explicit incomplete inventory;
do not assert full invariance. Output must be NEW and disjoint from inputs,
with no overwrite or writes inside them. These are admission/ordinary-IO limits,
not preemption of kernel IO or a hostile-filesystem security guarantee.

## Facet A qualification: six fixed in-process cases

New `scripts/qualify_minimum_recovery.py` calls the checker IN PROCESS after SDK
in the SAME four existing controls jobs; no children, SQLite/native/network
calls, extra research execution, new top-level job or timeout increase. Use the
matching actual sdist checker/qualifier for the source-wheel profile. Preserve
an independent always-uploaded report and complete qualification records.

| Case | Fixed input and required result |
| --- | --- |
| G01 | Current original four roots: `TECHNICAL_PASS_FIXED_REFERENCE` |
| G02 | Flip one copied file byte without updating its manifest: `REJECTED` |
| G03 | Coherently update dependent hashes/refs but make observed actual exceed charged: `REJECTED` for the semantic contradiction |
| G04 | Remove a required copied raw stream and update its own manifest: `INSUFFICIENT_EVIDENCE`, not zero actual or success |
| G05 | Coherently update dependent hashes/refs but upgrade B08's postpublish outcome to success: `REJECTED`; valid content cannot settle the fsync uncertainty |
| G06 | Change one OLD copied record file and update its original manifest, while backup before/after inventories stay original: `REJECTED` against actual bytes |

Only fresh disposable COPIES are mutated; unchanged inputs are read-only. For
coherent mutations update every otherwise checked dependent hash/ref so a stale
hash alone is not the intended oracle. Persist fault origin, full negative
copies, actual checker output/exits, original inventories and known partial
effects BEFORE cleanup. Preserve the original four trees byte-for-byte. A
qualification process exiting0 for an expected refusal does not make that
checker invocation or restore operation successful.

At most6 checker invocations, precharged with no refund on failure; shared90s
ordinary monotonic admission/wait, total actual read<=1GiB, total copies<=128MiB.
No invocation/extra recovery after exhaustion; retain partial evidence and mark
qualification incomplete. Keep every per-invocation cap above. A bound on total
ordinary work does not certify hard kernel runtime. Meaningful unit negatives
also cover wrong driver pin, missing fixed case, core/native scope confusion,
unsupported version, IO/limits and report-persistence failure.

## Facet B: an actual released-format compatibility anchor

Schema0/2 refusal is not itself evidence that an actual older release remains
readable. Preserve the original `examples/evidence-demo` bytes from the released
[0.1.0a1 anchor](../releases/0.1.0a1.md): bundle ID
`bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f`.
That release/tag/anchor and historical records are not rewritten or regenerated.

Amend existing `scripts/smoke_evidence.py` with paired OPTIONAL
`--compatibility-report` / `--compatibility-records` paths. Supplying only one is
invalid. Both destinations must be NEW and disjoint from the sample and existing
outputs. Only this opt-in qualification mode asserts the released sample pin
BEFORE verification; default/custom-example semantics remain unchanged.

Reuse the existing FIRST GUARDED `verify-evidence` in `_offline_diagnostics` and
its actual receipt. Preserve binary stdout/stderr from THAT invocation, full
guard entry/argv, requested interpreter executable, exit, original manifest and sample copy,
complete before/after inventories, expected pin, actual receipt and call counts.
Do not re-encode a normalized text capture and label it the original raw stream.
The existing argv establishes the requested executable, not an independently
measured child identity. Child PID/version/installed-package facts absent from
that call remain UNKNOWN; add no identity/health subprocess. A historical
receipt's producer metadata is not the current installed interpreter identity.
No extra CLI invocation or research protocol. Preserve ALL existing assertions
and the original exactN+9 calls (N=unique sample CAS), shared90s deadline and
per-call15s waits. Added preparation/persistence must not reset that deadline.

The native producer path stays unchanged. Historical compatibility verification
itself stays offline: guard rejects native imports/replay, SQLite, network and
worker calls. Preserve `native_replayed=false`; this is portable baseline-v1
evidence readability, not DatasetStore migration or engine re-execution.

Bound the sample at8MiB, all compatibility records at16MiB and report at1MiB,
within the EXISTING90s diagnostic phase. Save failure/missing/limit evidence
where possible; never emit a passing compatibility artifact for partial work.
Read-only sample invariance includes names, bytes and existing stable metadata
excluding atime. Record pre/post inventories and actual copy/sample identities;
the existing guard/assertions retain their meaning.

Wire paired flags into the SIX EXISTING smoke_evidence invocations: macOS
inspection, distribution, native Ubuntu/macOS, preview core/native. Preserve
FIVE always-uploaded compatibility artifacts, with both preview sets together
in the preview artifact. No extra call, helper assertion removal, job, research
slot or increase of an existing timeout. Old-format support is qualified only
when all six actual current-head reports and their raw payloads are verified.

## Runbook, conjunction and stopping point

Publish a practical incident table: symptom -> preserve originals -> existing
read-only inspect -> allowed explicit action or STOP. In particular, a committed
result with lost ACK uses its existing explicit acknowledgment path, not replay;
unfinished execution is not refunded and a real retry needs a NEW slot from the
SAME original authority; corruption, unknown format and uncertain publication
retain original evidence and restrictions. Do not prescribe copying an old
ledger over a current one, deleting WAL/SHM or treating producer failure as proof
that no result/slot was committed. List accepted existing mechanism references
separately from what this candidate's four-root gate actually observed.

Whole technical acceptance requires four actual current recovery-gate
qualifications, six actual historical-format reports, existing full17 Engineering
jobs/20 total current checks and own source/wheel/sdist/artifact audits. Facet A does NOT pretend to
ingest a compatibility root absent from its four inputs, nor replace this outer
conjunction with its exit0. Critical failure or missing mandatory evidence keeps
the technical gate unsatisfied and the platform alpha.

All project imports/execution/tests/lint/format/type/build/install/native remain
REMOTE CPU only. Original5/8/11, golden, PR94, reference24+21=45 and600/10/2 stay;
no reset/refund/committed-result rerun. M1 DISABLED/not integrated, M2 unsupported,
security UNASSIGNED/NOT_PERFORMED, external humans0/0/PENDING/#24 OPEN; no activation
or30-day reuse window. No AWS start/qualification/old ACK, outreach, listener,
release or beta. Owner/CI/AI cannot supply independent human/security acceptance.
