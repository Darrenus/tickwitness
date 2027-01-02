# Rolling addendum: R3-A01 provided-bytes topology and grouping

Date:2026-12-31 UTC. Status: **SELECTED IMPLEMENTATION SCOPE; implementation and source-bound remote qualification pending**. Execution:[#169](https://github.com/Darrenus/tickwitness/issues/169). Entry:[PR168](https://github.com/Darrenus/tickwitness/pull/168) was accepted and merged at source/main `4ed00836edc49cc4fd1cf0b24751deb9a468c9b7`, tree `414edfb63c5f00fdadcdbada1495efc7e10c955c`. Its own main evidence remains separate from its earlier PR qualification. This addendum refines the [six-round plan](real-workflow-release-replan-2026-12-15.md) after the [internal carrier core](actual-carrier-core-2026-12-30.md); the [actual mapping semantic contract](../contracts/actual-spot-source-mapping-v1.md) and its pinned machine declaration stay unchanged.

## Explicit rolling capacity replacement

R2's original34h forecast is fully allocated to accepted engineering through168. That does not close its business parent, restore R2-02/03 capacity or complete the real-case gate A. Actual engineering effort remains UNMEASURED.

This next8h foundation slice is scheduled in the unselected R3 forecast round. R3-A01 is also referenced as the R2-01i technical follow-up; that reference is not an additional R2 allocation or a second8h charge. It depends on168's internal core/schema boundary, not on declaring gate A complete. The original tool integration's gate-A dependency remains.

| Allocation | After this prospective replacement |
| --- | --- |
| R2 |34h accepted forecast;0h uncommitted; original forward-window/research and case/report work remain deferred |
| R3-A01 grouping kernel |8h selected; includes necessary qualification and evidence once |
| Original R3 permission/session/typed plan |10h unselected, unchanged |
| Original R3 MCP/tool bridge14h |8h broad execution, Job cancellation and feature-tool bridges explicitly DEFERRED_REQUIRES_LATER_REESTIMATION; residual6h unselected read-only sealed-data inspection and evidence/report verification |
| Original R3 determinism/refusal/redaction/injection controls |8h unselected, unchanged |
| R3 total |32h=8h grouping+6h read-only MCP+10h permissions/plan+8h controls; below the35h specialist round maximum |
| Overall forecast |198h specialist+90h routine quality unchanged; no restored old capacity or repeated qualification charge |

The deferred8h is removed from the current promise; it is not hidden in residual6h or already funded elsewhere. Restoring it requires a later explicit equal re-estimation and selection. Revised R3 cannot be called the original complete MCP tool set, a research Agent or gate B. Residual work remains a forecast requiring its own Ready conditions and selection. No S15/S16/S17 hours, spent research slots, model allowance, SDK limits or old AWS clocks are borrowed.

Eight-hour forecast: refinement/ABI/capacity/oracles1h; bounded framing and shared schema1h; global topology/grouping2h; exact joins and immutable results0.75h; independent literal oracles1.25h; necessary remote quality/support/installed validation, fixes, custody and review2h. This is not measured effort or a completion guarantee. If the bounded implementation or qualification cannot fit, preserve the candidate/failed evidence and explicitly move equal future scope before expansion; do not weaken negative acceptance or add to198/90 silently.

## Useful internal deliverable

Observation-evidence owns `domain/data_evidence/actual_spot_input_grouping.py`. `group_actual_inputs(events_raw: bytes, parents_raw: bytes)` will consume two complete immutable byte values and return frozen carrier groups containing the existing immutable DtoLine records, with each role's original zero-based global ordinals and exact LF bytes. Groups follow parent-line order and retain every original parent row, including non-applied rows. There are no qualified observations, mapping drafts, crosswalk identities, manifest or COMPLETE/accepted status.

“Complete provided bytes” means every byte supplied to the function was considered; it cannot establish that a real file's prefix/suffix was supplied, filesystem EOF/immutability, raw hash correctness, source truth, custody or permission. Both empty values yield zero groups. Parent-only groups are legal. Source events without their required parent carrier/row refuse. A malformed final record, later topology conflict or missing join yields no partial result.

The existing actual-v2 event/parent schema parsers are reused inside the same bounded context; the168 mapper's interface and behavior remain unchanged. First enforce existing input representation caps and parse all source events followed by all parents. Only after complete schema success validate global carrier identities, parent line/row topology, source carrier/row order, then every source/applied-parent join. Reuse safe closed INVALID_CONTEXT, SOURCE_LIMIT, SOURCE_SCHEMA_FAILURE, SOURCE_TOPOLOGY_FAILURE and SOURCE_JOIN_FAILURE errors without echoing source content.

The original six-field tuple is authoritative: one raw basename has one declared raw hash, and each `(raw_path,line_number)` or `(raw_path,byte_offset)` identifies one identical tuple. Parent carriers have one line and contiguous rows starting0, without reappearance; source carrier order follows parent order and row indices strictly increase. Every applied row joins one event, every non-applied row zero, and applied rows require a parsed line. No sorting, deduplication, renumbering, increasing/contiguous raw offsets or line numbers, inferred raw range continuity or raw reopening is introduced. Legal gaps remain observations.

This kernel performs topology/grouping only. It does not call `map_actual_carrier` or interpret product representation: schema-valid mixed families/actions, calendar/value/rule cases requiring later representation rejection remain grouped. Native-quantity scale consistency, positive product price/trade quantity, same-carrier receive-time equality, fixed-rule qualification and non-null minNotional policy stay in their existing later mapping boundary.

Original representation caps remain: source8MiB/10000 records, parents16MiB/100000 records, each LF record2MiB and source JSON depth16. They are not effective CPU/wall/RAM/process/isolation grants. The100000-parent count ceiling need not be reachable with valid closed-schema records inside16MiB; qualification reports reachable evidence honestly.

## Independent acceptance and boundaries

1. Independently authored literal actual-schema bytes and expected byte/ordinal groups cover all event/parent variants, empty/parent-only values, multiple carriers and legal row gaps, original-coordinate identity, no-reappearance/source order, exact applied/non-applied joins, global ordinals and immutable results.
2. Final-tail/schema failures, conflicting path/hash/coordinates, row-before-line/duplicate/gap/order, source reappearance, missing or forbidden joins, limits and cross-failure priority prove atomic refusal. Expected results do not call the grouping function, mapper or shared parser as an oracle. Tests also demonstrate that representation-only failures are outside grouping.
3. Integrate the installed-wheel grouping oracle in the existing fourth isolated child. Retain168's mapper probe and original CLI stdout oracle; keep exactly4 direct commands and the same120s shared clock/cleanup, without another child, install or clock.
4. Observe the candidate's own necessary remote quality/support/package results and skips, retain complete private source-bound evidence and preserve failed attempts. Original preview900s, SDK32/shared180 and all other existing limits remain. Successful jobs of a given source are not manually rerun; old green evidence does not qualify a new source.

No sealed DTO/raw/key access, reacquisition, conversion/audit rerun, file adapter, actual mapping admission, authority/rights/effective-resource policy, app/CLI/SDK/MCP/Agent/plugin/worker registration, immutable commit/read-only ACK, state/replay/native CASH execution or first real case is selected. A later actual operation must independently close its prospective gates before payload access. Models remain PAUSED, M1 DISABLED, external human verification PENDING and DataReady false; no release or adoption claim follows. Sensitive evidence stays private. All project execution remains remote. AWS stays stopped by default; this pure slice needs no instance start.
