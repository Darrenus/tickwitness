# ADR0073: Private offline conversion after a frozen source limit failure

Date2026-12-20. Owner-selected [#150](https://github.com/Darrenus/tickwitness/issues/150); implementation pending acceptance.

v1 obtained the fixed originals but correctly failed its1MiB line cap on1,377,637B instrument initialization. Preserve its input/output/config/source/clock/failure. The [v2 contract](../contracts/tardis-bitmex-offline-v2.md) uses exact sealed inputs,64KiB chunks/2MiB messages, explicit target semantics and two prospective deterministic interpretations under one clock. No market fetch or old budget refund.

Public encrypted-input push was automatically rejected. Use owner-only private validation repository, fresh temporary transferkey and authenticated materialization; original custody key stayslocal. Per-file manifest binds public code and minimal private harness rather than conflating their different Git commits.

v1 defaults unchanged. v2 separates target/non-target prerequisites, instrument keys/duplicates/reset and native time provenance. A source-inspection PASS does not open spot/replay/M1/release. [Capacity](../planning/tardis-offline-v2-2026-12-20.md) stays originalR1.
