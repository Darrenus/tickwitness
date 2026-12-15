# Cancellation qualifier pre-admission read refusal v1

Date: 2026-12-15, Asia/Singapore. Freeze and publish this contract plus [ADR0068](../adr/0068-cancellation-qualifier-read-admission.md) before changing the qualifier. Companion defect [#141](https://github.com/Darrenus/tickwitness/issues/141) uses a 4h forecast within ongoing quality, not new feature capacity; actual effort UNMEASURED. The [product replan](../planning/real-workflow-release-replan-2026-12-15.md) remains 198h specialized plus90h routine quality, and does not start its product work.

## Observed failure and scope

Documentation source70a313a83eb8fff93004573c82dced131b1a45d2, actual CI0f69078da6b964e3ce346ff9ec1b0684516cc3b9, failed [Engineering49480846504/job152325903571](https://github.com/Darrenus/tickwitness/actions/runs/49480846504/job/152325903571). The installed macOS control smoke stopped at its cancellation refusal assertion, before retention/SDK/backup/recovery qualification. Transcript0180 records exit9, empty stdout and this complete JSON:

```json
{"error":{"code":"job_conflict","message":"Job catalog read is busy; retry read"}}
```

The existing cancel CLI reads store.get before calling request_cancel. Existing readonly Catalog handling can produce this exact error from several branches; which underlying branch occurred here is UNKNOWN. No cancel intent was present for this transport case in the returned artifact. The unchanged qualifier only recognizes the different exact message Another writer owns the Job control gate. The failure is a pre-admission qualifier gap, not a failed replay, platform-zero execution, successful cancellation, independent security review or external adoption.

## Narrow repair

Only scripts/smoke_job_controls.py::_invoke_cancellation gains the second exact complete refusal above. Keep the existing exact gate-busy refusal. Both require exit9, empty stdout, one unambiguous JSON object with exactly error/code/message and exact strings. Keep duplicate-key and NaN/Infinity rejection. Unknown fields, readonly_snapshot_unstable, other conflicts, changed cancellation key/catalog, unsafe metadata, other exits, partial output, timeout and unconfirmed IO do not gain retry authority.

Both refusal kinds, including mixed sequences, share the original maximum16 invocations and ONE absolute10s monotonic deadline from the original call. Every subprocess uses only remaining time; sleeps remain bounded by the existing0.02s and remaining window. Arguments are frozen once: installed executable/entry, job, cancel key and the same readonly/catalog path. No per-message clock, count reset, widened timeout or later automatic research execution.

Every completed invocation retains its exact original transcript and observed exit. An exit0 response is returned once with its actual status; do not promote too_late/already_terminal to accepted, repeat successful cancellation, or invent stop/cleanup success. Actual profile cancellation/termination/cleanup/original-slot assertions remain unchanged. Production CLI, Catalog/store, control, Job/worker semantics, frozen data/protocol/result, SDK, IPC and budgets are unchanged. No arbitrarycode9 retry or weakened validator.

## Qualification

Add deterministic remote regression for each exact refusal then success, mixed refusals, all16 refused, original10s exhaustion and shrinking subprocess timeouts; preserve fixed-argument and original-transcript assertions. Both kinds must retain strict rejection of malformed/duplicate/additional fields, partial output, timeout, other errors and unknown/conflicting statuses. The observed real failure is preserved; the repaired source needs its own complete remote runtime and installed-profile evidence. No blind rerun turns the original failure into PASS.

No model call, old AWS24/post-ACK replay, M1 enablement, external-human credit, research budget reset/refund or product release is authorized. All project execution remains remote GHA CPU.
