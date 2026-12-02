# ADR0060: Opt-in readable finding refusals

Status: Accepted for implementation freeze, 2026-12-02; product acceptance PENDING.

The existing finding handoff task requires recipients to interpret JSON refusals
and separately consult support. Select S15-02a first6h of original #44 12h for
CLI readable errors; do not consume #43's uncommitted6h or assume viewer demand.

Add only --error-format json|text to verify-tagged-findings. The default machine
contract and all successful output stay byte-identical. Text intercepts only
existing typed mapped failures at the CLI boundary, preserving confirmation/pin/
read ordering and exits. Dynamic details are escaped JSON, trusted guidance is
fixed ASCII, the complete16384-bytecap is checked before one stderr write and
oversize/unserializable details produce an explicit complete bounded refusal.
No message heuristics, domain changes, retries, repair or execution permissions.

This opt-in exception explicitly supersedes only 0058's universal JSON-stderr
presentation statement; default JSON and F05 semantics stay exact. No third
success format, HTTP/MCP/viewer, cancellation/empty finding inventions or SDK
schema is introduced. Full rules and own-source remote/installed acceptance are
in [the frozen contract](../contracts/finding-refusal-readout-v1.md).

Tradeoff: a CLI-local typed mapping duplicates a small existing refusal table;
exact parity tests prevent drift while avoiding a global error mapper refactor.
The text is an unauthenticated reading aid and not a wire evidence format.
Human usability/security/adoption remain PENDING, M1closed, budgets unchanged.
