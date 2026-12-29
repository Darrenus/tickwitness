# R2-01f: bounded synthetic prefix state and dual-cutoff query

2026-12-28 UTC; [#162](https://github.com/Darrenus/tickwitness/issues/162). Owner accepted [PR161](https://github.com/Darrenus/tickwitness/pull/161). This next6h selection delivers real book/control prefix state and a query, after [contract](../contracts/synthetic-spot-prefix-query-v1.md), [machine profile](../../research/contracts/synthetic-spot-prefix-query-v1.json) and [ADR0079](../adr/0079-synthetic-spot-prefix-query.md) publish and receive exact byte readback. No product code precedes that boundary.

## Capacity: two explicit donor movements

| Allocation | After this selection |
| --- | --- |
| Original R2-01 16h |16h accepted engineering; business parent still notDone |
| Prior R2-01e6h from original03 |accepted; revised01 before this selection22h |
| New R2-01f6h from original02 |selected for synthetic prefix state/query; revised01 total28h=22accepted+6selected |
| Original R2-02 10h |4h UNCOMMITTED; its complete forward-window/research-authorization6h is explicitly deferred |
| Original R2-03 8h |2h UNCOMMITTED; its already deferred explanation/report6h remains deferred |
| R2 total34h |22accepted+6selected+6UNCOMMITTED (02:4,03:2) |
| Specialist/quality |198h/90h unchanged; necessary qualification included once |
| Actual effort |UNMEASURED |

The donor movements total12h, from03 to01e and from02 to01f. Remaining02:4 does not promise the original10h forward/confirmation-window scope; remaining03:2 does not promise the original8h multi-episode/cross-environment report. Restoring either displaced business promise requires a later equal re-estimation/selection. This is R2-01f, not a claim that R2-02 or the original full01 research bridge is implemented.

## Concrete delivery

A user provides the existing bounded original synthetic mapping fixture and two typed cutoffs: complete carrier count and receive-UTC ceiling. The app derives once; the core independently verifies the four original byte inputs once, then actually folds full carrier groups into level-ID state and observes the last entire instrument record. It returns exact final levels/last-write lineage only when the declared model is available, otherwise explicit EMPTY/INVALIDATED/NOT_EVALUABLE with complete selected accounting. It is not another counts-only preflight or a frontend prototype.

The public CLI is `query-synthetic-spot fixture.json --input-root ROOT --carrier-prefix N --utc-ceiling-ns NS`. It calls the same immutable application service as Python. Output is canonical bounded JSON; source/typed failures have no partial stdout. Stable SDK's existing five methods are not expanded into a replay/Job/Agent bridge.

## Closed implementation order and ownership

1. Freeze one exact schema/ABI/error priority and capacity ledger; publish/read back all four documents before source authoring.
2. Domain owner implements `spot_prefix_query.py`: shared numeric grammar, old four-input verifier seam, all selected receive prepass, whole-carrier transaction reducer, sticky temporal/integrity barriers, complete prefix accounting/IDs and canonical output guards. No old mapper/verifier contract is edited into a state-admission credential.
3. App/CLI owner implements request-only immutable inspection: grammar first → old map once → core once. No caller report/state injection, store/network/worker/ledger or rule merge.
4. Independent test/smoke owner uses literal expected maps, invalidation/recovery and cutoff outcomes, including zero/signed fields and tombstones; tests must not obtain expected results by calling the reducer again. A source-outside installed wheel actually runs the CLI under the existing distribution job/cap.
5. Necessary remote quality/full regression, all original support profiles and actual evidence custody finish under the candidate's own source identity. Existing successful source jobs are not rerun for presentation. A real source or host failure is preserved and handled honestly within authorized limits.

Six-hour forecast: freeze/readback0.75h; pure domain2.25h; app/safeCLI0.75h; meaningful remote/installed oracles1.25h; necessary fixes, complete evidence and review1h. These are forecast slices, not measured spent hours or a guarantee that the full parent story fits. If this bounded deliverable cannot fit, reduce an unselected future promise or re-estimate explicitly; do not add198/90, strip validation or relabel a half-linked actual platform as Done.

## Acceptance that proves state/query behavior

- Literal multi-carrier partial/insert/update/delete maps, one atomic snapshot replacement, same-price distinct IDs, equal-value repeated updates with new lineage, and explicit deletion to known empty `[]`.
- Whole-batch duplicate/missing/side/delete-price errors, no partial application or stale-valid snapshot, soft invalidation recoverable only by a later clean partial. BOOTSTRAP_REQUIRED waits in its prior state rather than adding another invalidation; a soft book error preserves the last instrument observation. NonREADY digest levels/snapshot are null and sticky is boolean.
- Any selected rejected carrier (including zero emitted observations), opaque control, unknown time, regression or untimed disconnect is sticky; same-carrier partial cannot wash it, nor can a later snapshot. Rules and book are null under sticky conditions.
- UTC ceiling plus prefix, inclusive equality, equal-time future carrier exclusion, all locatable rejected-atom receive prepass, no intermediate filtering/reordering and P0 full verification.
- Entire original last instrument record, no missing-field carry; tombstone separate from untouched payload, no effective/asof certification.
- Valid complete-carrier suffix invariance of projection/core, distinct outer full-input fingerprints, malformed whole-bundle refusal, exact canonical app/CLI bytes, deep-copy getters, strict bool/float/range/error/cap paths and no side effects.
- Literal independent installed-wheel oracle and dynamic actual full-matrix collection/logs; no estimated N substitutes a missing profile. If same-core recomputation is provided it is named accordingly, never advertised as an independent state verifier.

## Boundaries that stay closed

Only original synthetic inputs within the old caps are selected. Actual sealed DTO/raw access, new data acquisition/conversion, native/worker/protocol/evaluator/scenario/pair integration, a real replay ledger, forward unseen windows, actual fee/rule history, Agent/MCP calls and a first real case remain unselected. No rule or clock offset is invented; native sequence/capture completeness/source authenticity and true historical availability remain unknown/unqualified.

ModelPAUSED, M1DISABLED, M2unsupported, external humanPENDING, securityNOT_PERFORMED, DataReady=false, product_spot_ready=false, executable=false and ALPHA/HOLD/CURRENT132 stay unchanged. Original research5/8/11 and all SDK/protocol budgets remain. All project execution stays remote; no new workflow/job/time cap, AWS start or GPU is needed for this pure bounded slice.
