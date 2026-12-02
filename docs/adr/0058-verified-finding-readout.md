# ADR0058: Fully verified finding reading view

- Status: Accepted for pre-implementation freeze, 2026-11-29.
- Scope: S15-01a / #43, first8h of original14h parent forecast.
- Contract: [Finding readout v1](../contracts/finding-readout-v1.md).

## Context

S14's original32h is fully owner accepted through PR122. Viewer/HTTP/MCP demand
remains UNKNOWN. Existing S15 permits CLI-report/evidence-handoff fallback.
The real installed finding consumer joins several fields in a23,678-byte
standard receipt to read claim/witness/conditional conclusions and unknowns.
This maintainer task supports a bounded reading view without claiming adoption.

## Decision

Add markdown format only to existing verify-tagged-findings; retain byte-exact
default/explicit JSON and all existing command-scoped error behavior. An
internal immutable application projection must invoke complete fourteen-role
verification exactly once; a separate CLI renderer presents twelve fixed
blocks. No standalone-report/cache shortcut, domain verdict or new SDK export.

Keep separate per-interpretation truth and listed-witness robustness. Copy the
exact tagged subject budget, marking consumed/remaining UNKNOWN. Preserve all
false/unverified flags, completeness, ten limitations and content-only FINAL.
All data stay in safe adaptive JSON fences with deterministic ASCII escaping;
cap the COMPLETE UTF-8 output at64KiB before any stdout inside error mapping.

Installed verification reuses original2/4profile packages and original receipts,
adds only N+4<=8readonly calls/shared90s/child15s, and independently checks exact
block facts against original verified evidence with existing deny guards and
strict inventories. No additional issuance, native, Job, protocol or research.

## Consequences and limits

Forecast8h=2contract+3implementation+2remote+1docs; parent remaining6h and S15
remaining26h stay UNCOMMITTED, original34h and72parents unchanged. This is one
selected slice, not a full viewer or assumed future scope. Require new source's
own complete17job and actual installed evidence; do not inherit PR122 checks.
Markdown is a reading view, not authenticated evidence, human review, publication
proof, full ledger or market-history truth. M1 remains disabled and external
human0/0/PENDING; original shared budgets and immutable evidence remain intact.
This ADR/contract must be the only docs-only pushed/read-back files before
implementation. No blanket future legacy-refusal waiver follows PR122.
