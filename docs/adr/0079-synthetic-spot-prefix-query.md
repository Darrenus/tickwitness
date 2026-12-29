# ADR0079: carrier-scoped synthetic book state and receive-UTC proxy query

Date:2026-12-28 UTC. Status: prospective freeze for [#162](https://github.com/Darrenus/tickwitness/issues/162), before implementation and exact remote readback. See [contract](../contracts/synthetic-spot-prefix-query-v1.md) and [plan](../planning/synthetic-spot-prefix-query-2026-12-28.md).

## Context

The accepted mapping slice derives six synthetic observation variants and independently verifies their original source/crosswalk correspondence. Complete mapping is not a state timeline. Rejected carriers may emit no observations, controls have unknown scope/time, source UTC is an uncalibrated proxy, and neither per-row quantities nor native IDs define an executable order book. The product parent requires UTC ceiling plus carrier prefix, including the equal-UTC boundary.

The original R2-02 allocation was10h for forward windows/research authorization, not a prefix-query implementation reserve. This slice therefore explicitly transfers6h from that uncommitted scope into R2-01f. R2-01 becomes28h revised allocation, with22h accepted and6h selected;02 retains4h and03 retains2h. The original02 six-hour business scope is deferred; the earlier03 report six-hour deferral remains. No parent business story is Done and no198h/90h increase or measured-effort claim follows.

## Decision

Implement one pure carrier-atomic level-ID reducer and bounded synthetic query. Keep the old mapping namespace/profile unchanged and use its independent four-input verifier once. The immutable request-only app checks shared cutoff grammar, maps once and invokes the core once. Use exact carrier-count cursor and signed-int64 vendor receive ceiling; never substitute two equal vendor timestamps or native event time.

A locatable selected receive past the ceiling is an input conflict before model evaluation. Rejected/untimed/opaque/regressing carriers cause sticky uncertainty, including when a book partial and control share the carrier. Later partials can recover only soft book-transition invalidation, never this temporal/integrity uncertainty. Query output never presents a stale snapshot as an available one.

Waiting for a bootstrap preserves its prior UNINITIALIZED/INVALIDATED state; it is not another soft invalidation. Soft book invalidation does not erase a last instrument observation. Digests use boolean sticky and null levels/snapshot for nonREADY state; the explicitly empty READY map remains []. DataReady, product_spot_ready and executable stay false.

Store exact signed prices and nonnegative quantities by single level ID, without order filters, same-price aggregation or implicit quantity-zero deletion. Partial replaces atomically; insert is new-only; update/delete require existing side, with delete also requiring current-price equality. Last instrument output is the entire original observation with a separate tombstone predicate; effective/asof remain unknown, without field merging or altered delete payload.

Core identity binds only selected prefix/cutoffs/model operations/state. A full-input receipt separately binds all four original bytes. Valid complete-carrier suffix appends may change that outer fingerprint while preserving the fixed-prefix projection. Validate the entire bundle even for P0. Bound output to1MiB without hidden truncation, and summarize each transition instead of copying each full state.

## Consequences

The delivered code answers a useful exact synthetic state/query question, with explicit INVALIDATED/NOT_EVALUABLE/EMPTY results. It cannot authenticate source, reconstruct lost control time, certify actual historical PIT, supply effective rules, trade, admit research, enable M1 or justify a release. No native worker/store/ledger/Agent/source request is added.

A new independent state verifier is outside this6h slice. Correctness is checked through literal independent expected maps and remote installed-wheel/state/cutoff oracles; same-core recomputation is labelled honestly. Existing SDK/workflow/job/resource budgets stay unchanged. Actual effort remains UNMEASURED.
