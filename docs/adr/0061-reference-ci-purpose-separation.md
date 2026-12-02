# ADR0061: Separate source regressions from live reference qualification

Status: Implementation freeze,2026-12-02; owner acceptance PENDING.

The old automatic GHA job repeatedly attempts an environment-specific policy
closure already known to be unobservable. Actual run46813720188 returned100opaque
attachments of123. The fail-closed preflight is correct; treating opaque rules as
safe or catchingREFUSED into success would weaken the original contract.
ADR0047 already selected a separate attachment-free dedicated EC2 reference.

Replace obsolete automatic live qualification with a clearly named, nonprivileged
reference-contracts regression check. It executes the existing policy/admission/
assessor fixture tests, including the exact no-load opaque-refusal test. A strict
bounded JUnit assessor accepts only actual nonempty unskipped successful cases,
produces REGRESSION_ONLY/hostqualificationNOT_RUN observations and preserves real
failure or unknown status. No policy/parser/launcher/provider or old tests change.
Archive the old workflow outside active Actions. Re-enabling an actual-host path
requires a new environment/budget gate; this change authorizes no new probe run.

Use JSON syntax in the new .yml workflow to enable structural stdlib parsing of
the actual workflow without adding a YAML dependency. Server execution and
configuration regressions both validate the workflow. New check naming makes
source-test success distinct from historical qualification failure; do not reuse
the restricted-reference qualification status or suppress its historical result.

This4h maintenance forecast uses the original15h quality reserve, not S15 feature
remainders; previous journal4h+this4h are forecasts, not measured hours. Update
unaccepted DraftPR125 without auto merge. Full new-source remoteCI and evidence
are required by [the contract](../contracts/reference-ci-separation-v1.md).
M1closed, independent security and external-human gates pending, budgets unchanged.
