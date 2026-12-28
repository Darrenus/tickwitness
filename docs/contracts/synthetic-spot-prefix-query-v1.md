# Synthetic spot prefix query v1

2026-12-28 UTC; [#162](https://github.com/Darrenus/tickwitness/issues/162). The [machine profile](../../research/contracts/synthetic-spot-prefix-query-v1.json), [ADR0079](../adr/0079-synthetic-spot-prefix-query.md) and [selected plan](../planning/synthetic-spot-prefix-query-2026-12-28.md) freeze before implementation and receive exact remote byte readback. Its SHA256 binds its exact UTF8 bytes including final LF, externally pinned without a self-hash cycle.

This delivers a real pure level-ID state reducer and a bounded query over the original synthetic mapping fixture. It does not deliver actual source adaptation, true historical PIT, a replay worker, research permission or an Agent. The prior mapping profile `3dc298dd5601d47bee21f48b2eb21e0a6d0240d0a44b34b23e8b00b1a36aeb31` and product-parent `00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61` keep their original meanings and namespaces. Existing manifests are never changed to claim that their mapper performed state reconstruction.

## Input, API and precedence

The input remains the old closed `tickwitness.synthetic-spot-source-mapping.v1` request. It contains bounded original synthetic source/parent strings, not arbitrary source paths or actual-source bytes. Core input is the original request plus the three exact derived artifact bytes. The old independent four-input verifier runs once and validates the complete bundle, including its full carrier inventory and rejected occurrences. A caller cannot supply trusted Row/state/manifest flags.

- Domain: `tickwitness.domain.data_evidence.spot_prefix_query.query_synthetic_spot_prefix(request, observations, crosswalk, manifest, *, carrier_prefix:int, utc_ceiling_ns:int) -> Row`.
- Shared pure grammar: `validate_synthetic_spot_cutoffs(*, carrier_prefix:int, utc_ceiling_ns:int) -> None`.
- Application: `tickwitness.application.spot_prefix_query.query_synthetic_spot(request:bytes, *, carrier_prefix:int, utc_ceiling_ns:int) -> SpotPrefixQueryInspection`. It checks shared grammar first, derives the old mapping once and calls the core once; it does not separately call the old verifier again. Old mapper errors become sanitized `INVALID_MAPPING_BUNDLE`.
- Immutable inspection exposes canonical_bytes, its exact SHA inspection_id, document deep copy, projection_id and projection_document deep copy. `projection_document` is a deep copy of the entire core document including projection_id/projection/gates, not just its projection child; `document` is the entire receipt. It accepts source request/cutoffs only, not caller report bytes.
- CLI: `query-synthetic-spot fixture.json --input-root ROOT --carrier-prefix N --utc-ceiling-ns NS`. It uses existing safe_input; no store, worker, network, ledger or second source path.

Refusal precedence is fixed: exact cutoff grammar → complete four-input verification → relative prefix bound → every locatable selected receive compared with the UTC ceiling → full selected carrier fold → output cap. P must be exact int, not bool; its relative range is checked after verification. UTC must be exact signed-int64 int, not bool. Closed error codes are `INVALID_CUTOFF_TYPE`, `UTC_RANGE`, `INVALID_MAPPING_BUNDLE`, `PREFIX_OUT_OF_RANGE`, `CUTOFF_CONFLICT`, `OUTPUT_LIMIT`. `SpotPrefixQueryValidationError` exposes fixed code/field_pointer and ASCII `CODE at pointer`, without source values.

Typed failures use `invalid_spot_prefix_query`; path failures retain existing `unsafe_input`. Both exit2 with empty stdout. A complete EMPTY or NOT_EVALUABLE evaluation exits0 with the canonical receipt. Canonical JSON uses sort_keys, compact separators, ensure_ascii=True, UTF8 and no final LF. New payload/cutoff/path diagnostics are bounded to2048bytes; inherited argparse help/usage is not redefined by that bound.

## The two cutoffs

`carrier_prefix=P` is the count of **complete** ordered carrier_inventory entries `[0,P)`, including parent-only, zero-observation and rejected carriers. It is not an observation count, native sequence, timestamp or available-prefix guess. Bound0<=P<=N<=256 is explicit; no clamp. `utc_ceiling_ns=T` is the vendor-receive proxy UTC ceiling, output as a canonical decimal string. It is not a second exchange clock or actual historical platform availability.

P0 still verifies the entire bundle of four byte inputs, then returns EMPTY with book and instrument fields null and all selected counts zero. It does not bypass malformed-tail validation or expose carrier-tail facts. For selected atoms, bounded old typed source parsing/exact UTC helpers may locate receive time even when the carrier was product-rejected. Every independently valid receive>T first raises CUTOFF_CONFLICT, including after an earlier UNKNOWN or inside a rejected group. Invalid/unlocatable time is not guessed. No representative timestamp is selected from a disagreeing carrier.

Known receive<=T is inclusive, but an equal-time carrier after P remains outside the query. Do not skip a future-time carrier and replay a later earlier-time record, reorder the stream, use native timestamp/transactTime as cutoff, clamp event>receive or copy neighboring time into an opaque control.

## Carrier-atomic model and conservative barriers

Drive the reducer from the full verified carrier inventory, joining exact linked observations/crosswalk. A rejected carrier can have no observation and must still be visited. Assess the whole carrier before committing anything: a partial book plus an opaque control in the same carrier is damaged atomically, with no intermediate available book.

Sticky causes are any selected rejected carrier, unknown receive, receive regression, opaque source_control and untimed segment_boundary. All parent-only missing times stay unknown. A valid nonrejected carrier receive strictly below the last known valid carrier receive is a regression; equality is allowed. An unknown carrier does not erase the prior known receive. A conflicting cutoff remains the higher-priority input refusal, even if another sticky cause appeared earlier.

Once sticky, book/snapshot and the last instrument observation are cleared; book and both instrument fields remain null throughout this query. Later clean snapshots do not wash temporal/integrity uncertainty. Continue accounting all selected carriers, marking subsequent state mutations SUPPRESSED_STICKY. This is intentionally conservative; no source control scope, reset meaning or effective time is reconstructed.

The declared book is one fixed instrument's `level_id -> level` map. IDs are global within it, never `(side,id)`, order IDs or prices. Rows retain signed exact prices and quantity>=0; zero quantity stays an explicit value, never an implicit delete. Tick/lot residuals, half-USDT notional and negative/zero observations are not filtered to obtain order eligibility. Same-price distinct IDs are not aggregated. No BBO, spread, matching, fill, cash or market-validity claim is made.

| Action | Whole-carrier model transition |
| --- | --- |
| partial | Validate unique IDs, then replace the entire map once. A legal complete partial may recover nonsticky UNINITIALIZED/INVALIDATED state. |
| insert | Requires READY and every ID absent. Insert exact side/price/quantity records. |
| update | Requires READY, every ID present and same side. Replace full price/quantity exactly under this new synthetic convention. |
| delete | Requires READY, every ID present, same side and exact current price. Explicit action removes the level; recorded quantity is not a fill or zero instruction. |

A same-batch duplicate ID is invalid even if content agrees. Soft priority is duplicate ID → bootstrap required → insert-existing → missing level → side mismatch → delete-price mismatch, then lowest payload row index. A genuine soft-invalid batch has no partial row mutation and leaves the book INVALIDATED/cleared with no old snapshot presented as valid, without clearing the last instrument observation. BOOTSTRAP_REQUIRED belongs to waiting: it preserves its existing UNINITIALIZED or INVALIDATED status and does not count as another soft invalidation. A later clean partial may recover this soft state only when no sticky barrier exists. Nonpartial input without a bootstrap does not invent one. Explicit deletion of the last known level yields a known model `[]`, which differs from null/uninitialized.

Transition digests use exact boolean sticky; levels and snapshot_observation_id are null whenever status is not READY. A READY map explicitly emptied by deletes uses [], with its retained snapshot anchor. Only the final state is materialized. Final levels sort by numeric level_id and retain last_observation_id/last_payload_row_index. Every selected carrier gets one summary containing before/after state digests, effect and reason codes; do not copy the entire book after every carrier.

## Instrument observations and other records

Keep only prefix's last **entire original verified instrument observation**. Whole-record replacement is not field carry-forward. Original rules, nulls, clocks, knowledge, source refs and payload are never modified. `observed_tombstone` is null iff no last record, otherwise precisely `source_action == delete`. Do not empty rules inside an original delete record, even if it contains values. There is no merged effective-rules view; effective/asof remain UNKNOWN. Sticky and P0 produce null for both fields. A soft book invalidation alone may still expose the last instrument observation as an observation only.

Trades and historical seeds are counted as nonstate observations. They do not change L2 quantities or represent fills; depth and trades are not subtracted twice. Recorded duplicate/conflict flags are not dedup instructions.

## Closed core, receipt and identities

The machine profile gives all closed fields/types. The core contains only fixed identities, case/source role, `projection_id`, `projection` and fixed gates. Projection holds cutoff, selected-prefix commitment, complete bounded decision, book status/state, last instrument/tombstone, selected accounting, per-carrier summaries and bounded findings. It contains no full-input SHA, global carrier count, wall timestamp or tail rejection total.

`prefix_identity_sha256` binds selected complete carrier origins, parent refs, rejection flags, exact linked observations and crosswalk records under a versioned domain separator. `projection_id` hashes the entire canonical core excluding its own ID under a separate domain separator. These cannot be implemented as ordinal-only/native-sequence credentials.

The application receipt adds the four original full-input `{bytes,sha256}` fingerprints and the exact core. With unchanged P/T and an unchanged complete-carrier prefix, appending **valid new complete carriers** preserves core/projection_id, while full-input fingerprints and inspection_id may change. Extending a selected carrier, changing case scope or appending malformed input is not that invariant. There is no claim that an arbitrary damaged suffix remains accepted.

Decisions are EMPTY, MODEL_AVAILABLE or NOT_EVALUABLE. MODEL_AVAILABLE means only this declared synthetic prefix map is READY without sticky causes; it is not real historical PIT. Book status is EMPTY/UNINITIALIZED/READY/INVALIDATED/UNKNOWN; book is null unless READY. Findings retain total/truncated and at most32 coded items, while all P carriers remain scanned. Output cap is1MiB for canonical core and for the entire outer receipt; overflow is whole OUTPUT_LIMIT, never truncating the state or stdout.

Old caps stay request256KiB, embedded streams192KiB, atoms256, parent dispositions1024, carriers256, rows256/carrier, depth16, exact Rational256bits/intermediate1024bits and three artifact bytes combined1MiB. No extra capacity is introduced to fit actual data.

## Validation and status

Use literal independent expected maps/rules/cutoff outcomes and metamorphic properties. The old input verifier remains independent; this slice does **not** implement an independent state-result verifier. Any optional saved-result recomputation is explicitly same-core, not independent evidence.

Remote tests must cover full-batch replacement/rollback, repeated IDs, missing/side/price transitions, zero/signed fields, soft recovery, same-carrier control poisoning, empty-observation rejection inventory, sticky recovery refusal, all selected receive prepass, equal-time P boundary, P0, strict numeric types/range, preserved whole rule/tombstone, valid suffix invariance, tampered bundle refusal, immutable app/CLI bytes and real installed-wheel execution outside source. No new workflow/job/cap or local project execution is selected. Preserve genuine source/host failures and complete evidence; do not borrow old green results.

All actual-source/state-history/native/research/right/isolation/release gates stay unknown/closed as specified. ModelPAUSED, M1DISABLED, M2unsupported, external humanPENDING, DataReady=false, product_spot_ready=false, executable=false and ALPHA/HOLD/CURRENT132 remain; original budgets and AWS stopped-by-default policy are unchanged.
