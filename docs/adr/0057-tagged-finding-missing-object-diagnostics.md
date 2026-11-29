# ADR0057: Command-scoped fourteen-role missing-object diagnostics

- Status: Accepted for pre-implementation freeze, 2026-11-29.
- Scope: S14-01b / F05 / #40, original remaining4h forecast once.
- Contract: [Tagged-finding diagnostics v1](../contracts/tagged-finding-missing-object-diagnostics-v1.md).

## Context

PR121 accepted twelve-role diagnostics; the existing fourteen-role reader,
its real manifest/object deletion regression and installed finding consumer
still cannot associate a declared missing leaf with role(s)/SHA. The same reader
also rereads issuer output after export, so a global CLI projection could
misrepresent a publication failure. Viewer/transport demand remains UNKNOWN.

## Decision

Give this fixed profile an independent BundleError subtype and project it only
for verify-tagged-findings. Reuse unchanged completed scan and narrow open-ENOENT
primitives. Structural faults and every other IO remain generic; full aliases
and one deterministic missing SHA describe a file fact, not a semantic verdict.

The actual issuer post-publication path keeps generic3 and already published
output; no automatic cleanup, retry, reissue or success. Explicitly supersede
only the F04 test's fourteen-role missing-leaf generic expectation, preserving
frozen history and all other profiles, SDK/domain/schema and pin ordering.

Use existing recorded golden success and actual post-export reread fault tests.
New installed verification only copies an already produced standard-gt finding,
Nunique+2<=16 reads/shared90s/child15s once after the existing loop. Reuse unchanged
guard/inventory utilities; no new native/authority/issue/research execution,
framework or new product surface.

## Consequences and acceptance limits

The bounded scope fits forecast4h=1contract+1implementation+1remote+1docs;
original S14 stays32=28accepted+4selected, caps12/12/8 and72stories unchanged.
Do not expand into issuance recovery or S15 and silently absorb additional work.

Human error text can become more precise on shared reader failures; machine
fields remain command-scoped. Missing context does not authenticate a source,
prove remaining objects or pin consistency, authorize a retry or assert absence
of a published output. The verifier observes a defect, not an atomic snapshot.

Own current-source full17job/installed archive-wheel evidence is required,
including actual role/alias coverage and post-publication generic refusal.
M1 remains disabled, independent human security not performed, external-human
0/0/PENDING. Original protocol budgets and immutable CLOSED evidence remain.
This contract/ADR must be the only files committed/pushed/read back before
implementation; no blanket future waiver follows from accepting PR121.
