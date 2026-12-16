# ADR 0071: prepare exact decimal-grid conversion without source admission

Date: 2026-12-16 Asia/Singapore. Status: accepted implementation decision for R1-03b after user continuation; not source permission or owner acceptance of future code.

## Problem

R1-03a starts from integer ticks/lots and checks whether observed quantities/notionals fit caller-declared currency units. A source converter also needs the opposite numeric boundary: whether original decimal price and quantity fit declared tick/lot increments. Silently rounding an off-grid value would change the observed market path before any replay.

Real-source capture and source-specific conversion remain blocked on compatible rights and fixed samples. Guessing provider frames or publishing a general capture schema now would bind semantics we have not observed.

## Decision

Select four hours of pure exact decimal-grid preparation from R1-03's existing remaining ten-hour forecast. Reuse the unchanged public UnitDeclaration identity. Add a native-free domain kernel, immutable application receipt, thin safe-file CLI and an automatically run original synthetic walkthrough. Preserve decoded literals, complete bounded results and separate raw-input/canonical identities. Return integer counts as strings; distinguish nonintegral ratios from exact counts exceeding INT64. Full contract is [decimal-grid-inspection-v1](../contracts/decimal-grid-inspection-v1.md).

Use 1..128 pairs and 32KiB sample input with a 128KiB full-result cap, rather than truncating an unbounded conversion. Price must be positive; quantity zero remains numeric only. A completed negative result exits zero; malformed input refuses the whole invocation.

Do not modify old normalized events, DatasetStore, SDK, replay/funding/oracles or prior unit inspection. No source adapter, socket, fee/filter policy, native call, model access or dataset admission is introduced.

## Consequences

The exact numeric boundary becomes executable and testable before vendor acquisition. This is distinct from R1-03a and does not complete the business episode. A later source-specific converter must bind actual metadata, clocks, bootstrap, origin/disposition and rights; it cannot treat this receipt as those proofs.

R1-03 remains 14h = 4h accepted 03a + 4h selected 03b + 6h source-blocked/uncommitted. R1 stays 32h = 10h accepted + 4h selected + 18h uncommitted (12h capture + 6h conversion). Specialized198h/quality90h forecasts are unchanged; actual effort is UNMEASURED. No older hours, protocol slots or model clock are borrowed or reset.
