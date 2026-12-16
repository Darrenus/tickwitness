# ADR0070: advance exact unit inspection while source admission remains closed

Date2026-12-16 Asia/Singapore; selected R1-03a4h, [#144](https://github.com/Darrenus/tickwitness/issues/144).

R1-01's pinned native observations included fractional Monetaryunit constructor values that cannot define a product rounding policy. Its source gate is stillNO_GO and oldEUR/USD replay paths cannot receive a BTC symbol rename. Source-specific conversion depends on a licensedsample, while exact representation under explicit units can be tested now.

Choose a pure integer/rational inspection in data_evidence, a read-only application service using DatasetReader and a thin inspect-dataset-units CLI. It reports only conditional quantity/notional representability and binds dataset/data/declaration identities. Price grid, asset amount unit and orderfilters remain distinct. Non-integral units produce findings, never implicit rounding. Fee/funding/accounting belongs toR2-01 and is outside this slice.

This explicitly splits existingR1-03 14h into4hselectedsource-freepreparation and10hUNCOMMITTEDsource-dependent conversion. R1-02's12h remainsblocked; R1total32h/specialized198h/quality90h unchanged, actualeffortUNMEASURED. This is not relaxing R1/R2 GO or source rights. The [contract](../contracts/dataset-unit-inspection-v1.md) freezes limits, outputs, negative semantics and remote validation before code.

Stack on pendingPR143/dcc8917c6f875ab660a63398d07454b496520f62; PR140/139 remain unaccepted and unmerged. Oldreplay/protocol/SDK schemas andnativepin unchanged. This explicit owner-read usecase is not an Agent or confirmation access grant. M1disabled, modelpaused, humanPENDING, originalbudgets and expiredclocks untouched. No spentprobe reexecution or release.
