# Actual spot source mapping: contract-only development plan

Date: 2026-12-29 UTC. This plan selects a declaration boundary only. It provides no parser, service, command, installed example, worker, source-processing admission or actual result. The [contract](../contracts/actual-spot-source-mapping-v1.md), [machine declaration](../../research/contracts/actual-spot-source-mapping-v1.json) and [ADR0080](../adr/0080-actual-spot-source-mapping-contract.md) define its technical scope.

## Deliverables and order

1. Close the exact source schema/field shapes and six parent payload models. Define four-event-variant mapping, field precedence, strict JSON/UTC/rational grammar and qualified mapper/producer identity. Do not use synthetic namespaces for actual input.
2. Close whole-carrier atomicity and source/applied-parent joins. Define source-atom and carrier crosswalk entries, original line hashes/ordinals, complete original parent-artifact retention, control accounting and deterministic full/occurrence IDs.
3. Close refusal order, typed exclusions and completion semantics. A whole-source failure cannot become a complete prefix artifact; one carrier's representation failure rejects its siblings. Complete accounting with rejections is diagnostic, not an accepted observation bundle. Unknown state/time/rules are never replaced by a later summary or metadata record.
4. Review consistency across the four files, publish the selected declaration and read back its exact bytes. The machine SHA-256 is externally pinned by the Markdown contract without a self-hash. No implementation precedes that boundary.
5. Run the existing necessary remote documentation checks and retain source-bound results. Review acceptance as a contract-only change. Do not invent executable tests for text or advertise old tests as implementation qualification.

## Declared mapping boundary

The technical contract covers books, insert trades, historical trade seeds, instrument observations/deletion, opaque parent controls and disconnect boundaries. It preserves original carrier/row occurrences and exact native-vs-receive time provenance. Fixed parent-unit compatibility checks do not establish a historical rule timeline. Non-null minNotional without qualified source denomination and alternative fixed-unit profiles refuse explicitly; they are not unresolved parser defaults.

The complete original disposition artifact is retained and fully accounted. Applied rows join source atoms exactly once; non-applied rows have no source event. Carrier crosswalks bind exact contiguous row ranges without duplicating all non-target rows. Product-record counts remain distinct from atom and control counts. Record limits reject an oversized atomic carrier rather than splitting a snapshot.

The mapper performs no book-state reduction, prefix query, replay, fill/CASH audit or research execution. No future SDK or tool capability is registered here. The qualified observation envelope and the synthetic/legacy formats remain separate; no alias, permissive extra field or environment override promotes one to another.

## Before any later actual operation

A future selected implementation must first bind an independently approved source-profile descriptor, exact complete input members and parent manifest, custody closure, purpose/exposure/rights, contract identities and qualified mapper/producer semantic hashes. Those private bindings are not supplied by public declaration or caller-provided digests. Missing/expired evidence or a changed binding is a typed NOT_READY/refusal before payload access.

The product representation maxima do not define runtime allowance. Freeze concrete effective wall/CPU/RAM/process/FD/file/scratch/input/output/return limits, one unrestarted clock, execution-mode qualification, private transport, owned cancellation/cleanup, failure evidence and immutable commit/read-only ACK semantics. New limits or unknown implementation behavior require explicit review; a completed earlier admission does not reopen. No arbitrary path, URL, shell or raw reinterpretation is permitted by a packet reference.

## Prospective implementation qualification matrix

| Family | Required independent remote evidence when implementation is separately selected |
| --- | --- |
| Schema and admission | Every variant, unknown/missing field/version, invalid type, synthetic/legacy substitution, missing authority/binding/limits; prove refusal precedes source reads and launch. |
| Exact values and clocks | Decimal/rational boundaries, already scaled quantities, residuals, zero book observations, nonpositive trades/prices, calendar/int64 and lexeme/ns mismatch, native timestamp/transactTime precedence and unknown receive/control time. |
| Atomic carriers and joins | Multirow partial/insert/update/delete, mixed family/action, one bad sibling, legal row gaps, repeated content/IDs, bad coordinate/join order and malformed final tail; no sorting, partial snapshot or deduplication repair. |
| Rules and controls | Whole instrument observation/deletion without carry-forward, missing/null fields, fixed-profile mismatch, excluded source-rule denomination, parsed-zero-event/opaque/disconnect parent carriers and unknown state effect. |
| Crosswalk and identity | Complete source/parent/control equations, original LF-line hashes, within-file references, full-input identity and unchanged-prefix occurrence IDs, complete-carrier suffix behavior and tampering after recomputed IDs. |
| Completion and failure | Representation/output limits, timeout/cancel/startup/I/O/cleanup/return uncertainty, known prefix with unknown tail, diagnostic-only rejected results and no partial-as-complete commit. |
| Packaging and recovery | Same immutable application semantics through any later explicitly selected interface; installed source-outside tests, source-bound private return/custody and identical committed identity returning read-only ACK without reprocessing. |

Expected observations and receipts must be literal or independently derived; calling the same mapper twice is not an independent oracle. Actual-source execution, compatibility, performance and custody outcomes must be observed after their own prospective admission, not supplied by expected counts or a declaration. This contract-only acceptance cannot claim that later work is complete.
