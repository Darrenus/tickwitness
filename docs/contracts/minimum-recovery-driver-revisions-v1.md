# Minimum recovery gate: explicit backup-driver revisions v1

Frozen 2026-12-14 Asia/Singapore before implementation. This additive revision applies within the same S16 #134/#48 selected5h verification/decision work. It does not edit or retroactively reinterpret minimum-recovery-gate-v1.md. The original PR128 driver remains the default.

## Explicit admission

Two literal revision names map to two reviewed, immutable SHA256 values:

| Revision | Expected backup driver SHA256 |
| --- | --- |
| pr128-v1 (default) | 9c5a16107bd61910a4afa72497c1f03380d7271a0005156fbe619913f16beb76 |
| prior-report-json8-v1 | b1be2e28c3dc8d89e67bdfa6370f20440b56d3cec5410150691cfc22a87abff9 |

The latter is precisely the bounded three-prior-JSON metadata reader repair frozen in s16-prior-report-read-2026-12-14.md. Its backup cases, operation grants, child limits and protected-input semantics are unchanged. Current candidate f0077f9 actually passed backup rehearsal but three Linux G01 checks correctly rejected it as backup_report_driver_pin under the unchanged legacy policy. Preserve those failures and their actual artifacts; do not call them infrastructure nonexecution.

The caller selects one revision explicitly, through a keyword-only backup_driver_revision argument or --backup-driver-revision option. Absent selection continues to mean pr128-v1. Never infer the policy from a report, accept any registered digest interchangeably, hash arbitrary current checkout code as trust, or redefine the old constant/default. Current Engineering qualification must explicitly select prior-report-json8-v1. All six G01--G06 checks use that single selection under the existing shared budget.

The selected literal digest must match the backup report header, every helper admission/completion driver_sha256, the SHA256 of the entire saved entry[2], and every relevant --driver-sha256 argv value. Mixed or mismatched pins refuse even when manifests and redundant records are coherently rehashed. Legacy selection rejects new evidence; new selection rejects legacy evidence. This only checks trusted current-CI consistency, not authorship or hostile-owner authenticity.

## Output and refusal

Keep the existing gate schema1 and backup_driver_sha256 field: the selected expected digest uniquely identifies its literal revision. Existing legacy output shape and interpretation remain unchanged. Unknown or non-string selections return INSUFFICIENT_EVIDENCE/exit2, diagnostic unsupported_backup_driver_revision, backup_driver_sha256 UNKNOWN, empty before/after inventories and checks, inventory_complete false/false, inputs_unchanged UNKNOWN and zero admitted/confirmed read bytes. Refuse before root normalization, filesystem capture or input IO; the usual finally inventory must not run in this branch. The CLI may reject an unknown choice at argument parsing, also before input IO. No fallback to legacy.

## Verification and unchanged boundaries

Remote regressions cover literal registry/default, explicit selection propagation through qualification, old/new/mixed pin checks (including coherently rehashed redundant records), and unknown revision before any input access. Current real four-profile G01 must pass; G02--G06 must retain their original exact semantic diagnostics. Merely returning REJECTED for an unrelated pin cannot pass a negative case.

No change to the six cases, expected oracles, ReadBudget limits, 90s/1GiB qualification envelope,128MiB disposable-copy bound, original17jobs, backup24/32/8/8 caps, SDK32/SAME180s, research protocol budget or experiment ledger. All Python and runtime checks run remotely. No model dispatch, provider probe, budget reset/refund, AWS test, original24/ACK replay, M1 activation, external-human credit or automatic new sprint. Original model campaign47166999241 remains FAIL/1 of16 requests used, usage UNKNOWN;15 unused is not execution permission. M1DISABLED, external human PENDING, securityNOT_PERFORMED, ALPHA-HOLD.
