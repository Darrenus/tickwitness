# ADR0072: Bounded private historical source evidence before replay

Date2026-12-20. Status: selected for issue[#148](https://github.com/Darrenus/tickwitness/issues/148), owner acceptance of implementation pending.

Tardis first UTC day is free; BitMEX metadata has a free exception. Selected spot XBT_USDT has archived history, not a current live source. Book messages may lack native exchange timestamps and continuous exchange sequences; old normalized-events-v1 cannot truthfully represent these by substitution.

Adopt the separately versioned source-inspection path and exact [contract](../contracts/tardis-bitmex-source-inspection-v1.md), with a one-shot remote admission, finite resources, exact rational units, row/line provenance and explicit unknowns. Retain licensed originals privately through locally owned recipient encryption. No public raw or normalized data, no silent source/clock/grid repair, no old schema weakening. Result may be PARTIAL/NO_GO, not a reason to reset budget.

This enables a real historical feasibility case while leaving product spot/replay qualification, live recording, future confirmation, M1 and human adoption gates incomplete. [Scope/capacity](../planning/tardis-fixed-sample-2026-12-20.md) reassigns existing R1 forecast only. No new research quota or model permission.
