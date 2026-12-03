# ADR0064: Finish the minimum reference recovery gate with actual evidence

Date: 2026-12-03 Asia/Singapore. Status: awaiting actual docs-only remote
freeze/readback; implementation, own remote verification and acceptance PENDING.
S16-02b / #47 original remaining6h.

## Context

Owner accepted PR128, merged as `dd34264765053e4882c9d370d84939d72aa3661a`
at07:21:22Z. Its first6h established real SQLite backup/new-root restoration and
B01--B08 boundaries. Four actual backup payloads, raw images/streams and the
12 original record artifacts were checked; prior CLOSED evidence is immutable.

The remaining parent acceptance concerns explicit legacy-format boundaries and
usable recovery/runbook evidence. Manual cross-artifact checking should become
a repeatable current-candidate check. A synthetic unsupported schema fixture
does not establish that a genuinely released format remains readable; the
released0.1.0a1 baseline sample supplies a real immutable anchor.

## Decision

Actually push and exactly read back ONLY this ADR and the
[minimum recovery contract](../contracts/minimum-recovery-gate-v1.md) before code.
Use the remaining6h for a finished bounded technical delivery, not another spike.
S16 original32h =6accepted+6selected+20UNCOMMITTED; S15 remaining14h is untouched.

1. Add a stdlib, read-only four-record-root checker. It performs no subprocess,
   SQLite, native or network work, and independently checks actual file bytes,
   manifests, raw streams, counters, pinned backup helper, B01--B08 evidence and
   actual old records AFTER SDK against both backup inventories. Explicit exits
   distinguish fixed-reference technical pass, contradiction and insufficient
   evidence. Keep the expected B08 UNKNOWN; publication is not successful restore.
2. Qualify it in process with six fixed positive/negative cases, mutating only
   disposable copies. Keep all original record trees, research authorities and
   budgets unchanged. Run after SDK in the same four controls jobs with separate
   always-retained evidence and unchanged15min caps.
3. Extend existing evidence smoke by paired optional compatibility outputs. Bind
   the actual released baseline bundle
   `bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f`
   before verification in that mode. Retain the first EXISTING guarded verify's
   raw receipt/streams and sample inventories; preserve N+9 calls and90s/15s
   limits, default/custom-example semantics and every existing assertion.
   Six existing invocations produce five always-uploaded artifact sets; no extra
   CLI or research execution. This supports baseline-v1 readability, not DB migration.
4. Consolidate the operational runbook using existing read-only diagnosis and
   explicit recovery contracts. Accepted prior Job/campaign mechanisms are
   references; do not claim the four-root checker re-evaluates all their states.

Whole qualification is conjunctive: four current recovery qualifiers, six actual
historical-format reports, the complete existing17-check suite and raw artifact/
source-package audits. The per-profile checker does not invent absent historical
inputs or independently certify source authenticity. Limits and failure/UNKNOWN
rules are fixed in the contract before implementation.

## Alternatives and consequences

A public backup CLI now needs supported user-path publication, persistent format,
idempotence, interface and recovery promises beyond the accepted private-parent
experiment. It is not necessary for the parent's minimum technical acceptance.
Another generic spike would avoid a defined stopping point. An `accepted=true`
aggregator or unknown-schema-only matrix would miss real corruption, false budget
claims, durability upgrades and actual older-format regressions.

This checker is a current-CI consistency gate, not a hostile-input sandbox,
signature, native-execution attestation, product recovery API, RPO/RTO guarantee
or release permission. If mandatory evidence fails or is missing, keep alpha.
After this slice's real owner acceptance, close #47's refined technical scope;
do not automatically add02c or consume #46/#48 capacity. Their actual adoption
and beta prerequisites remain separate. M1 stays disabled, M2 unsupported,
security NOT_PERFORMED and external humans0/0/PENDING. No AWS work, original
research-budget change, old-record mutation or invented human evidence.
