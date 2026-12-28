# ADR0077: actual mapping algorithms under synthetic-only derivation identities

Date2026-12-27 UTC. Status: prospective decision for R2-01e / [#160](https://github.com/Darrenus/tickwitness/issues/160); implementation follows exact freeze readback. See [contract](../contracts/synthetic-spot-source-mapping-v1.md), [machine profile](../../research/contracts/synthetic-spot-source-mapping-v1.json) and [plan](../planning/synthetic-spot-source-mapping-2026-12-27.md).

## Context

Accepted153 declared product spot observations but did not implement mapping.155 checks caller-declared synthetic partition/units;157 audits source DTO structure without emitting observation/crosswalk;159 implements finite declared CASH accounting without market inputs. The next useful dependency is actual anti-corruption mapping code, rather than another count-only inspector or premature native engine label.

The parent product profile binds actual-source identity and has fixed development_exposed Knowledge. Synthetic fixtures cannot inherit actual source rights, integrity, data-ready or execution qualification by reusing that namespace. Opaque parent records do not retain all original control/reset/table/action/time values; complete source counts cannot supply missing state/PIT truth.

## Decision

Implement bounded original-synthetic v2-shape source+parent parsing, exact lexemes/UTC, complete carrier atomic grouping, six typed synthetic payloads, per-occurrence crosswalk and canonical manifest. New request/record/crosswalk/manifest/transport/verification formats remain synthetic-only. Parent-shaped fields are explicit proposals, never accepted actual ProductObservation artifacts. Source-role declaration is not authentication; do not publish actual private identifiers/hash blacklists or claim to recognize arbitrary real fragments.

Split pure frozen parser/types/value helpers from pure mapping and an independent four-original-bytes verifier. The latter verifies each source/payload and source/parent relation without calling the mapper. The application invokes the mapper once and caches exact artifacts/transport; CLI uses the same service/safe_input. Existing stable SDK, actual source adapters, workers and protocols remain unchanged.

Source framing/closedshape/topology/joins must establish the complete fixture or refuse the whole request. Product representation failures reject all source atoms of one carrier, continue complete accounting and produce explicit COMPLETE_ACCOUNTED_WITH_REJECTIONS. They cannot discard part of a snapshot or create a fake partial/full success. Unknown control/time/native sequence stay unknown. This mapping layer does not apply order-filter/Money qualification or reconstruct book state.

Observation IDs bind their own typed content, contract/case and occurrence coordinates, excluding full bundle hashes. Appending new complete carriers after an unchanged complete-carrier boundary therefore preserves prefix IDs; manifest hashes bind complete exact input/output bytes. Independent verification includes recalculated-hash tampering rather than trusting self-reported counts.

A future actual supervisor could reuse the schema-neutral pure algorithm through a separately authorized binding and serializer. There is no allow_actual switch, inherited secret/controller, automatic custody reopening or direct data-path access from the public synthetic API.

## Capacity and consequences

Transfer6h from original R2-03's8h to new R2-01e. R2 stays34h=16accepted+6selected+12uncommitted (02=10/03=2). The original01/03 business acceptance remains open. The displaced complete multi-episode/cross-environment explanation work is deferred/uncompleted, not promised free; restoring it requires another explicit equal future reallocation. Original198h/90h forecasts and all consumed run/protocol budgets remain unchanged; actual effort UNMEASURED.

The6h includes contract/code/remote regression/evidence/review once. No claim that it also finishes state/PIT, historical rules, actual-source transformation, native CASH, workers/protocol/verifier execution, forward confirmation, the real business case or Beta. M1 remains disabled, model paused, human pending and AWS stopped by default.

## Rejected alternatives

Reject counts-only “mapper” reports; actual namespace emission from synthetic; user-supplied expected grouping; full-source hash inside prefix record ID; sorting/deduplication/price aggregation to repair source history; per-row book partial commits; null-to-zero or latest-rule fill; discarding unrepresentable liquidity; returning partial source accounting as complete; and adding state/PIT/native simultaneously inside6h.
