# R1-01 pinned synthetic spot feasibility

This is an engineering diagnostic under the [frozen contract](../../../docs/contracts/r1-01-spot-feasibility-v1.md), not a product replay adapter or market-data collector. The real OKX source is NO_GO_SOURCE_LICENSE and no market API/WS/metadata is accessed. Synthetic observations cannot make the real case or R2 Ready.

Only the original6h R1-01 is selected. The two hand-authored CASH controls expose funded BTC/USDT balances, commission asset and Money precision on nautilus-trader1.231.0. Q/B fee-asset hypotheses are both preregistered and reported separately. A fixed submit-once harness is used only to stimulate the native account; it does not run an investment strategy or search.

Remote control admission uses the already-registered Documentation workflow at codex/r1-feasibility-controls. Pure stdlib tests import no native package and start no child. Only after the exact same source has a successful control run may the owner manually dispatch codex/r1-feasibility once. The complete GitHub run registry and run_attempt1 check fail closed on a prior native dispatch, truncation or ambiguity. The native child has one60s absolute window, CPU30s, AS8GiB, file4MiB, managed16MiB and at most2 engine calls/2 fixed submissions; no unused-case refund or automatic retry.

The native run ID, exact source and original artifact are recorded in the PR and returned evidence. Never rerun a consumed admission to recover missing outputs. A missing/partial report stays UNKNOWN/FAIL. Branch changes or a different output root do not grant another admission. Controls-only runs never stand in for the actual native execution. Installation uses the existing lock, and all actual project execution is remote CPU.

M1 stays disabled. This is trusted M0 diagnostic supervision, with no claim of OS egress denial or untrusted-code sandboxing. Original research/model budgets, SDK32/shared180s, AWS24/45, old ACK, CURRENT132 and published artifacts remain unchanged. No new model, data license, real-data permission, external adoption or release is granted.
