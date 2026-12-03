# ADR0062: Read existing validated Job result refusals as text

Date: 2026-12-03. Status: frozen design; implementation, own remote verification
and owner acceptance PENDING. S15-02b / #44 remaining6h.

## Context

PR125's finding error view is accepted. The original S15-02 CLI fallback still
has6h. Existing installed Jobs consumers observe QUEUED/coreFAILED refusal and
SUCCEEDED results including NOT_EVALUABLE, yet the typed six-field JSON still
requires manual explanation. These are recorded maintainer tasks; human usability
and viewer demand remain unverified.

## Decision

Actually push and exactly read back the docs-only
[v1 contract](../contracts/job-result-refusal-readout-v1.md) before code.
Only read-job-result gains default-json / opt-in-text error formatting. A
separate pure CLI renderer handles ONLY the existing fully validated
JobResultNotSucceededError branch from ADR0055, with whole16KiB escaped details.
Default/explicit JSON, successful raw bytes, typed exit9 and all generic routes
stay. No domain/application/SDK/Catalog/schema or accepted finding renderer change.

The text describes a past persisted snapshot, no current/effective state,
research truth, retry/refund or checkpoint authority. No extra read, clock or
state inference. No new Job/research execution. Additional installed reads reuse
the original stages/Catalog with one max4 counter and per-added-child15s; existing
120s commands and all enclosing caps stay. No invented shared90s deadline.

S15 now14accepted+6selected+14UNCOMMITTED of original34h; the remaining14 is
#43's6 and #45's8. #44 staysOPEN until owner reviews this refined CLI fallback;
visual/keyboard/empty/cancel states and human trials are not claimed complete.

## Alternatives and consequences

A global conflict taxonomy or every-error text formatter would enlarge already
frozen contracts without observed need. A viewer or synthetic human trial would
not satisfy the absent participant prerequisite. Preserve generic refusal JSON
rather than guessing state or retry advice from prose. A separate command-local
rendering boundary keeps dependency direction and machine compatibility.

M1 remains closed, human gates PENDING, original shared budgets unchanged.
CI/AI and owner approval do not replace independent human security or adoption.
