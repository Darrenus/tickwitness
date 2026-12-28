# Product spot adaptation contract v1

Date2026-12-24 UTC. Execution issue [#152](https://github.com/Darrenus/tickwitness/issues/152). Normative companion: [machine-readable declaration](../../research/contracts/product-spot-adapter-v1.json), SHA256 **00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61**. Decision: [ADR0074](../adr/0074-versioned-product-spot-boundary.md). Capacity and acceptance: [selected preparation](../planning/product-spot-adapter-contract-2026-12-24.md).

Publish and exactly read back these four files before implementation. A published declaration is not a registered capability, an admitted run, product support or a result. Operational status is DECLARATION_ONLY_NOT_IMPLEMENTED. This slice creates **zero** conversion/native/research/model admissions, workers or replacement clocks. It performs no payload conversion, provider access, old-probe rerun or AWS start.

## 1. Scope, identity and incompatible legacy contracts

The first bounded subject is bitmex / spot / XBT_USDT / BTC / USDT, using only the already committed private source-v2 result. It is not XBTUSDT perpetual, EUR/USD, a futures contract or a renamed fixture. Source input identity is fixed in the declaration: actual50644958174, qualified public4ea547ac876cab369a95d28d4dfc30758329de1e, ten-minute vendor-receive window2026-07-01 00:00–00:10UTC, development/exposed, 6,807 source events SHA6bd2ffb03e7c7efde8a7631ee3d6e9960d389a4d0ed5a912f248764857f84cd5 and complete parent dispositions SHAa8b9992fc4377125fa16c9ff2089c2e1825bb6e578370b01dcd343ab3aab8c15. The declaration also pins sizes, metadata and original FAIL lineage.

No raw source is fetched or reinterpreted. Future selected implementation may read the committed derived DTO, parent dispositions and reports with their source/rights/integrity proof; this does not reopen their ended admission. The old v1 failure, v2 PASS, originals, limits, source roles and old CLOSED sets remain immutable.

The product observation format is **tickwitness.spot-observations.v1**, with its own manifest and crosswalk. Existing normalized-events-v1, read_accepted_events, old exact manifests, EUR/USD ReplaySpec, margin adapter semantic IDs and old oracles retain their meanings. They must reject the new format/market/spec; no silent alias, unknown-field acceptance, field injection or fallback. LocalDatasetStore sealing proves integrity, not cash semantics or DataReady.

The proposed cash semantic ID tickwitness.spot-cash-exact.v1 is RESERVED_UNQUALIFIED_NO_CAPABILITIES. Existing five trace capabilities do not prove cash settlement. The candidate binds existing locked nautilus-trader1.231.0 and the declaration pins uv.lock. No instrument is registered, native dependency changed or public SDK method added by this contract.

## 2. DDD responsibilities and distinct gates

| Boundary | Owns | Cannot grant |
| --- | --- | --- |
| Observation evidence / source anti-corruption layer | Versioned exact DTO, atomic source grouping, origin crosswalk, rule observations, source availability and unknowns | Historical order legality, native continuous sequence or measured latency |
| Replay / cash audit | New typed spot spec, exact BTC/USDT funding, reservation, fills, fees and account conservation | Data rights, research allowance or strategy profitability |
| Application services | Proposed InspectSpotObservations, StageSpotObservationImport and InspectSpotExecutionEligibility; future CLI/SDK/MCP call the same service | Model-directed shell, native execution from a read/inspect tool, or duplicate business rules |
| Job coordinator / worker envelope | Version, source and capability admission; original durable budget/reservation, commit fence, recovery | Empty-ledger re-creation, spent-slot refund, worker ledger/key authority |
| Protocol / evaluator / verifier | Explicit new semantic scopes, eligibility evidence and independently readable findings | Turning UNKNOWN/unsupported into a financial counterexample |
| Isolation / publication | Applicable host and product qualification, privacy and release gates | Enabling M1, hosted M2 or counting CI/AI as a human user |

Gates are independent and must be returned separately:

1. SourceIntegrity: existing scoped PASS reference only.
2. ProductObservation: NOT_IMPLEMENTED now. Structural import requires all origins/opaque controls accounted, exact types and supported version. State/UTC reconstruction is a separate scoped result and remains UNKNOWN/NOT_EVALUABLE where transition evidence is absent.
3. HistoricalExecutionEligibility: NOT_EVALUABLE for missing as-of rules/fees or incompatible clocks/representation; REFUSED for a known violation.
4. HypotheticalExecutionEligibility: separately named assumptions and purpose; NOT_ADMITTED now. Supplying0 fee never authenticates actual account fees.
5. ResearchAdmission: original coordinator and a compatible explicitly authorized semantic/protocol/budget are still required. Incompatible CASH cannot borrow old EUR/USD IDs, unused model calls or an empty Budget/ledger.
6. Product/isolation/release: DataReady/product spot/replay/protocol/M1 false, modelPAUSED, human0/0PENDING, ALPHA/HOLD.

UNKNOWN sequence or calibration can be retained by an explicitly qualified receive-order model; it cannot satisfy an adapter/claim requiring those missing facts. An unsupported legacy clock is a refusal, not permission to fabricate fields.

## 3. Closed typed observation envelope

A new envelope has exactly the declaration's closed_envelope_fields: format_id, contract_sha256, instrument, observation_id, kind, source_group, source_rows, parent_disposition_refs, clocks, sequence, knowledge and payload. Required fields cannot disappear; null is only permitted where explicitly unknown. The declaration freezes closed nested models and the proposed command field sets, including artifact references, cutoff, fee policy, funded money balances, fixed order, rule/scenario/protocol references and SpotReplaySpecV1. Their registration is NONE; no execute endpoint is added. All nested variants are closed and discriminated. Unknown fields, variants, versions, markets and type coercions refuse before state mutation or execution.

| Value | Required representation |
| --- | --- |
| instrument | Exact exchange/spot/symbol/base/quote identity; logical observation identity is separate from a not-yet-created native instrument ID |
| observation_id | Derivation-scoped canonical content identity; no fabricated exchange order/trade/sequence ID |
| source_group | raw_sha256/raw_path/byte_offset/byte_length/line_number/line_sha256 from the same original carrier |
| source_rows | Original row indices, source event ordinal/hash and a unique crosswalk into the pinned source file; no ordinal presented as a native sequence |
| exact number | Reduced rational with base10 integer-string numerator and positive denominator; zero canonical, each integer<=256bits. Preserve relevant original decimal lexemes; binary float and lossy decimal round trips prohibited |
| UTC time | Signed int64 nanosecond decimal string or null with explicit UNKNOWN; original lexeme/field provenance retained |
| payload | Exactly one book_batch/new_trade/historical_trade_seed/instrument_rule/source_control/segment_boundary variant |
| knowledge | Declared availability policy, source role/exposure, rule authority and query cutoff semantics; no implicit latest |

Book payload retains source action/level identity/side/price/base quantity and per-row native times. Instrument payload retains rule field/value, observation origin/time, known/unknown effective/as-of coverage and authority. Trade payload retains source ID scoped to its carrier/case and seed-vs-insert role. The declaration additionally freezes closed nested field/type tables for Instrument, CarrierOrigin, SourceRow, ParentRef, Clocks, NativeRowTime, Sequence, Knowledge and all six payload variants. All listed nested fields are required, no extras; null/empty is allowed only as stated. Event-backed variants have nonempty source_rows and parent references. Parent-only control/boundary variants have source_rows=[] and nonempty parent references; their opaque payload/time is never invented. Payload source_row_index matches the original source_rows[].row_index, not the filtered-array position. Every contract_sha256 binds the exact bytes of this machine-readable declaration including final LF, not the Markdown or reserialized JSON. Kind must equal payload.variant. This is a type contract; no new decoder currently exists.

### Atomic source mapping and accounting

Group source events by the original physical message, preserving carrier and row order. The derived stream must not be sorted to repair history. A complete orderBookL2 partial is **one atomic snapshot**, even when source-v2 emits one event per level. Repeatedly clearing a book per partial row is forbidden. Updates/deletes validate and commit the whole group; native level IDs are not orders, sequence numbers or an ID-price formula.

The group is committed only after every selected row is valid. Varying per-row native timestamps stay per row; no invented min/max batch exchange time. Keep observed zero amounts, overlaps and resnapshots with their validity scope. If a native target cannot express them under its qualified policy, refuse that target; do not silently sanitize the observations to satisfy old preflight.

Every one of the6,807 source atoms has exactly one crosswalk class: mapped book batch, mapped new trade, retained instrument rule, retained historical trade seed or rejected-with-reason. Aggregation is many source rows to one product record, so product record count is a separate measure. Mapped atoms + retained controls/seeds + explicit rejections =6,807 unique atoms, with no overlap. A complete ProductObservation PASS has no rejected or unexamined tail.

The parent36,686 dispositions still account for5,232 physical lines and31,454 rows including24,647 non-target rows. Reference their pinned complete artifact rather than recreating those rows. Preserve source-control and disconnect/segment-boundary lineage from the already committed parent dispositions. Additional derived boundary/control records have separate counts, not invented source events. A known disconnect invalidates book/instrument state until a new actual target partial. Parent receipts may lack original table/action/filter/reset and time values: keep opaque references and UNKNOWN scope/state effect. Empty target partials or global instrument resets not emitted as source events cannot be reconstructed from atom totals, field names or a final valid state. Complete structural accounting does not certify a complete state timeline. An affected state/query remains UNKNOWN/NOT_EVALUABLE unless the needed transition is independently proven from retained evidence and pinned producer semantics; never continue a common bootstrap through an unknown reset. Supplementary producer evidence requires a separately selected prospective source/version contract, not a raw reinterpretation or old-admission restart here.

The99 insert trades and1 historical seed are not100 new trades. Instrument rule observations are not price/liquidity events or a fee timeline. Source metadata/seed/control use is explicit; no record is quietly dropped to make a financial case pass.

## 4. Clock, availability and rules-as-of

Use spot.vendor-receive-order-uncalibrated.v1. Source-event-backed book/trade/seed/instrument records preserve required UTC vendor receive, native timestamp and transactTime independently. Parent-only controls/boundaries whose UTC was not retained use null/UNKNOWN and carrier coordinates; do not copy adjacent event time. If a temporal cutoff cannot locate an affected boundary or rule reset, state/metadata is UNKNOWN/NOT_EVALUABLE until an evidenced post-boundary target partial and query prefix support it. Primary native time is non-null valid timestamp, else non-null valid transactTime, with the selected field named. Invalid published time refuses; missing native time stays null. Receive monotonic, historical clock offset/accuracy, continuous native sequence and capture completeness remain UNKNOWN. Local derivation ordinals describe transport ordering only.

Preserve event>receive observations; no clamp, zero/ordinal fallback or substitution into old event_time. A future engine adapter must qualify its declared clock translation independently; legacy preflight requirements remain unchanged. Extra delay without calibration is explicitly counterfactual.

Knowledge uses spot.historical-vendor-availability-proxy.v1: vendor receive is a **modelled historical availability proxy**, not proof that the owner platform had the data in July. Queries require a closed cutoff descriptor: basis=source_carrier_prefix_with_vendor_utc_ceiling, carrier_prefix_last=one complete CarrierOrigin, vendor_utc_ceiling_ns=int64 decimal string, and explicit prefix-conditioned scope. Include the entire carrier atomically; never a partial book message. Same-UTC metadata after the carrier cursor is not visible. Event-backed records after either bound are unavailable; an inconsistent cursor/time claim refuses. A future suffix cannot change the result for the same declared prefix. Untimed controls retain UNKNOWN; no neighboring-time imputation or claim of complete real-world knowledge at the ceiling. Before the first valid snapshot return UNKNOWN, not a later bootstrap. Instrument observations become known at their vendor receive coordinate. A later downloaded metadata response is a recorded claim, not a complete historical rule timeline; no latest-rule join or later-instrument lookahead.

Record observed, declared and historically qualified rule facts separately. A raw tick/lot/multiplier match does not establish minNotional, actual account/VIP fees or complete changes. Missing as-of evidence yields NOT_EVALUABLE for historical execution. Pure observation storage/query retains those unknowns. Any future hypothetical scenario must bind assumptions, scope and authorization prospectively and cannot relabel itself historical-qualified. A temporal prefix-state request must also report state-reconstruction completeness; opaque/unrecorded reset/time cannot be repaired by final summary or atom counts, and no future suffix may revise the same declared carrier-prefix result.

## 5. Units and candidate CASH semantics

The source native amount multiplier is exactly10^-8BTC and is applied once. Source-v2 quantities already in BTC are copied/validated exactly, not multiplied again. Market-data quantum10^-8BTC differs from recorded order lot/minimum10000 native units =0.0001BTC. Recorded price tick is0.5USDT/BTC. These source records are not complete historical legality evidence.

Candidate funded/account representation is BTC8 and USDT8:10^-8 units each. This is a declared model/native representation hypothesis based on the old bounded probe, not historical exchange monetary precision. Starting BTC and USDT balances, including zeros, are explicit. Audit funded BTC/USDT wallet balances independently; cached position quantity alone is not funded inventory. No single generic starting_cash, implicit base funding, leverage, short/borrow, derivative sizing or fee asset defaults.

Every principal, reservation, settlement, commission and account delta must be an exact integral multiple of its declared monetary quantum **before** constructing native Money. Require exact native roundtrip equality and preserve input/output units. Reject excess precision instead of selecting binary-float, native-constructor, half-even, truncation or dust rules. The old Money inputs0.49u/0.50u/0.51u/1.50u are unchanged observations; under this candidate wrapper all four fractional-u inputs reject before native conversion.

**Representability blocker:**0.5USDT/BTC ×10^-8BTC =5×10^-9USDT, which is0.5 of the declared USDT unit. Fees can require still finer precision. Order-lot integrality does not make all partial fills exact. Therefore this declaration does not establish universal native CASH support for the fixed source. Preserve those source observations and refuse incompatible execution/profile. Do not filter liquidity, change fill quantity, cancel residuals, rename currency or silently raise precision to manufacture a pass. A different precision/residual policy needs a separate prospective contract, bound authority and native qualification; an observed post-hoc example is not permission.

The first candidate supports one fixed LIMIT/GTC BUY or SELL with explicit price, quantity, post-only flag, initial balances and scenario parameters. Unsupported: market/stop orders, arbitrary strategies, margin/borrow/short, third/base-asset fees, negative rebates and implicit exits. Post-only behavior and liquidity flags require qualified support, otherwise refuse.

Fee asset is USDT only. Both maker and taker rate fields are required: exact rationals0<=r<1 when known, including explicit0. A field may be null only with UNKNOWN authority and a non-executable NOT_EVALUABLE result; it never defaults to0. Bind fee authority/effective coverage or hypothetical role; never assume maker, zero or actual account eligibility. Let r_max=max(maker,taker):

- BUY locks quantity × limit price × (1+r_max) USDT, exactly. Insufficient quote including fee refuses; principal-only admission is not enough.
- SELL locks funded BTC quantity. Its quote fee is atomically deducted from gross USDT proceeds at fill, with r<1 and no negative balances.
- A fill has0<dq<=remaining quantity; a zero-fill outcome has no fill record. A source zero-size level/delete is not a zero-quantity settlement. Qualified price respects the limit; exact legs and funded free/locked/total are validated together before atomic commit.
- For BUY after fill: q_new=q_remaining-dq; new_locked=q_new*limit_price*(1+r_max); spent=dq*fill_price+actual_fee; release=old_locked-new_locked-spent>=0. Require each leg integral, then free_new=free_old+release, locked_new=new_locked, total_new=total_old-spent. Price improvement and lower actual fee release excess lock immediately; a fully filled order has locked0.
- For SELL, consume dq from locked BTC and total BTC; credit exact gross quote minus fee to free/total USDT atomically. Remaining BTC lock equals unfilled quantity and is0 at full fill.
- Cancel releases only the unfilled reservation once. Settled fills/fees remain. EOF incomplete retains actual in-flight reservations, not a fabricated cancel or liquidation.
- Scoped execution IDs prevent duplicate fill/fee/lock updates; committed-result ACK/recovery reads only, creating no new order, worker or research slot.

For each asset, free+locked=total and initial+credits−debits−fees=final. Monetary/quantity/rate dimensions stay explicit. An unknown balance, fee or rule is never0. No mark-to-market amount is realized profit without an explicitly executable exit and its costs.

## 6. Versioned execution and failure boundary

A proposed SpotReplaySpecV1 requires format/schema/contract hashes, observation dataset reference, market profile, semantic and clock policy IDs, rule evidence, fee policy, both funded balances, fixed order, scenario parameters and original protocol reference. It is not accepted by the old ReplaySpec or old SDK. Detailed execution activation and a compatible prospective protocol/budget remain unselected; no actual allowance is granted here.

CLI, future SDK and MCP call the same application service. Closed DTO/version/capability checks precede dataset opening, mutation, ledger reservation or worker launch. Source/rights/hash/clock/unit/rule validation then produces scoped eligibility. An ELIGIBLE_FOR_BOUND_PROTOCOL decision still needs the original coordinator's live reservation. Refusal before new admission creates no worker; failure/startup uncertainty after durable reservation keeps the consumed slot and partial evidence. Never refund, retry automatically or reconstruct an empty ledger under a changed ID.

Freeze converter/profile/clock/unit hashes into a future versioned worker envelope, protocol, scenario/pair, trace, evaluator and verifier. A CASH semantic pin is not merely a new string on the EURUSD.SIM margin worker. An isolation refusal cannot fall back to M0. Existing M1 remains disabled.

Future observation persistence is staged -> verified -> atomically committed. Identity binds source/contract/converter/units/clock hashes and lineage/exposure. Same committed identity returns read-only ACK, without reconversion; a changed identity is a separately declared derivation, not a budget reset. Preserve partial progress and unknown tail on size/time/startup/IO/semantic failure, with no partial-as-complete or rewritten source.

Use the declaration's closed refusal codes with scope, known/unknown evidence and origin pointers. Historical UNKNOWN returns NOT_EVALUABLE, not a false financial witness. Reports separate schema/integrity, mapping completeness, rule knowledge, cash eligibility, original-budget admission, outcome and release readiness.

## 7. Representation limits and operation policy

Future source-event representation is bounded by8MiB/10,000 records/2MiB per source record. Parent dispositions are a separate16MiB/100,000-record input; total derived inputs<=32MiB. Product output<=16MiB, crosswalk<=16MiB, one complete product record<=2MiB, groups<=10,000, levels<=10,000 per side, report<=1MiB. All limits apply together; an oversized atomic batch refuses instead of splitting it into false snapshots. Preserve committed input and bounded partial accounting.

These are representation constraints, **not** a runtime admission or a reopened180s clock. Before any future real payload pass, separately select its implementation scope and freeze a concrete total wall/CPU/RAM/FD/files/scratch/IO/cancellation/cleanup/return contract using remaining lawful authority. No job/profile cap is raised by this file; original17 Engineering jobs, SDK32/shared180s, AWS24/45, research5/8/11 and ended model limits stay intact.

AWS is stopped-by-default. This contract-only slice needs no Start, SSH, AppArmor probe or reference-run consumption. Future required real-machine work may start only after exact accepted scope/source/host/control readiness and bounded admission. Automatic stop must cover success, failure, cancellation, timeout, startup/SSH/return failure and controller loss, with stop/evidence outcome retained separately. Freeze the actual numeric host contract then; this document neither recreates old reference/ACK runs nor certifies stop/security qualification.

Inputs and complete outputs remain owner-private; code, synthetic examples and safe hashes/counts may be public. Public API access, encryption, a source PASS and a public repository do not grant data redistribution, Agent use or independent-human credit.

## 8. Acceptance matrix and stop conditions

This slice's deliverable is these four consistent frozen files, exact remote readback, accepted-PR151/main identity/protection proof and existing remote CI. No new test is invented for text alone. No product-spot bridge/native diagnostic, real-source research or model run is performed. Existing remote legacy/synthetic CI regressions keep their original limits and do not qualify the new spot implementation. Source-level declarations are not advertised as implemented APIs.

Future selected implementation must test and return actual evidence for:

| Family | Required positive / negative / unknown cases |
| --- | --- |
| Version/schema | Correct spot DTO, unknown extra/missing field/version, legacy-v1 rejection, no silent defaults/fallback and no state/worker before refusal |
| Crosswalk/book | Whole partial aggregated once, mixed row indices, duplicate/conflicting/missing/noncontiguous group, multi-row atomic failure, exact counts, source controls/disconnect/resnapshot including opaque/unrecorded reset/time, structural-vs-state completeness, preserved zero/overlap and explicit unsupported native target |
| Clocks/PIT | Both native fields, one/both missing, invalid published time, event>receive, metadata after the same-time carrier cutoff, untimed parent boundary, missing calibration/sequence and bootstrap-after-cutoff; no manufactured confirmation split |
| Exact units | Apply10^-8 once; retain8 observed order-lot remainders; integer/rational canonical bounds; price0.5 × qty10^-8 precision failure; fractional-u inputs all reject before Money; exact native roundtrip or refusal |
| Funding/fees | For synthetic price100,qty0.01BTC,r=0.01: BUY USDT1 refuses,1.01 passes funding predicate,1.00999999 refuses; explicit BTC0. SELL BTC0.01/USDT0 has model gross1/fee0.01/net0.99 if all other gates pass. These are proposed oracles, NOT observations |
| Lifecycle | Zero/partial/complete fill, maker/taker/unknown liquidity, insufficient BTC, fee/minNotional/as-of UNKNOWN, unsupported fee assets/rebates, price-improvement/max-fee excess release and full-fill zero lock, cancel-after-partial, duplicate fill, EOF locks, no artificial realized profit |
| Integration/budget | Same CLI/SDK/MCP service, exact new worker/protocol/trace/verifier pins, old EUR/USD regression unchanged, original consumed reservations retained, no duplicate committed execution on ACK |
| Failure/resources | Short write/size cap/atomic batch excess/staging and commit failures, startup/timeout/cancel/partial outputs, no cap increase or unknown-tail omission; isolation/host limits only under later accepted scope |

Observation may become qualified while native CASH remains REFUSED/NOT_EVALUABLE. If representability, as-of rules, rights, budget or clock assumptions cannot be qualified, keep that gate closed and re-estimate/replace equal future capacity before a new policy or execution. Do not promise the remaining12h implements the whole vertical slice. Current modelPAUSED/M1DISABLED/M2unsupported/human0/0PENDING/securityNOT_PERFORMED/ALPHAHOLD/CURRENT132 remain.
