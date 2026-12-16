# R1-03b: exact decimal-to-declared-grid inspection

Date: 2026-12-16 Asia/Singapore. Selected by user continuation after accepted PR140/143/145 integration. Execution [#146](https://github.com/Darrenus/tickwitness/issues/146). Baseline main is 9dd6eb395fc0cf5fc2d815ebd6e20b2211eec655 / tree92e75f0961b0e4396244d13ed693e016c773a45b. PR139 remains independently pending and is not a dependency.

## Capacity and Ready

R1-03 original14h = accepted03a4h + selected03b4h + source-blocked/uncommitted6h. R1 original32h = acceptedR1-01 6h + accepted03a4h + selected03b4h + uncommitted18h (capture12h + source conversion6h). Specialized198h and quality90h remain forecasts; actual effort is UNMEASURED. This is an explicit preparation reorder, not a new four-hour addition or permission to start source capture/R2.

Ready for this numeric slice: caller supplies bounded decimal strings and an existing closed UnitDeclaration; no source schema or rights are assumed. Actual source clock/bootstrap/sequence/origin mapping, live samples, source-specific normalization and R2 remain NOT_READY/NO_GO. Repeated preparation must not be counted as a real business case.

## Deliverable

First separately publish and exactly read back this plan, ADR0071 and [contract](../contracts/decimal-grid-inspection-v1.md). Then implement pure domain ratios, a bounded immutable receipt and inspect-decimal-grid through a thin CLI. Public declaration API is reused; no private parser import, old schema mutation, SDK expansion, store or execution authority.

All 1..128 pairs retain complete price/quantity outcomes. Independent exact arithmetic examples and INT64 boundaries, remainder precedence, literal identity, unknown/duplicate/bool/float/Unicode input, full-size boundaries and forged receipts get meaningful regression. The real CLI and installed-entry walkthrough run remotely; native/process/network guards and unchanged source inputs are demonstrated.

## Development and remote acceptance

1. Freeze contract/ADR/plan and issue/capacity reference before implementation.
2. Implement domain and application seams with complete closed-schema result validation.
3. Integrate the CLI and original positive, negative and overflow examples.
4. Run focused tests, Ruff/format/mypy and standalone example only on remote core tooling.
5. Publish a Draft PR with its own source-bound required CI, actual package validation, original stdout/logs/artifacts and scoped owner acceptance pending. Preserve failures and exact budget lineage.

Main's automatic postmerge qualifications are separate actual runs and must not be confused with prior #145 PR qualification. Do not trigger a new spent diagnostic or borrow its green. No local project import/test/lint/format/build/install/native, AWS start, market API/metadata, vendor contact/purchase, strategy research or model request. M1 disabled, M2 unsupported, human0/0 PENDING, independent security NOT_PERFORMED, ALPHA/HOLD and CURRENT132 remain.
