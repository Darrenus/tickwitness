# TickWitness

**2026-12-28 — 合成订单簿前缀查询候选。** [PR161](https://github.com/Darrenus/tickwitness/pull/161) 已接受合并；本轮按 [R2-01f 的6h等量重估](docs/planning/synthetic-spot-prefix-query-2026-12-28.md)实现完整 carrier 的精确订单簿状态与接收 UTC 上限查询，增加 `query-synthetic-spot` 和不可变应用回执。见[使用指南](docs/spot-prefix-query.md)。已冻结合同先发布回读，候选自身的远端资格以其 PR 记录为准；实际行情、真实历史 PIT、native、研究 Agent 和父业务目标仍待后续。原预算不重置，模型暂停、M1关闭、外部真人复验 PENDING，ALPHA/HOLD/CURRENT132 保持。

完整 CI 曾暴露可选 SQLite journal 的观测竞争；现已保留旧版失败证据，并以同一份回归测试完成远端 RED/GREEN。修复只在严格条件下返回可重试的读取冲突，不接受该次观测、不延长原重试窗口。见[判定合同](docs/contracts/job-journal-named-zero-link-conflict-v1.md)和[本轮验证记录](docs/validation/synthetic-spot-source-mapping-2026-12-27.md)。

**2026-12-27 — 精确合成现金账本候选。** PR157 已合并；[R2-01d 原4h范围](docs/planning/exact-spot-cash-lifecycle-2026-12-27.md)新增单订单资金冻结、部分成交、显式手续费、撤单和 EOF 的纯账户模型，CLI 与不可变应用收据共用同一领域计算。[使用指南](docs/spot-cash.md)展示精确余额与拒绝／未知前缀；候选自身的远端验收以其 PR 记录为准。它处理原创合成声明，真实现货／native／研究资格及父 R2-01 完成状态仍待后续工作。原预算不重置，模型暂停、M1关闭、外部真人复验 PENDING，ALPHA/HOLD 与 CURRENT132 保持。

**2026-12-26 — 封存 DTO 只读审计候选。** [PR155](https://github.com/Darrenus/tickwitness/pull/155) 已验收合并；本候选按 [R2-01c 原4h范围](docs/planning/sealed-source-dto-audit-2026-12-26.md)，为两份固定 source-v2 DTO 新增结构、origin、事件／处置计账和信息缺口审计。见[独立合同](docs/contracts/sealed-source-dto-audit-v1.md)及 [ADR0075](docs/adr/0075-read-only-sealed-dto-admissibility.md)。纯领域校验、只读应用收据和私有受信 M0 监督分层实现，真实结果须经过独立远端资格与完整回传验收。完整计账仍不授予状态、PIT、CASH 或研究资格；原预算不重置，模型暂停、M1关闭、外部真人复验 PENDING，ALPHA/HOLD 与 CURRENT132 保持。下方有日期的文字继续作为历史快照。

**2026-12-26 — 合成现货预检。** [PR153](https://github.com/Darrenus/tickwitness/pull/153) 已验收合并；本候选按 [R2-01b 原4h范围](docs/planning/spot-synthetic-preflight-2026-12-26.md) 新增 `inspect-spot-preflight`，检查原创合成 fixture 的原子分组、声明计账和五项精确单位谓词。见[使用指南与半个USDT最小单位示例](docs/spot-preflight.md)。它输出不可执行收据，不认证真实来源、重建状态或授予 CASH／研究资格；本候选自身的远端验证与验收以其 PR 记录为准。原预算不重置，模型暂停、M1关闭、外部真人复验 PENDING，ALPHA/HOLD 与 CURRENT132 保持。下方有日期的文字继续作为历史快照。

**2026-12-20 PR147兼容性与验收范围：** 用户已授权本候选与已接受 main0334266（含已合并PR139/140/143/145）检查兼容、必要修复、自身远端验证，通过后合并。见[本轮范围](docs/planning/pr147-main-compatibility-2026-12-20.md)。沿用R1-03b原4h：R1=10h accepted+4h selected+18h UNCOMMITTED=32h；通过并合并后的接受记录由PR147/#146及交接给出，不新增容量。S17=12h accepted+20h UNCOMMITTED；专项198h/质量90h不增加，actual effort UNMEASURED。十进制网格仅检查caller声明，不授予dataset/replay/Agent/source权限。原预算不重置，模型暂停、M1关闭、真人0/0PENDING、安全NOT_PERFORMED、ALPHA/HOLD及CURRENT132保持。下方有日期的待审/未合并措辞保留为历史快照；PR139现已接受合并。

**2026-12-20 兼容性处理范围：** 用户已授权先处理 [PR139](https://github.com/Darrenus/tickwitness/pull/139)，与已接受 main9dd6eb3（PR140/143/145）完成兼容性检查、必要修复和自身远端验证，通过后合并。见 [本轮范围](docs/planning/pr139-main-compatibility-2026-12-20.md)。S17-01沿用原12h，S17余20h未选择；R1保持10h accepted +4h selected（独立待审PR147）+18h UNCOMMITTED=32h，专项198h/质量90h预测不增加，actual effort UNMEASURED。PR147未纳入此次合并。原预算不重置，模型暂停、M1关闭、真人0/0 PENDING、安全NOT_PERFORMED、ALPHA/HOLD及CURRENT132保持。下方有日期的待审、未合并和选择文字保留为历史快照；本轮实际资格与合并结果由PR139和最新交接记录给出。

**2026-12-16 — Accepted main and next declared-grid preparation.** Owner-approved [PR140](https://github.com/Darrenus/tickwitness/pull/140), [PR143](https://github.com/Darrenus/tickwitness/pull/143) and [PR145](https://github.com/Darrenus/tickwitness/pull/145) are merged in dependency order; main9dd6eb3 retains their exact tested commits. [R1-03b/#146](docs/planning/r1-03b-decimal-grid-2026-12-16.md) selects4h from originalR1-03 for exact decimal tick/lot preflight. Its [contract](docs/contracts/decimal-grid-inspection-v1.md), ADR0071 and plan were separately published/read back before code. [Observed core results and original receipts](docs/planning/r1-03b-decimal-grid-result-2026-12-16.md) now record221 passing focused tests, strict typing and the actual installed CLI walkthrough; final PR qualification and owner acceptance remain separate. R1=10h accepted +4h selected +18h uncommitted=32h; no extra forecast. Source capture is still blocked on compatible rights, models paused, M1 disabled, external-human PENDING, ALPHA/HOLD and CURRENT132 unchanged. PR139 remains pending. Earlier dated candidate/unmerged wording below is historical and does not supersede this notice.

**2026-12-16 — R1-03a implemented: exact declared-unit inspection.** [Observed CLI results and original receipts](docs/planning/r1-03a-unit-inspection-result-2026-12-16.md) record the remote193-test core qualification; the candidate's own final PR checks and owner acceptance remain separate. [Issue144](https://github.com/Darrenus/tickwitness/issues/144) and its [frozen4h scope](docs/planning/r1-03a-unit-inspection-2026-12-16.md) advance source-independent preparation from originalR1-03, while its10h conversion andR1-02's12h remain uncommitted/blocked on sourceGO. R1=6priorselected+4preparation+22UNCOMMITTED=32h; overall198h unchanged. The new read-only CLI will inspect quantity/notional representation under caller declarations; it does not enable spot replay, source access, fees/funding or Agent access. Implementation and own remote qualification remain pending at selection; this candidate's PR records the actual result. PR143/140/139 remain independently unmerged; modelpaused, M1disabled, humanPENDING, no new market/native-diagnostic/AWS/release authority.

**2026-12-15 — R1-01 synthetic PASS; real source blocked.** [Actual two-case observations and returned original evidence](docs/planning/r1-01-feasibility-result-2026-12-15.md) include fee/balance conservation, genuine funding refusal and observed native Money rounding. [Paid-data pricing and permission evaluation](docs/planning/paid-market-data-evaluation-2026-12-15.md) now records the owner's willingness to assess a licensed source; no purchase, vendor contact or data access has occurred. The next bounded slice is [rights-first source feasibility and independent synthetic spot observations](docs/planning/r1-01-feasibility-2026-12-15.md), issue [#142](https://github.com/Darrenus/tickwitness/issues/142), within the original6h forecast. The intended OKX data use is NO_GO_SOURCE_LICENSE without a compatible grant; no market WS/REST/metadata is captured. A single manually admitted pinned native diagnostic uses original synthetic BTC/USDT CASH fixtures only; it does not add product spot support, qualify a real case, open M1 or complete external reproduction. Its actual result is recorded in its own PR/evidence, not inherited from earlier green builds.

This slice is stacked on unmerged [PR140](https://github.com/Darrenus/tickwitness/pull/140), while [PR139](https://github.com/Darrenus/tickwitness/pull/139) remains separate and unaccepted. Model execution stays paused, original budgets/history unchanged, external-humanPENDING, and no new release. The dated records below retain their historical scope.

**2026-12-15 — ALPHA / HOLD.** The proposed next product is a publicly downloadable local / single-owner self-hosted CLI, Python SDK and research Agent. The [replanned roadmap](docs/planning/real-workflow-release-replan-2026-12-15.md) prioritizes a real market-data / spot-accounting case, a bounded research assistant, and product isolation before a pinned public validation candidate. Formal Beta and stable adoption gates remain in place. This is a product-planning proposal with a narrowly bounded [qualification-driver companion #141](https://github.com/Darrenus/tickwitness/issues/141), not a product release or new research/model execution authorization.

[PR138](https://github.com/Darrenus/tickwitness/pull/138) is accepted; [PR139](https://github.com/Darrenus/tickwitness/pull/139) remains a separate pending adapter-contract candidate. Model execution remains paused; M1 is disabled, M2 unsupported, external-human reproduction 0/0 PENDING, and independent security review NOT_PERFORMED. Existing CURRENT132 handoff artifacts are unchanged. Earlier dated status and acceptance records below are historical; their pending/selected wording does not supersede this notice.

## Historical technical handoff records

[![Documentation](https://github.com/Darrenus/tickwitness/actions/workflows/docs.yml/badge.svg)](https://github.com/Darrenus/tickwitness/actions/workflows/docs.yml)
[![Engineering](https://github.com/Darrenus/tickwitness/actions/workflows/engineering.yml/badge.svg)](https://github.com/Darrenus/tickwitness/actions/workflows/engineering.yml)

Freeze a scoped quantitative research experiment, audit its replay accounting, and export independently verifiable evidence.

**Current status: ALPHA / HOLD; S17-01 adapter contracts explicitly selected; 0.2.0.dev0, 2026-12-15.** Darrenus accepted and merged [PR #138](https://github.com/Darrenus/tickwitness/pull/138) as `ecacfab9cfeafc91b5c396f35a28182368e59346`. Its source `9d9e1c0bdfca9232323fdf90ffeda84070e669b5`, actual CI `32f84e90d6a286bfec39f2b08ddd7eb272a181eb` and owner merge share tree `898ff169a22d4e3bd7c5a64e126f3fd1269c0c50`; its own 21 checks, eight actual runtime environments and package/log evidence are accepted. Source and merge authorship use Darrenus/noreply.

The owner has now explicitly selected [S17-01 / #49](docs/planning/s17-adapter-contracts-2026-12-15.md): versioned capability negotiation and a public contract suite for the existing adapter. The [contract](docs/contracts/replay-adapter-plugin-v1.md) and ADR0066 were published and exactly read back before implementation as `bbcc4ed18ba9cf02587bd2d6661c4937136b1362`. The core Python boundary is `tickwitness.adapter_contracts`; the qualification CLI uses an explicit trusted factory, checks adapter/engine/semantic pins and preserves the original result bytes. This development candidate's own checks and owner acceptance are recorded on its PR, independently of PR138. No second engine, automatic plugin loading or hosted execution is implied.

[Current beta-readiness and handoff](docs/beta-readiness.md) and [own-case onboarding](docs/user-onboarding.md) still select the accepted PR132 SDK artifacts under the [fixed handoff scope](docs/planning/s16-fixed-candidate-handoff-2026-12-03.md). PR129, PR110 and PR94 retain their historical identities. Take the actual consumer, inputs, README and commands from the same PR132 sdist and matching wheel; a later same-name build never replaces that candidate automatically.

[Sprint 17](docs/planning/sprint-17-status.md) has only the original #49 12h selected, with 20h UNCOMMITTED; #50/#51 are not selected. [Sprint 16](docs/planning/sprint-16-status.md) remains 15accepted + 5selected + 12UNCOMMITTED, and Sprint15 stays20accepted+14UNCOMMITTED. Forecasts are not measured effort. The original model campaign47166999241 remains FAIL:1/16 requests used,0 accepted actions/actor commands/grades, lost819B wire and unknown usage. Model execution stays paused; no refund/reset or unused15 re-admission. M1 remains disabled, real-human reproduction0/0/PENDING, independent securityNOT_PERFORMED and beta not open. Viewer/HTTP/MCP remainUNKNOWN/DEFER.

Earlier accepted SDK baseline: Darrenus merged [PR #132](https://github.com/Darrenus/tickwitness/pull/132), source `1cd2a56dc5a4af6c03876be8b57d023fabe3821d`, as `f76c4d0d90ee07550f3709e69f985d4066d77a93`. Source, actual CI `d193a66eed0e119d39dd0eaa403bc05e12d9e75a` and owner merge share tree `41cc4671e3ebe7561013b11bd0a5fd2d816958ad`. Its own natural A1 Engineering17/17 and PR20/20 passed, including24 layout regressions and four installed SDK profiles. The example refuses overlapping declared roots before Client/SDK calls; the public SDK contract and healthy-store idempotency are unchanged.

Earlier fixed recovery baseline: Darrenus merged [PR #129](https://github.com/Darrenus/tickwitness/pull/129), source `7ff23601fd465c404b35792d42f881e9d33597b7`, at 2026-12-03T09:25:34Z (17:25:34 Asia/Singapore) as `623cc18adc9fc04f6a0a2a1ac1b8b3faf0dfce3b`. Source, actual CI checkout `d5fe88743f3481e37f1a630c46c3949e709466aa` and owner merge share tree `a728f51b1e6dcef0244784fc736970c0ef173dd2`. Its own natural A1 Engineering **17/17** and PR **20/20** passed, with 74 new tests, four current recovery qualifications, six historical compatibility observations and complete source/package/original-log audits. The original #47 12h fixed-reference technical scope is complete. Earlier failures, UNKNOWN results and CLOSED evidence are preserved.

The [minimum recovery contract](docs/contracts/minimum-recovery-gate-v1.md)/[ADR0064](docs/adr/0064-minimum-reference-recovery-gate.md) were pushed and exactly read back as `0b7ae742184f0d624d89af4700dfe3a4a18e34c9` before implementation. Accepted PR129 checks current original records, coherent negative cases and the fixed released-format anchor using existing verifier calls, with an [incident guide](docs/incident-recovery.md). Its four profiles retained 8 completed restores and 4 post-publication durability UNKNOWN results; technical acceptance does not certify arbitrary user recovery or a production backup service.

The accepted [backup rehearsal contract](docs/contracts/dataset-backup-rehearsal-v1.md)/[ADR0063](docs/adr/0063-dataset-backup-rehearsal.md) were pushed and exactly read back as `287d92cb264b924fb2d95a6bd90ad7ebbe1a7699` before code. PR128 demonstrated actual SQLite backup, every physical manifest/CAS object and new-root restoration on fixed synthetic fixtures. Each profile kept12 expected refusals, a prepublish partial effect and postpublish durability UNKNOWN; only2of3restore publications were COMPLETED. This is not a product backup API, arbitrary user-data recovery service or beta/RPO/RTO qualification. See the [rehearsal runbook](docs/dataset-backup-rehearsal.md).

The accepted [finding readout contract](docs/contracts/finding-readout-v1.md)/ADR0058 were pushed and exactly read back as aeaa510 before implementation. Existing `verify-tagged-findings --format markdown` fully verifies all fourteen roles before presenting twelve bounded sections; default/explicit JSON receipts remain unchanged. Declared tagged budget is shown with consumed/remaining UNKNOWN, and content-only FINAL never implies authorship or human approval.

The accepted [Job journal quality companion #124](docs/planning/s15-journal-turnover-2026-11-29.md) preserves the actual Ubuntu native failure and unknown historical stat tuples. Contract0059 was separately frozen/read back before a genuine remote old-adapter RED (11failed/52passed); the same63 tests passed on the accepted source. A narrow readonly optional-journal instability refuses observation with existing conflict9; unsafe/writer/mandatory/otherIO remain3, with no observer SQL or automatic retry. Original control assertions/deadlines and feature forecast remain unchanged.

The accepted [finding refusal readout contract](docs/contracts/finding-refusal-readout-v1.md)/ADR0060 were published and exactly read back as53b5fb2 before implementation. `verify-tagged-findings --error-format text` opts into bounded human guidance, escaped JSON details and an explicit details-omitted fallback above16384bytes. Default JSON errors, successful output and exits stay unchanged. See the [handoff guide](docs/finding-readout.md). Earlier f80ffc2 results are historical; PR125 acceptance and its complete validation apply to source `66d7f8d377ee212f4bc68a96541562350d0986e6`.

[Reference-CI maintenance #126](docs/security/reference-ci-separation-2026-12-02.md) was accepted with PR125 after its own complete remote validation. That host correctly refused100opaque attachments among123loaded profiles before any command or load. Contract/ADR0061 were published and exactly read back as4cd86119b937d714b2482fce0e4dd9a1bb7b9f3d before this repair. The `reference-contracts` check passed405 actual source-fixture tests, with `host_qualification=NOT_RUN`, legacy GHA `NOT_QUALIFIED` and M1 disabled. The inactive old workflow and historical REFUSED remain preserved. Its4h forecast uses the original15h ongoing-quality reserve and leaves all feature remainders unchanged.

The accepted [Job-result refusal contract](docs/contracts/job-result-refusal-readout-v1.md)/[ADR0062](docs/adr/0062-readable-job-result-refusals.md) were actually pushed and exactly read back as `df20c2a9026a38fa991d52f30c348fccb807ecac` before implementation. Only `read-job-result --error-format text` presents the existing validated four-state refusal as bounded text; generic errors keep JSON and success keeps exact raw result bytes, including NOT_EVALUABLE. PR127's own remote validation and owner acceptance cover its source `2967308fa6578c5610c4a2af88ed8e928b32b482`. See the [Job-result reading guide](docs/job-result-readout.md); later candidates require their own evidence.

M1 remains disabled, security reviewerUNASSIGNED/NOT_PERFORMED, external-human0/0/PENDING and no activation window. CI and owner acceptance do not satisfy those human gates.

Earlier handoff overview (historical, before PR #116 acceptance; its S13-03 progress state is superseded by the current record above):

**Status: S13-02 bounded reference accepted; S13-03 review preparation in progress, `0.2.0.dev0`, 2026-11-27.** Owner-merged work through [PR #113](https://github.com/Darrenus/tickwitness/pull/113) includes persistent research evidence, bounded search, portable findings, confirmation access, prefix execution/state audits, local Jobs, original-budget replay/retry/ACK, cancellation and owned scratch recovery, [observed resources](docs/contracts/job-resources-v1.md), [reference-aware DatasetStore retention](docs/contracts/dataset-retention-v1.md), [bounded fault/recovery qualification](docs/contracts/dataset-fault-budget-v1.md), and the five-method [SDK v1 subset](docs/contracts/python-sdk-v1.md) sharing application services with CLI. #25–36 and companions #109/#112 are accepted. S12-02's [operator guide](docs/user-onboarding.md), [blank case record](docs/templates/onboarding-case-v1.md) and [dated recruitment gap](docs/planning/s12-02-recruitment-gap.md) are accepted as preparation, not human activation. S12-03's [compatibility contract](docs/contracts/sdk-compatibility-v1.md), real example execution and [versioned support](docs/support.md) are accepted. Owner accepted S13-01 through [PR #114](https://github.com/Darrenus/tickwitness/pull/114). S13-02 first pushed the [bounded remote reference contract](docs/contracts/restricted-reference-v1.md), then implemented the internal control backend and fixed synthetic qualification. The [fixed EC2 v3 result and completed historical readback](docs/security/ec2-reference-recovery-v3-evidence-2026-11-27.md) record 24 actual PASS controls, cumulative 45 technical admissions, an expired original handoff with no ACK, and separately completed read-only evidence recovery. The [earlier GHA refusal](docs/security/restricted-reference-evidence-2026-11-19.md) remains a failed historical result. Owner explicitly accepted source `89e12eb`, and [PR #115](https://github.com/Darrenus/tickwitness/pull/115) merged as `40aede3`; [the acceptance record](docs/security/s13-02-owner-review.md) retains the disclosed nonrequired legacy refusal. [S13-03 review and capability-degradation preparation](docs/security/s13-03-review-and-degradation.md) is in progress, with a separate [adoption observation snapshot](docs/planning/s13-03-adoption-observation-2026-11-27.md). Product M1 stays disabled; independent human security review is NOT_PERFORMED. Source regression, reference qualification and owner acceptance remain separate gates. Historical qualifications remain in the [Sprint 9](docs/planning/sprint-09-status.md), [Sprint 10](docs/planning/sprint-10-status.md), [Sprint 11](docs/planning/sprint-11-status.md), [Sprint 12](docs/planning/sprint-12-status.md) and [Sprint 13](docs/planning/sprint-13-status.md) records. External-human reproduction remains pending.

[S10-01](docs/contracts/job-lifecycle-v1.md) provides persistent local Jobs for read-only comparison. [S10-02a recovery](docs/contracts/reduction-attempt-recovery-v1.md) independently reaudits consumed original attempts and existing final receipts. [S10-02b native Jobs](docs/contracts/native-reduction-jobs-v1.md) give the coordinator sole research-write authority: durable original-slot association, path-free native computation, independent result audit and publication fencing. [S10-02c followups](docs/contracts/job-followups-v1.md) add explicit idempotent retry and separate Job acknowledgment with shared original-ledger lineage. Committed outcomes are reverified without execution; actual retry consumes a new original slot from the frozen origin. [S10-03 controls](docs/contracts/job-controls-v1.md) implement cancellation, admission deadlines, worker limits and owned scratch recovery; complete checkpoints, source-claim verdicts, causal attribution and minimum-counterexample certification remain outside these operations' authority.

External human attempts remain **0 / PENDING**, and [#24](https://github.com/Darrenus/tickwitness/issues/24) remains open. CI, AI review and owner acceptance do not satisfy that gate. The old PR94 handoff remains intact, and no new release is authorized. The [technical preview v0.1.0a1](https://github.com/Darrenus/tickwitness/releases/tag/v0.1.0a1) remains the published preview.

Start with the [quickstart](docs/quickstart.md), [task-specific support matrix](docs/support.md), and [preview notes](docs/releases/0.1.0a1.md). The core install can verify the supplied synthetic evidence without an engine or GPU. Native replay is a separate optional installation. Run compute in a remote Linux environment or CI; Colab is suitable for temporary qualification, while persistent collection and long-lived services require their own deployment validation.

The current trust boundary is **M0 trusted owner with qualified built-in profiles**. Registered Python source is not executed. The fixed internal EC2 reference is QUALIFIED_REFERENCE_ONLY; product M1 remains unavailable and has no SDK/CLI/Job admission integration; M2 hosted or collaborative service requiring independent user/tenant permissions is unsupported. Process supervision, test guards, hashes and resource observations do not supply a malicious-code sandbox. A single trusted owner on a remote machine still uses the M0 model; see the [file, network, resource and known-gap matrix](docs/contracts/execution-trust-v1.md#three-mode-matrix).

TickWitness 将研究声明、行情证据、执行假设和反例联系起来，帮助研究员回答：**什么有依据的假设变化会使结论翻转，如何复现，下一步需要采集什么证据？**

The initial product is a local-first research verification toolkit for quantitative developers and researchers. It will integrate an existing replay engine rather than build a trading system. Observation-compatible interpretations and counterfactual stress scenarios have separate semantics. A bounded search which finds no counterexample is not a proof of robustness.

## Read the plan

| Document | Purpose |
| --- | --- |
| [Quickstart](docs/quickstart.md) | Clean installation, synthetic replay and portable offline verification |
| [Exact synthetic CASH inspection](docs/spot-cash.md) | Inspect fee-inclusive funding, immutable partial settlement, duplicate handling and EOF locks |
| [Python SDK](docs/python-sdk.md) | Versioned data/declaration/development-read subset and an independent installed consumer |
| [Current candidate and beta readiness](docs/beta-readiness.md) | Exact accepted build, task/environment support and human-dependent ALPHA/HOLD decision |
| [Own-case onboarding](docs/user-onboarding.md) | Supported route selection, pinned accepted artifacts, consent and actual-operation records |
| [Current recruitment gap](docs/planning/s12-02-recruitment-gap.md) | Empty actual case register, verified counts and unresolved human-participation evidence |
| [Versioned support](docs/support.md) | Fixed 0.1 publication, current 0.2 SDK/CLI scopes, evidence layers and self-service recovery |
| [Execution trust model](docs/contracts/execution-trust-v1.md) | Current M0 controls, disabled M1 requirements, unsupported M2, threat register and enablement gates |
| [Restricted reference contract](docs/contracts/restricted-reference-v1.md) | Selected remote environment, concrete limits, actual-host evidence and fixed negative qualification; M1 product admission disabled |
| [Actual EC2 evidence](docs/security/ec2-reference-recovery-v3-evidence-2026-11-27.md) | Fixed 24-control PASS and closed historical retrieval; failed original ACK handoff retained |
| [S13-02 owner acceptance](docs/security/s13-02-owner-review.md) | Accepted bounded revision and actual merge, retained limits and original review inputs |
| [Sprint 13 status](docs/planning/sprint-13-status.md) | Actual model acceptance, reference qualification and separate review/human gates |
| [Sprint 14 status](docs/planning/sprint-14-status.md) | Accepted baseline and selected inspection slices, uncommitted capacity and deferred transport demand |
| [0.1.0a1 preview notes](docs/releases/0.1.0a1.md) | Candidate artifacts, release gates and known limitations |
| [Scenario workflow](docs/scenarios.md) | Validate declarations, execute budgeted stress, re-audit baseline/scenario pairs and locate trace changes |
| [Queue workflows](docs/queues.md) | Verify gross flows, execute both models with one budget, and inspect paired semantics without promoting sensitivity to a finding |
| [Conserved tagged queue contract](docs/contracts/tagged-queue-v1.md) | Freeze a separate conditional claim and total-depth projection, partition trades once, and mark inventory before administrative cleanup |
| [Portable tagged pair evidence](docs/contracts/tagged-pair-evidence-v1.md) | Export both committed witnesses, relocate the sealed closure and independently re-audit with core only |
| [Frozen tagged finding authority](docs/contracts/tagged-findings-v1.md) | Freeze a separate scoped report authority, issue deterministic findings and verify the full fourteen-role closure with core only |
| [Frozen search candidate plans](docs/contracts/search-plan-v1.md) | Reproduce grid/random proposals, preserve duplicate and rejection decisions, and recheck the actual development source |
| [Persistent candidate execution](docs/contracts/search-execution-v1.md) | Run eligible candidates against the original shared budget and re-audit their dispatch/attempt/outcome links with core only |
| [Supervised campaign budgets](docs/contracts/campaign-budgets-v1.md) | Freeze evaluation, execution-time and managed-payload limits; stop explicitly and preserve committed results |
| [Scoped search findings](docs/contracts/search-findings-v1.md) | Freeze a separate stress criterion and re-audit exact witnesses, coverage, budget stops and unknown cases |
| [Legal reduction inputs](docs/contracts/reduction-input-v1.md) | Preserve the full necessary prefix, shrink supported parameters and independently recompute prepared inputs without replay authority |
| [Budgeted prefix execution](docs/contracts/reduction-execution-v1.md) | Replay from the original snapshot, preserve incomplete EOF state and inspect committed account/order/pending evidence without another attempt |
| [Bounded local reduction](docs/contracts/reduction-search-v1.md) | Owner-accepted seven-to-four-event reduction with three-valued preservation, immutable cancellation/stop evidence and original shared budget |
| [Original/reduced evidence comparison](docs/contracts/reduction-comparison-v1.md) | Owner-accepted read-only comparison, canonical export verification and Markdown review |
| [Sprint 9 status](docs/planning/sprint-09-status.md) | Preparation, actual execution and local reduction acceptance gates |
| [Durable local Jobs](docs/contracts/job-lifecycle-v1.md) | Coordinator-owned state, independent Job attempt, worker heartbeat, failure diagnosis and verified comparison results |
| [Read-only attempt recovery](docs/contracts/reduction-attempt-recovery-v1.md) | Frozen-input and original-ledger revalidation; inspect consumed attempts and recover committed final manifests without replay |
| [Managed native reduction Jobs](docs/contracts/native-reduction-jobs-v1.md) | Original-budget admission, coordinator-only publication and independent native result audit |
| [Sprint 10 status](docs/planning/sprint-10-status.md) | Managed comparison implementation review; retry and cancellation remain separate gates |
| [Development entry point](docs/development.md) | Locked environment, local checks, package build and current limitations |
| [Data import guide](docs/data-import.md) | Executable import/inspect workflow, format, limits, and trust boundaries |
| [Frozen protocol guide](docs/research-protocols.md) | Bind actual data/source, seal a declaration, read development data and verify confirmation denial |
| [Complete evidence workflow](docs/evidence-workflow.md) | Run import → v2 freeze → budgeted replay → export → portable offline verify |
| [Replay adapter plugin v1](docs/contracts/replay-adapter-plugin-v1.md) | Explicit capability/version negotiation and reusable core result contracts; trusted local provider only |
| [Sprint 17 status](docs/planning/sprint-17-status.md) | Selected #49 scope, frozen contract, own validation and unchanged gates |
| [Bounded replay guide](docs/replay.md) | Install the optional engine, qualify a sealed dataset, inspect trace/completeness and compare results |
| [Replay baseline](docs/research/sprint-03-replay-baseline.md) | Ten independent runs, original timings, golden trace and controlled input difference |
| [Engine selection](docs/research/engine-selection.md) | Limited integration decision, partial-fill evidence, timing and queue restrictions |
| [Sprint 1 status](docs/planning/sprint-01-status.md) | Evidence-based progress and remaining external dependencies |
| [Sprint 2 status](docs/planning/sprint-02-status.md) | Implemented data scope and unresolved research/selection gates |
| [Sprint 3 status](docs/planning/sprint-03-status.md) | Adapter, trace and baseline progress with remaining research execution gates |
| [Sprint 4 status](docs/planning/sprint-04-status.md) | Accounting audit, executable protocol, evidence packaging and remaining preview gates |
| [Engine feasibility comparison](docs/research/engine-comparison.md) | Version-fixed synthetic spike evidence and unresolved selection gates |
| [Product strategy](docs/product/product-strategy.md) | Users, workflows, scope, differentiation, product outcomes |
| [Discovery and adoption](docs/product/discovery-and-adoption.md) | User validation, experiments, ecosystem, adoption gates |
| [DDD domain model](docs/architecture/domain-model.md) | Ubiquitous language, bounded contexts, aggregates, invariants |
| [System design](docs/architecture/system-design.md) | Modules, runtime, data flows, APIs, execution and recovery |
| [Architecture decisions](docs/architecture/decisions.md) | Initial decisions and explicit reconsideration triggers |
| [Roadmap](docs/planning/roadmap.md) | 24 two-week Sprints, release gates, capacity assumptions |
| [Sprint backlog](docs/planning/sprint-backlog.md) | Stories, dependencies, acceptance criteria and deliverables |
| [GitHub execution index](docs/planning/github-backlog.md) | Links to 24 planned Sprint milestones and 72 story issues |
| [Agile working agreement](docs/planning/working-agreement.md) | Refinement, Definition of Ready/Done, review and change control |
| [Requirements traceability](docs/planning/traceability.md) | Domain rules and product goals mapped to stories and release evidence |
| [Quality and research validation](docs/quality/quality-strategy.md) | Research correctness, verification matrix and release gates |
| [DatasetStore backup rehearsal](docs/dataset-backup-rehearsal.md) | Selected bounded backup/new-root restore experiment and failure evidence; own verification pending |
| [Security and operations](docs/operations/security-and-operations.md) | Isolation, supply chain, observability, backups and response |
| [Sources](docs/references.md) | Primary references and evidence boundaries |

## Development status

The planning horizon assumes one full-time human maintainer supported by AI tools. Two-week iterations and milestone gates control scope; dates are forecasts, not promises. The early CLI release is a usable incremental product, while v1.0 requires external replication, operational evidence, compatibility guarantees, and maintenance readiness.

The current [milestones](https://github.com/Darrenus/tickwitness/milestones) and [issues](https://github.com/Darrenus/tickwitness/issues) track the plan and actual progress separately. Data sealing, limited engine selection and frozen declarations are accepted; user discovery and the full trial lifecycle remain open while independent replay engineering proceeds. The later schedule remains a forecast.

For development, install uv 0.12.13 and use the locked Python environment:

```sh
make sync
make check
make build
```

To export the planning source as machine-readable JSON without modifying GitHub:

```sh
uv run --locked python scripts/export_backlog.py
```

The CLI includes `freeze-experiment`, `replay-protocol`, `inspect-attempt`, `inspect-run`, `export-evidence`, and `verify-evidence`, alongside the earlier data/protocol/replay commands. Development-only `validate-scenario` remains a read-only input check with `execution_approved=false`. Separate `run-scenario` persists intent before native execution and consumes the original protocol's attempt budget; `inspect-scenario-run` recomputes its view and accounting without replay. `compare-scenario-runs` re-audits two committed runs, validates their shared source/model, and reports exact metric differences plus raw and business trace changes. It consumes no attempt and makes no global earliest-cause or baseline-claim verdict. Scenario receipts are distinct from baseline claim observations and cannot enter baseline evidence-bundle v1. V1 declarations remain non-executable; v2 binds the supported built-in profile and development-only policy. Failed or interrupted attempts consume budget, and ambiguous fee models produce no claim truth. Verification does not authenticate an author or audit a complete historical trial ledger. The remaining architecture is a proposed target.

## Contribute

Start with [CONTRIBUTING](CONTRIBUTING.md). Report product defects with the defect template and propose domain or interface changes with the RFC template. Research results must distinguish observed data, modeled assumptions, empirical search results, and formal guarantees.

## License and data

TickWitness is licensed under [Apache-2.0](LICENSE), selected by the owner on 2026-10-25. Dependency and dataset rights require separate records. No third-party market dataset is redistributed in this planning baseline.
