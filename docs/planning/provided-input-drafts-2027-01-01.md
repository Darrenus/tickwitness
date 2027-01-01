# Rolling addendum: R3-A02 whole supplied-input draft orchestration

Date: 2027-01-01 UTC. Status: **SELECTED IMPLEMENTATION SCOPE; source-bound remote qualification and owner acceptance pending**. Execution: [issue171](https://github.com/Darrenus/tickwitness/issues/171). Owner accepted [PR170](https://github.com/Darrenus/tickwitness/pull/170); Darrenus merged it by normal fast-forward at 04:07:03 UTC, source/main `67b0e9d84a6ac92750ad77b3c8869e2f3fb78783`, tree `6b12e874e8749030b4a2cb9f975eb203edd4e089`. Its own main qualification is separate from PR qualification. This addendum refines the [A01 selection](provided-bytes-topology-2026-12-31.md) and [six-round forecast](real-workflow-release-replan-2026-12-15.md), with decision [ADR0083](../adr/0083-whole-supplied-input-draft-orchestration.md).

## Goal and capacity

A maintainer can turn both complete supplied DTO byte values into aligned internal per-carrier draft results through one bounded function, without manually chaining grouping, segment counters and aggregate output accounting. This is a separate foundation slice while the original real-case gate A is unfinished; it does not make the original dependent tool/Agent stories Ready.

| Allocation | After this explicit replacement |
| --- | --- |
| R2 |34h accepted engineering forecast;0h uncommitted; business gate A remains incomplete |
| R3-A01 grouping |8h accepted forecast after owner acceptance of170 |
| R3-A02 input draft orchestration |4h selected, including necessary qualification, fixes, custody and review once |
| Remaining session/permissions/typed plan |6h unselected; does not promise the original10h scope |
| Read-only MCP |6h unselected, unchanged |
| Determinism/refusal/redaction/injection controls |8h unselected, unchanged |
| R3 total |32h=8accepted+4selected+20unselected |
| Overall forecast |198h specialist+90h routine quality, unchanged; actual effort UNMEASURED |

The donor is four hours of previously unselected advanced multi-step plan editing/versioning and persisted session lifecycle work from the original ten-hour session/typed-plan forecast. That work is **DEFERRED_REQUIRES_LATER_REESTIMATION**; restoring it requires an explicit equal reprioritization. Existing permission/security controls are not reduced. The eight hours of MCP execution, Job cancellation and feature bridges already deferred by A01 are not reused as another donor. No S15/S16/S17 capacity, spent research slots, model allowance or old AWS clocks are borrowed or refunded.

The four-hour forecast covers refinement/ABI0.5h, orchestration0.75h, independent literal integration oracles1h, installed-wheel integration0.25h and necessary remote validation/fixes/evidence/review1.5h. These are estimates, not measured effort or guaranteed completion. An overrun requires an explicit equal future-scope adjustment before expansion, never relaxed limits or omitted negative acceptance.

## Frozen internal boundary

Module: `domain/data_evidence/actual_spot_input_mapping.py`.

```python
map_actual_inputs(
    events_raw: bytes,
    parents_raw: bytes,
    *,
    source_profile_semantics_id: str,
    segment_before: int = 0,
) -> ActualInputMapping
```

`ActualInputMapping` is a frozen, slotted container with exactly these fields:

| Field | Meaning |
| --- | --- |
| `grouping: ActualInputGrouping` | The accepted grouping kernel's original groups and role-global DTO coordinates |
| `carrier_results: tuple[ActualCarrierResult, ...]` | Exactly one unchanged local mapper result per parent carrier, in matching order |
| `next_segment: int` | Final carried segment, or the validated initial segment for empty input |

Its constructor enforces exact grouping/result/tuple types, matching lengths and a non-bool nonnegative signed-int64 segment. Direct construction is not a validation credential. The public entry point always consumes the two original immutable byte values; it cannot substitute a caller-created grouping object for validation.

### Ordering and atomicity

1. Validate the existing exact ASCII profile identifier grammar and exact non-bool integer segment range, including when both byte values are empty.
2. Run `group_actual_inputs` over both complete supplied byte values. Preserve its representation checks, complete event-then-parent parsing and global topology/join failure priority. A malformed tail calls no mapper.
3. Only after grouping succeeds, call the unchanged `map_actual_carrier` for each group in parent order, with its original `DtoLine` bytes/ordinals and the currently carried segment.
4. Keep every returned result, including `REJECTED_CARRIER`; continue subsequent carriers. Carry precisely `result.next_segment`, without an independent increment or inferred exchange session.
5. Count all draft bytes cumulatively, and separately count every `carrier_link` and `atom_links` byte cumulatively. Either total exceeding its original16MiB limit raises the existing closed `SOURCE_LIMIT` and returns no partial object. An existing mapper structural exception/counter overflow has the same atomic return behavior.
6. Return the frozen grouping, aligned result tuple and final segment. Empty streams produce zero groups/results, not proof that a physical file or source is empty.

The result keeps each carrier's draft indices local. It does not flatten results, rebase links, serialize a global crosswalk or mint qualified IDs. Representation-rejected carriers retain their exact existing safe reason and local diagnostic links; they do not erase later carriers' evidence or become accepted observations.

### Unchanged bounds

| Representation or qualification | Bound |
| --- | --- |
| Source bytes / records |8MiB /10,000 |
| Parent bytes / records |16MiB /100,000 |
| One LF record / source JSON depth |2MiB /16 |
| Complete supplied-call draft bytes |16MiB |
| Complete supplied-call carrier/atom link bytes |16MiB, including rejection links |
| Installed-wheel probe |Existing4 direct commands / shared120s |
| Package preview |Existing900s |
| SDK qualification |Existing32 children / shared180s |

These representation limits do not grant CPU, wall-clock, RAM, process, network, scratch or isolation policy. The parent count ceiling need not be reachable with valid closed-schema rows inside the byte bound; report actual qualification evidence honestly.

## Independent qualification

- Author literal expected groups, byte-preserving references and per-carrier draft/link results independently of the new function, existing mapper and shared parser. Cover multiple source families, parent-only carriers, legal row gaps, rejected carriers followed by valid carriers and segment carry across disconnects.
- Prove whole-schema/topology/join validation precedes every mapper call; a good prefix does not hide a malformed final record. Cover empty input with valid and invalid profile/segment context, exact types, immutable output and no acceptance credential from direct construction.
- Check cumulative draft and link limits independently, their exact-boundary success, rejected-link accounting and atomic failure. Preserve existing per-record/per-carrier limits and reasons.
- Extend only the existing fourth installed-wheel child with a small independent multi-carrier/disconnect oracle. Keep all earlier oracles, four direct commands and the original shared120s clock/cleanup.
- Run the candidate's own remote quality, support matrix, installed-wheel and package preview. Preserve complete source/checkout-bound logs, artifacts and failures. Do not manually rerun a successful job for the same source or use an older source's green result as the new candidate's qualification.

No actual DTO/raw/key access, reacquisition, conversion/audit rerun, file adapter, source admission, effective resource policy, manifest/`COMPLETE`/commit/ACK, app/CLI/SDK/MCP/Agent/worker registration, state/replay/CASH execution or first real case is selected. Original semantic-contract files, carrier mapper and grouping kernel stay unchanged. Models remain PAUSED, M1 DISABLED, external human verification PENDING and DataReady false. Sensitive evidence remains private; project execution stays remote. This pure slice requires no AWS start or release action.
