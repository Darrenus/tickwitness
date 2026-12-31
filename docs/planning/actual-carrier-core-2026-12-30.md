# R2-01h: internal actual-schema carrier mapping core

Date: 2026-12-30 UTC. Entry: [PR167](https://github.com/Darrenus/tickwitness/pull/167) is accepted and merged. Its [mapping contract](../contracts/actual-spot-source-mapping-v1.md), machine declaration and source-schema policy remain unchanged. This slice implements a pure domain primitive exercised with newly authored synthetic literal bytes. It does not select a real-data operation or complete the first business case.

## Scope and architecture

The observation-evidence bounded context owns `domain/data_evidence/actual_spot_source_mapping.py`. `DtoLine` retains an immutable original LF record and its zero-based source-file ordinal. `map_actual_carrier` accepts in-memory source-event and parent-disposition tuples for one caller-grouped complete carrier, a syntactically valid source-profile interpretation ID and a prior local segment counter. The profile string supplies no authority; a caller's grouping does not prove a complete input file.

The pure core validates closed actual v2 shapes, exact original coordinates and local applied-row joins before interpreting product values. It produces one atomic book batch, trade insert or historical seed, whole instrument observation/deletion, opaque parent control or disconnect boundary. Exact integers and reduced rationals preserve native size and already scaled BTC quantities; clocks retain each original receive/native spelling and explicit unknowns. Fixed-profile mismatches and unqualified non-null minNotional reject their complete carrier. Book zero quantities, residual order lots, repeated source IDs and legal gaps in applied rows remain observations.

`ActualCarrierResult` contains immutable canonical LF **draft** records and local carrier/atom links, or one atomic typed rejection with no draft records. Drafts use the distinct `tickwitness.internal.actual-carrier-draft.v1` format. They contain payload, original source/parent references and clocks; they are not qualified ProductObservation envelopes. Local links use `tickwitness.internal.actual-carrier-link.v1` and local draft indices, rather than final observation IDs or full crosswalk identities. Carrier accounting preserves the parent row range without copying its non-applied rows.

Structural/schema/join failures raise a closed safe exception. Representation rejection identifies the first causal original row in source order and the frozen field order; every sibling is rejected together. Invalid timestamp cannot fall back to a valid transactTime. Parent-only controls are untimed; a disconnect produces one invalidation boundary and increments the supplied local segment counter once. No control is added merely because a source-backed carrier has non-applied rows.

The application layer continues to own any future authority, input ports, full-file integrity and publication. This slice adds no CLI, SDK, Agent/MCP tool, plugin registration, worker, filesystem adapter or actual-input admission. It does not alter the synthetic mapper or reopen the completed sealed DTO audit.

## Work and acceptance

1. Freeze the internal ABI and claim boundary before source authoring; retain the accepted semantic contract byte for byte.
2. Implement strict actual-schema parsing, original-line hashes, local topology/join checks, six payload drafts and immutable local links. Keep source grammar failures separate from atomic representation rejections.
3. Add independently authored literal positive, negative and unknown oracles: four event variants and six payload kinds; multirow partial/gaps/repeated IDs; units, calendar/int64/rational bounds; absent/null/delete rules; mixed or bad final sibling; malformed framing/unknown namespaces; safe errors and mutation resistance.
4. Run necessary quality/support/package validation remotely against this candidate's own source. Add a source-outside installed-wheel check for the internal core. Derive actual test counts and skip reasons from those logs. No previous main or PR result qualifies this implementation, and successful tasks for a given source are not manually rerun.

Input/output representation bounds follow the accepted contract: source records2MiB, event input8MiB/10000 records, parent input16MiB/100000 records, draft/link aggregates16MiB each and per-record2MiB, depth16 and product rationals256 bits. These are bounded value representations, not a runtime isolation or resource allowance. Oversized atomic output rejects; it is never split into a partial snapshot.

## Forecast and later work

This is a bounded implementation selection within the existing plan; the original budget is not reset. Forward-window/research authorization and case/report work remains deferred and needs a later explicit re-estimation. This local core does not close the R2 parent or release gate A.

Whole-input traversal/EOF/immutability, qualified mapper and producer identities, complete crosswalk/observation envelopes, independently approved rights/custody/purpose, effective resource and return limits, immutable commit/read-only ACK, state/replay and the first real case remain later work. Such an operation must pass the accepted contract's prospective gate before payload access. Models remain paused, M1 closed and external human verification PENDING. AWS stays stopped by default; this slice uses remote CI and needs no instance start.
