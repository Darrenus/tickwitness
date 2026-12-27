# R2-01d: bounded original-synthetic exact CASH lifecycle

2026-12-27 UTC; [execution #158](https://github.com/Darrenus/tickwitness/issues/158). The owner accepted PR157 and selected this next4h slice. Use [ADR0076](../adr/0076-exact-synthetic-spot-cash-lifecycle.md), [closed contract](../contracts/synthetic-spot-cash-lifecycle-v1.md) and [profile](../../research/contracts/synthetic-spot-cash-lifecycle-v1.json). This plan uses no private audit IDs, results, authorization or report metadata. Freeze and exact remote readback precede implementation.

The original153 candidate split was later refined: source DTO audit occupied01c, so the next CASH/worker candidate became01d. Select only exact original-synthetic cash accounting plus an immutable app/CLI inspector here, not native/worker or the complete vertical protocol chain. This is actual code delivery with finite regression, not an expanded contract-only milestone.

| Capacity | Selected account |
| --- | --- |
| R2-01 original16h |01a/b/c12h accepted+01d4h selected+0uncommitted; parent business not Done|
| R2 original34h |12accepted+4selected+18uncommitted (02=10h,03=8h)|
| Specialist/quality forecasts |198h/90h unchanged; this4h includes required qualification and custody once|
| Actual effort |UNMEASURED|

## Ordered implementation and acceptance

1. Freeze four consistent files and their exact identities. Request/schema/finance errors, unit domains, action ordering, duplicate and EOF/prefix outcomes must be closed before implementation. Derive the new profile SHA without a self-reference. Use only original synthetic examples.
2. Implement domain.replay.spot_cash strict bytes parser and pure one-order reducer under32actions/256KiB/128KiB/depth16/input256bit/intermediate1024bit. Monetary principal/fee/reserve/release must all be exactly integral independently. Every accepted money transition preserves per-asset totals and cumulative gross/fees. Failed event is atomic and stops before the unexamined tail.
3. Implement application.SpotCashInspection/inspect_spot_cash immutable cached canonical result and inspect-spot-cash CLI through the existing safe_input. Whole malformed input errors have no receipt; a well-formed negative/unknown result is a successful bounded inspection, not execution eligibility. Preserve old CLI and stable SDK contracts.
4. Remote regression: fee-inclusive threshold1/1.01/1.00999999 with explicit initial BTC0; BUY/SELL gross/fees; remaining lock/max-fee release; partial/full/cancel/duplicate/EOF; half money atom; unknown/unsupported; conflicts and malformed tail; boundaries, deterministic receipt and safe CLI. Add original synthetic installed-wheel smoke inside the existing distribution job, outside source; no new job/cap. Preserve natural source-bound failures and take only necessary fixes/remote validations, never borrow old green evidence.
5. Retrieve complete source-bound required CI and installed artifact evidence; review a draft PR against precisely this scope. No result may claim actual strategy, source/cash native support, parent R2-01Done or public Beta. All unrelated model/private-source/native/AWS workflows remain untouched.

Expected deliverable: a user can inspect finite declared synthetic funding/reservation/fill/cancel/EOF and see why a failure or unknown stopped, including exact remaining locks and gross/fee flows. The same application result is consumed by CLI; actual tests execute remotely. EOF alone is not a successful trading episode, no realized profit is fabricated and no order is submitted.

Remaining product work: complete observations/crosswalk/control/state/PIT, historical fee/filter authority, native exact roundtrip and worker/protocol/verifier integration, compatible research authorization/forward unseen windows, first real case and Agent/isolation gates. Original16h exhaustion cannot close these missing requirements; re-estimate and move equal future unselected capacity before implementation. Do not reopen old source conversion/audit, native feasibility, model or research clocks, alter old sealed evidence or publicize sensitive metadata. Model PAUSED, M1 DISABLED, M2 unsupported, human PENDING, ALPHA/HOLD/CURRENT132 unchanged. AWS stays stopped by default and is unnecessary for this slice.
