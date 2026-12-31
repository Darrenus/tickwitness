# ADR 0080: A separate contract for actual source-to-spot mapping

Date: 2026-12-29 UTC. Status: proposed declaration; no executable capability registered.

## Context

The source DTO audit contract describes a closed source representation and complete occurrence accounting. The product spot contract describes typed observations, exact units, clocks and knowledge limitations. Neither is an implemented adapter between the two. An audit receipt cannot be used as an open source-processing allowance, and the original synthetic mapper's request or output namespace cannot label actual data.

The missing boundary includes source-event and parent-disposition joins, whole-message snapshot aggregation, trade seeds, instrument observations/deletion, opaque controls, field precedence and exact identity. A source can be structurally accountable while its chronology, state transitions, rule denomination or historical execution eligibility remains unknown. A later metadata response, final state or field name cannot supply missing transition evidence.

## Decision

Freeze the [actual spot mapping contract](../contracts/actual-spot-source-mapping-v1.md), its [machine declaration](../../research/contracts/actual-spot-source-mapping-v1.json) and [technical plan](../planning/actual-spot-source-mapping-contract-2026-12-29.md) together before selecting any implementation. This declaration registers no parser, service, command, SDK method, worker or runtime admission.

Four event variants map to the four event-backed product kinds: one whole book carrier becomes one book batch; a trade occurrence becomes an insert trade or historical seed; an instrument row or explicit instrument deletion becomes one instrument-rule observation. Parent carriers independently supply opaque source controls or disconnect boundaries, completing the six product payload kinds. Controls do not create source events, and a disconnect is counted once.

Use exact integer/rational arithmetic, independently preserved native and vendor-receive fields, explicit timestamp precedence and complete-carrier atomic rejection. Copy already scaled quantities once and validate their declared native-unit relationship without filtering order-lot residuals. A partial book message is never processed as one independent snapshot per row. Missing fields are not carried forward from another instrument record.

Bind every source occurrence to its applied parent row and every carrier to its original parent line and contiguous row range. Keep the complete parent artifact as the authoritative record of non-applied rows instead of recreating that ledger in a derived crosswalk. Source atoms and carriers have disjoint, closed crosswalk variants and independent conservation equations. No ID or content deduplication deletes occurrences.

Keep full derivation identity separate from occurrence identity. The full identity binds complete inputs and qualified mapper/producer semantics; occurrence IDs bind the unchanged scope and original carrier/row bytes so a complete-carrier suffix cannot revise an unchanged prefix. Neither identity authorizes reading or execution.

Exclude unqualified policies explicitly. In particular, non-null minNotional has no admitted source-denomination transform in this contract; it rejects its complete carrier instead of becoming an assumed USDT rule. Different non-null tick, lot or multiplier observations require another qualified interpretation. Unknown parent scope/time remains unknown; invalid published native time never falls back to another clock.

## Consequences and acceptance

The result is a precise declaration for later bounded implementation, including honest refusal paths. It does not establish that a particular sealed package fits the mapping or its representation maxima. A complete structural mapping would still not qualify state, historical availability, native CASH execution, research or publication.

Runtime limits are distinct from representation maxima. A later operation requires independently approved exact input/custody bindings, purpose/exposure/rights, qualified implementation semantics, a concrete effective operation profile, private transport, cancellation/cleanup/return and immutable result/ACK policy. Missing evidence or limits is NOT_READY before payload access. No preceding operation is reopened and no isolation fallback is implied.

Contract-only acceptance checks the consistency and exact published bytes of the four documents. Existing remote documentation checks validate the declaration's integration; they are not mapper or actual-source test results. Later implementation must independently qualify the complete positive, negative, unknown, atomicity, resource and recovery matrix without deriving expected results through the mapper under test.
