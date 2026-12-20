# R1-01 observed decision — synthetic PASS, real-source NO_GO

Date2026-12-15 Asia/Singapore. Issue [#142](https://github.com/Darrenus/tickwitness/issues/142). This completes the bounded feasibility investigation, not owner acceptance, product spot support, real-data onboarding or release. OriginalR1-01 forecast6h remains counted once within R1's32h and the replan's198h; actual effort UNMEASURED. R1-02/03 stay unselected and R2 is not Ready.

## What actually ran

The contract/ADR/plan were separately published and exactly read back as6093936b5d6d5a14acc8f191b77dace065fed636 before implementation. Native source **baf733b7d12507c431258fa907f8acbd142de14d**, pinned Nautilus1.231.0, was first qualified by [controls49505161006](https://github.com/Darrenus/tickwitness/actions/runs/49505161006):25 unittest methods passed, Ruff lint/format and documentation checks passed, no native imports/runs. Earlier [controls49504525328](https://github.com/Darrenus/tickwitness/actions/runs/49504525328) failed Ruff on source5f2e5bbe5c4ae2e223a8c99e8ed2b6b315436b80 and skipped unittest/native; the original failure and formatter patch remain preserved. Only remote format/lint findings were applied; no accounting oracle or execution limit changed.

Then [native49505400229](https://github.com/Darrenus/tickwitness/actions/runs/49505400229), natural attempt1, consumed the one admission r1-01-spot-feasibility-20261215-v1 on the exact same qualified source. One Linux/x86_64 Python3.12.3 child returned with exit0 after two engine constructions/runs and two fixed submissions;17 ordered progress phases bind observations to those actual returns. Wall time including output collection and termination was1.542181111s, inside the single60s window plus at most2s termination allowance. Process reaped and group absence were both confirmed. No second native dispatch or admission is authorized.

## Actual synthetic observations

| Fixed observation | Actual original result | Interpretation |
| --- | --- | --- |
| C01 BTC1 / USDT10, buy0.01BTC at100 | One taker fill, commission0.01USDT; finalBTC1.01 / USDT8.99, free=total and locked0 | PreregisteredQ=true, B=false. Both truth values are retained; this selects no product fee policy or general exchange rule. |
| C02 BTC1 / USDT0.50, same order | OrderDenied, no fills, BTC1 / USDT0.5 unchanged; reason free=0.50000000USDT, balance_impact=-1.00000000USDT | Actual quote-funding refusal, not a missing instrument/quote or invalid-size pass. This observation does not establish fee-inclusive near-boundary admission. |
| Native currency precision | BTC8 / USDT8 | This synthetic native definition is not historical exchange metadata. |
| Money inputs0.49u / 0.50u / 0.51u / 1.50u, u=0.00000001USDT | 0 / 0.00000001 / 0.00000001 / 0.00000001, no constructor error | Neutral preregistered observations. In particular1.50u did not become2u. Do not infer a stable decimal rounding policy from these four samples or silently fix the original evidence. |

All three quotes were observed per case at the frozen synthetic timestamps1/2/3seconds. Separate engines generate the same client order ID; IDs are scoped by case, not treated as globally unique. Actual event UUIDs and fill trade ID remain in the original result. No market L2, real receive-clock measurement, strategy search, profit claim or untouched confirmation dataset is involved.

The next product spot contract must explicitly choose monetary units, accepted precision, excess-digit handling, fee asset/reserve and balance conservation before integrating DTO, preflight, worker/protocol and evaluator paths. Do not rename the old EUR/USD margin fixture to claim spot support. Near-funding-boundary behavior and real metadata remain unqualified. Two native Pandas4Warning deprecations were retained in stderr; they are not hidden, not a failed case, and do not authorize a dependency change or rerun here.

## Original evidence and bounded claims

The [original result](../../research/spikes/spot_cash/evidence/2026-12-15-49505400229/result.json), [summary](../../research/spikes/spot_cash/evidence/2026-12-15-49505400229/summary.json), [admission](../../research/spikes/spot_cash/evidence/2026-12-15-49505400229/admission.json), [progress](../../research/spikes/spot_cash/evidence/2026-12-15-49505400229/progress.jsonl), config, registries, launch/request, stdout/stderr and inventory are copied byte-for-byte into the repository. Original resultSHA256 d1029bebf2cc404628afe76eb3b005441b6d71b4e1cda21a2b910a74df9c130f; configSHA256 76fca42e82ee413e14c3dfcdbe3c719ada8ecb51c61933ce0f2970b65fdaaa32. Native artifact16861592781 ZIP SHA256 bf33f1c3c30f45022a3012e2afd9103ceac69d1f6b6228d8d0cec609e41f31b0 matches the GitHub artifact digest. Full original workflow ZIP and artifact ZIP, API metadata and raw terminal trace were returned locally; strict classic ZIP structure/member CRC/hash/physical readback passed. No raw real market data is published.

Child-reported applied limits were CPU30s, AS8GiB, each file4MiB, core0, named thread settings1; these are applied limits, not measured peakRSS/CPU/host-disk usage. Managed originals total54,970B including inventory, below16MiB. The inventory indexes the other11 files (53,617B), excluding its own bytes; the retrieved physical12-file set is separately read back. This is trusted M0 diagnostic supervision, with no untrusted-code or kernel-egress isolation claim. Separate full PR regression qualifies the final candidate; it does not rerun this native admission or rewrite its sourceSHA.

## Source and procurement decision

Source eligibility remains **NO_GO_SOURCE_LICENSE**, live captureNOT_PERFORMED, real episode fitNOT_EVALUATED, product_spot_profile_ready=false and overall **NO_GO_REAL_SOURCE**. No exchange market/metadata/WS access occurred. The [source review](r1-01-feasibility-2026-12-15.md) explains the intended OKX-use restriction; a synthetic PASS cannot grant rights or make R2 Ready.

The owner is willing to evaluate paid data. The [provider/price evaluation](paid-market-data-evaluation-2026-12-15.md) recommends first verifying Tardis Professional Spot's single-month scope, with CoinAPI raw-L2 pricing as a cheaper candidate and Kaiko as a separately quoted public-sample option. The [concrete two-scope inquiry](data-license-request-2026-12-15.md) is prepared but **UNSENT**. No purchase, registration, vendor contact, new licence or data download has occurred. First obtain a compatible internal/Agent grant and source-shape proof; public sample redistribution requires a separate grant or reviewer-acquired licensed files.

PR140 remains an explicit unmerged parent and PR139 independently pending. All project tooling/tests/install/native execution stayed remote GHA CPU; local work was static text/Git and inert evidence audit. Original research/model budgets and their ended clocks, SDK32/shared180s, original17 Engineering jobs/caps, AWS24/45 and old ACK are unchanged. No model/AWS/old-qualifier rerun, refund/reset, M1 enablement, CURRENT132 promotion or release; M1 DISABLED, external-human0/0 PENDING, independent securityNOT_PERFORMED and ALPHA/HOLD remain.
