# Reference CI purpose separation v1

Status: FROZEN before implementation, 2026-12-02. Maintenance of the original
15h ongoing-quality reserve:4h forecast (contract1, implementation1, remote
verification1.5, docs0.5), separate from S15-02a selected6h. Prior journal
companion4h and this4h are forecasts within that same15h, not new capacity or
measured effort. #43/#44 remaining6h each stay UNCOMMITTED; stable72parents.
This file and [ADR0061](../adr/0061-reference-ci-purpose-separation.md) must be
ONLY two files actually committed/pushed/exactly read back before implementation.
Update unaccepted Draft PR125; do not merge or assume owner accepted f80ffc2.

## Root cause and allowed correction

Actual legacyrun46813720188/sourcef80 has123loadedprofiles and123attachments;
100kernel-exported literal <unknown> (91unconfined/5enforce/4complain). The
old frozen GHA attached-policy preflight correctly refuses before any command
or load. Kernel source may explain opaque export, but is not a binary binding
to this runner. Preserve old REFUSED/commands[]/loadfalse/qualifierSKIPPED and
NOT_RECORDED counters, not zeros. Previous M0 Engineering17/17 and historical
EC2v3reference evidence remain independently scoped, not retroactively changed.

The defect is the obsolete automatic GHA live-qualification schedule after
ADR0047 selected the dedicated attachment-free EC2 reference. Correct CI duties;
DO NOT treat <unknown> as safe, ignore opaque profiles, disable AppArmor/NNP,
change sysctls or use continue-on-error/catchREFUSED-to-success. Leave original
policy/parser/bootstrap/qualifier/providers and their negative tests byte-identical.
This does not qualify the legacy GHA host or enable M1.

## Workflow lifecycle

Replace .github/workflows/restricted-reference.yml with accurately named
Reference contract regressions / job reference-contracts. It runs on PR,
main push and manual workflow_dispatch, always in REGRESSION_ONLY scope.
No privileged/live qualification path remains under those automatic events.
Archive original f80workflow bytes under research/security/legacy-restricted-reference-workflow.yml,
outside .github/workflows; it is inactive historical source, not a permitted
manual shortcut. Existing explicitly selected EC2 driver remains the separate
real-host path; this change grants no new manual qualification/run/window.
Reactivating legacy host qualification requires a separately frozen, demonstrably
observable environment and original-budget admission, not a checkbox or blind retry.

The new .yml document uses standard JSON syntax (valid YAML) so workflow boundary
tests can parse the actual configuration with stdlib json without a new YAML
dependency. This is configuration only, not a new domain format. One Ubuntu24.04
non-root job, contents:read, pinned checkout/uv/upload actions matching existing
approved digests, uv0.12.13/Python3.12 and locked dependencies. Cap10min; original
Engineering17jobs/native40/core30/preview15 unchanged. No sudo, apt, policyload,
real qualifier, AWS/SSH/IMDS, budget store or probe subprocess is invoked by
workflow commands. Synthetic tests may model those boundaries without operating
the real host. No extra matrix/protocol/admission capacity is created.

Run the actual existing fail-closed policy, legacy-assessor/diagnostic and
EC2policy/v3driver fixture regressions plus new reference-CI regressions:
tests/test_reference_policy.py, tests/test_restricted_reference_qualification.py,
tests/test_restricted_reference_diagnostics.py, tests/test_ec2_reference_policy.py,
tests/test_ec2_reference_qualification_v3.py, tests/test_reference_ci.py.
Preserve actual JUnit at /tmp/reference-contracts.xml. Tests must still assert
opaque attachment REFUSED/no commands/load/retry/counters; invalid or exhausted
original budgets and malformed qualification/receipts cannot become qualified.
No unexpected skip/xfail/zero-test success is permitted. Do not modify old
assertions or skip markers to make this pass.

## Regression result and honest evidence

Add standalone stdlib scripts/report_reference_contracts.py, used after pytest
with if:always(). It reads the actual JUnit and writes an exclusively new bounded
JSON regression observation; it cannot execute tests, policies, subprocesses,
network, providers, ledgers, repair or retry. CLI --junit/--output paths and
--source-revision40lowerhex/--run-id positive decimal/--run-attempt positive decimal
are explicit CI metadata, never authenticated authority or a host manifest.

Input must be a regular non-symlink file, bounded1MiB; read once, reject unsafe
XML (DOCTYPE/entity), malformed/unknown structure, missing/invalid counts,
collection error, missing file and IO. Accept one testsuites wrapper with one
testsuite, or a single testsuite. Require nonempty actual testcase list, count
header equality, unique nonempty classname/name identifiers, at most one
failure/error/skipped child per case, actual outcome totals equal headers and
no skipped/xfail. Permit only pytest's ordinary properties/system-out/system-err
metadata, never treat other tags as passing cases. No successful output from
header totals alone. One failure/error means FAILURE; incomplete/unreadable/
malformed/empty/skipped evidence means UNKNOWN; both are nonzero. A PASS requires
actual nonempty full counts and0fail/error/skip. Never reuse a previous report.

Observation kind=reference_contract_regression_observation_v1/schema1, scope=
SYNTHETIC_CONTRACT_REGRESSION_ONLY, regression_status=PASS|FAILURE|UNKNOWN,
source_revision/run_id/run_attempt, tests summary or null, bounded reason for
UNKNOWN, host_qualification=NOT_RUN, legacy_GHA_reference=NOT_QUALIFIED,
product_m1=DISABLED and independent_human_security=NOT_PERFORMED. No fabricated
host/probe/admission/charge counters. JSON sorted/ASCII/allow_nanfalse/LF,
whole report <=16384bytes; reject existing output/symlink/no overwrite, preserve
input bytes. Stdout no success receipt; exit0 ONLY a complete PASS report;
FAILURE1/UNKNOWN2/invalid invocation or publication refusal nonzero. Output IO
must not turn failures green; no partial report is accepted. Report is a CI
observation, not importable evidence, qualification, certificate or budget token.
Always upload actual JUnit+report using the pinned action, retain30days. Missing
report/JUnit or upload errors remain visible; no success fallback. Workflow
result must fail on pytest/reporter failure, never hide it with job/step conditions.

## Meaningful acceptance and frozen gates

New tests parse actual JSON workflow: exact safe events/job, no privilege/live
commands or continue-on-error, reporter after pytest/always and artifact retention;
old workflow archived exact bytes/inactive. Real temporary JUnit fixtures cover
PASS and actual failure/error, skipped/xfail, zero/corrupt/missing/header-case
mismatch/duplicate IDs/unknown XML/entity/oversize/unsafe file/output collision,
metadata validation, exit codes, stable bounded full report/input preservation.
Actual old unknown-attachment main regression must pass, proving refusal remains.
All execution REMOTE. New source gets OWN full17Engineering plus Docs/transport
and new reference-contracts check, actual installed archive/wheel and full current
logs/metadata/selected critical payload evidence. No f80green inheritance. A green
reference-contracts means ONLY source regressions, never live host qualification;
old GHA remains NOT_QUALIFIED, historical REFUSED remains factual.

Original shared5/8/11slots/golden/PR94/reference24+21=45/60010/2 unchanged. No
reset/refund/committed-result rerun, AWSStart, original24rerun/newqualification,
oldhostexportACK, outreach/listener/release. M1DISABLED/notintegrated;M2unsupported;
securityUNASSIGNED/NOT_PERFORMED; externalhuman0/0/PENDING/#24OPEN, case tableEMPTY,
contact/reply/intent/assistanceUNKNOWN/noactivation30dayreusewindow. No CI/AI/owner
substitution for human gates. Old CLOSED924 and all older scopes are immutable.
