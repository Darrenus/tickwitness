# Preview qualification concurrency v1

Date: 2026-12-29 UTC. Prospective scope for [issue164](https://github.com/Darrenus/tickwitness/issues/164), frozen before implementation.

## Problem and acceptance

The accepted source `0f1326a34d15b66d3a96384945d05a03053b91b8` completed preview in 899 seconds with a 900 second job timeout. Existing timestamped logs show about 153 seconds in the core installation and checks, followed by about 703 seconds in the native installation and checks. This supports a concurrency experiment, not a guaranteed speedup or attribution of silent individual commands.

Keep the existing preview job, its 900 second timeout, its dependency gates and every existing engineering job. Target actual preview job duration at or below 810 seconds. Accept only a measured remote result, complete candidate CI and required evidence; do not infer speedup from local timings or estimates.

## Preserved verification

- Preserve all 37 existing smoke/qualification invocations and their arguments. Documentation checking, actual source extraction, all three interpreters, native dependency installation and final checksum checking remain required.
- Use the wheel and examples from the actual candidate source archive. Keep the core interpreter without native extras, the distinct native interpreter, and the unsupported interpreter used for compatibility checks.
- Preserve the existing core and native command order independently. In particular, budget reports precede findings and evidence; pairs precede findings; reduction search precedes comparison and jobs.
- Preserve every existing per-command limit, shared application budget, deliberate timeout/lease control, output path, report and archive. Do not shorten fault-injection waits, reduce observations or scenarios, substitute mocks, or reuse old candidate results.
- Four source/preview package payloads must remain identical bytes and all three checksum entries must verify. A preview is not a signed or published release.

## Bounded execution

Prepare the source and all interpreters/dependencies serially before starting the independent validation cohorts. Then allow at most two cohorts, one core and one native, within the same original job. Do not run dependent commands within a cohort concurrently. Each command runs at most once; no automatic retry or fresh application budget is created.

The two cohorts use independent report and temporary roots; their installed interpreters are shared only for read-only verification. No installation may overlap validation. Existing application process supervision and isolation claims are unchanged by this trusted CI orchestration.

Wait for both cohorts and collect both outcomes. A failed or cancelled command must not be hidden by another cohort's success. Dependent commands not executed after a failure must be explicitly marked. On cancellation, terminate and wait for the harness-owned current process groups; retain partial records. This orchestration does not claim containment of arbitrary untrusted descendants.

The global 900 second Actions timeout remains authoritative. Cohorts do not receive separate renewed 900 second clocks. Successful validation requires all planned commands to finish successfully within that original job.

## Evidence and regressions

Record the immutable command inventory and candidate identity, per-command argv, cohort, monotonic start/end and elapsed time, return code and terminal state. Preserve complete stdout and stderr as separate byte files with size and SHA256 commitments. Emit BEGIN/END progress and retain partial/failure records. Upload the telemetry using the same preview job even on failure when the runner permits cleanup.

Meaningful remote regressions must prove the literal legacy argv inventory, maximum concurrency two, serial cohort order, independent installation paths, complete output/timing custody, failure propagation, explicit dependent skips and cancellation cleanup. Toy commands may exercise the orchestration tests; production qualification continues to run every real original verifier.

The candidate's first remote qualification must establish its own source identity. Old successful jobs are retained as historical evidence and are not manually rerun to manufacture the candidate's result. Actual skipped tests and warnings remain visible.
