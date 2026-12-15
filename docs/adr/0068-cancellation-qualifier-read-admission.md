# ADR0068: Recognize one existing read refusal before cancellation admission

Date: 2026-12-15, Asia/Singapore. Status: freeze before companion implementation; owner acceptance pending. Defect [#141](https://github.com/Darrenus/tickwitness/issues/141).

The real macOS installed qualifier failed on an exact existing Catalog-read-busy response before request_cancel. The production path correctly refused; the smoke script whitelist was too narrow. Preserve the failed source, transcript and skipped downstream profiles. Do not claim its unknown underlying read-conflict branch was identified.

Adopt the [narrow contract](../contracts/cancellation-qualifier-read-admission-v1.md): add only that complete exit9/empty-stdout JSON to the qualifier's existing exact gate-busy admission loop. Both share fixed arguments,16 calls and one10s absolute deadline; preserve every transcript and refuse all other or ambiguous failures. Add deterministic injected timing/refusal regressions and verify actual installed control/termination/ledger behavior remotely. No production behavior, time/slot budget or safety gate changes.

This is bounded ongoing-quality maintenance alongside the product planning proposal, forecast4h once, actual effort unmeasured. Model pause, M1 closed, M2 unsupported and external-human PENDING remain. Neither the planning document nor this repair starts the new case/Agent/isolation work or publishes a release.
