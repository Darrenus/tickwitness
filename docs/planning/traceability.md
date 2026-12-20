# TickWitness 需求与验收追踪

**2026-12-20 PR147兼容性与验收范围：** 用户已授权本候选与已接受 main0334266（含已合并PR139/140/143/145）检查兼容、必要修复、自身远端验证，通过后合并。见[本轮范围](pr147-main-compatibility-2026-12-20.md)。沿用R1-03b原4h：R1=10h accepted+4h selected+18h UNCOMMITTED=32h；通过并合并后的接受记录由PR147/#146及交接给出，不新增容量。S17=12h accepted+20h UNCOMMITTED；专项198h/质量90h不增加，actual effort UNMEASURED。十进制网格仅检查caller声明，不授予dataset/replay/Agent/source权限。原预算不重置，模型暂停、M1关闭、真人0/0PENDING、安全NOT_PERFORMED、ALPHA/HOLD及CURRENT132保持。下方有日期的待审/未合并措辞保留为历史快照；PR139现已接受合并。

**2026-12-20 兼容性处理范围：** 用户已授权先处理 [PR139](https://github.com/Darrenus/tickwitness/pull/139)，与已接受 main9dd6eb3（PR140/143/145）完成兼容性检查、必要修复和自身远端验证，通过后合并。见 [本轮范围](pr139-main-compatibility-2026-12-20.md)。S17-01沿用原12h，S17余20h未选择；R1保持10h accepted +4h selected（独立待审PR147）+18h UNCOMMITTED=32h，专项198h/质量90h预测不增加，actual effort UNMEASURED。PR147未纳入此次合并。原预算不重置，模型暂停、M1关闭、真人0/0 PENDING、安全NOT_PERFORMED、ALPHA/HOLD及CURRENT132保持。下方有日期的待审、未合并和选择文字保留为历史快照；本轮实际资格与合并结果由PR139和最新交接记录给出。

2026-12-16 current selection: [R1-03b/#146](r1-03b-decimal-grid-2026-12-16.md) selects4h exact decimal-to-declared-tick/lot inspection from originalR1-03=14h: accepted03a4h + selected03b4h + source-blocked/uncommitted6h. PR140/143/145 are accepted and merged into main9dd6eb3; PR139 remains independently pending. R1=10h accepted +4h selected +18h UNCOMMITTED=32h (12h capture +6h conversion); specialized198h/quality90h forecasts unchanged, actualeffortUNMEASURED. Real-sourceNO_GO, R2NOT_READY, modelpaused, M1disabled, external-human0/0PENDING and CURRENT132 unchanged. This preparation is not business-gate completion or source/replay/Agent authority.

2026-12-16 current selection: [R1-03a/#144](r1-03a-unit-inspection-2026-12-16.md) advances4h exact declared-unit/domain+read-onlyCLI preparation from originalR1-03=14h. Remainingconversion10h andR1-02capture12h stayUNCOMMITTED and source-blocked; R1=6priorselected+4prep+22UNCOMMITTED=32h, specialized198h not increased, actualeffortUNMEASURED. Prior dated sourceNO_GO/nativePASS and unmergedPR143/140/139 remain scoped historical records. No fee/funding/replay/source/Agent/M1/release grant or budget reset.


**2026-12-15 R1-01 已选择，结果待自身证据：** 用户继续选择原6h [来源许可与独立现货可行性切片](r1-01-feasibility-2026-12-15.md)／[#142](https://github.com/Darrenus/tickwitness/issues/142)。OKX 按当前公开产品／Agent用途为 NO_GO_SOURCE_LICENSE，市场API／WS／metadata请求为0；单独安排有界、手动且唯一准入的合成 CASH 探针，不表示真实行情、产品 BTC 支持、R1-02 或 R2 Ready。R1原32h=6selected＋26UNCOMMITTED，原198h不增；旧容量和协议不挪用。本候选显式依赖仍未合并的PR140/source260，PR139独立未接受；不自动合并、恢复模型、启用M1或发行。旧日期状态按历史保留。

本slice追踪：source eligibility → dated primary-source matrix／NO_GO；native API → 原创synthetic C01/C02、预登记Q/B假设及单次远端报告；admission/resources → 完整GitHub registry、真实source与shared60s／CPU／AS／files记录。三者不合并为产品GO，具体原件由本slice PR和其实际远端制品索引。

**2026-12-15 前瞻重规划（PROPOSED）：** owner 已选择公开下载的本地／单 owner 自托管 CLI、SDK 与研究 Agent。当前提议按 [真实案例 → 研究 Agent → 产品隔离与公开候选](real-workflow-release-replan-2026-12-15.md) 重排未执行工作；该文档定义 R1–R6 的滚动预测、与原父项的映射及发布门，不在旧计划之上叠加全部承诺。产品范围本次只计划，另有 [#141](https://github.com/Darrenus/tickwitness/issues/141) 有界取消资格脚本伴随维护，见新计划独立质量记账；PR138 已接受，[PR139](https://github.com/Darrenus/tickwitness/pull/139)仍独立待接受。旧冻结范围、预算、失败与 CLOSED 原件不改；模型暂停、M1 关闭、外部真人 PENDING。以下日期状态保留为历史，后续执行顺序以经接受的新计划为准，未选工作不得自动开始。

| 新目标（均为规划） | 责任／工作包 | 应补验收证据 |
| --- | --- | --- |
| 真实行情与现货案例 | 观测／回放／研究，R1–R2 | 来源映射、BTC／USDT 守恒、合法窗口、固定 CLI 复验；第一方案例不计外部采用 |
| 产品研究 Agent | 应用／执行／证据，R3–R4 | 真实模型工具 trace、显式预算、拒绝与可核对报告、手工对照；旧盲测不替代 |
| 产品隔离与公开候选 | 执行／维护，R5–R6 | 应用准入、具体主机／限额、实际正负例、独立人类复核、安装与产物链 |
| Beta 与稳定采用 | 产品验证／原 S21–S24 | 3／2 激活、2 位各自满 30 天观察及窗口内自发第二个不同研究、维护门；未满足继续候选 |

**2026-12-15 S17 selection snapshot:**

2026-12-15，Asia/Singapore，当前明确选择：[PR138](https://github.com/Darrenus/tickwitness/pull/138)已接受并合并为ecacfab9cfeafc91b5c396f35a28182368e59346，source9d9／实际CI32f同tree898，自身21项检查通过。Owner随后明确选择[S17-01／#49插件契约](s17-adapter-contracts-2026-12-15.md)原12h；[S17状态](sprint-17-status.md)记录先冻结bbcc4ed再实现、12selected＋20UNCOMMITTED。该显式技术选择覆盖下方历史“不自动S17”的前瞻停止安排，不把S16全部记Done；原campaign FAIL、模型暂停、M1关闭、真人PENDING、旧研究预算及CURRENT132均保持。S17-02／03未选择；当前实现、自身验证与owner接受按其实际PR记录。

2026-12-03 已接受的固定SDK交接基线：[PR132](https://github.com/Darrenus/tickwitness/pull/132)由Darrenus于13:33:10Z（21:33:10 Asia/Singapore）实际合并为 `f76c4d0d90ee07550f3709e69f985d4066d77a93`。其source `1cd2a56dc5a4af6c03876be8b57d023fabe3821d`、实际CI `d193a66eed0e119d39dd0eaa403bc05e12d9e75a` 与owner merge同tree `41cc4671e3ebe7561013b11bd0a5fd2d816958ad`。自身20检查／Engineering47094795283自然A1的17作业、focused24、四档实际SDK／类型资格、两实际包及17原日志／380成员ZIP均已核验并接受；#131实现已实际CLOSED/completed。PR130只接受#48原首3h交接准备；PR128＋PR129已完成#47原12h固定参考技术范围，不自动追加02c。旧CLOSED材料保留，不回写。

当前S16-03b／[#134](https://github.com/Darrenus/tickwitness/issues/134)仍由原#48余5h承接，先冻结[合同](../contracts/agent-blind-reproduction-v1.md)48ed950再实施。CURRENT132固定SDK交接及129／110／94历史保持；框架PR135与诊断PR136已接受。原实际BigModel run47166999241/attempt1仍FAIL：1/16请求、0有效action／主体命令／grade，usage UNKNOWN，双条件资格未完成。2026-12-15，Asia/Singapore，[PR137](https://github.com/Darrenus/tickwitness/pull/137)已由Darrenus接受并实际合并为 `21bb189336f1eca5b09b1ad6a7dc09b774628eb9`；source `2ae17e3cac68ae4f182d2c71f3278673351ef952`、实际CI `14f9360bfcf23a340b07800e000523ffc25ee2ad` 与owner merge同tree `f0419e44147765278f958d7518488878538885a5`，自身21项检查SUCCESS。按[暂停合同](../contracts/agent-model-execution-hold-v1.md)完成的入口保护继续在Key／Budget／输出根／HTTP／容器前固定拒绝；有限reader与显式driver revision修复也已取得自身实际资格。原15个未使用请求不重置为新一轮。

当前只在原#48余5h中的证据／决定范围完成[停止决定收口](s16-agent-blind-stop-decision-2026-12-15.md)。追加的 `execution NO_GO` 是维护者决定，不是campaign observation的新状态，也不覆盖原FAIL。本次文档候选的验证与owner接受由其PR实际结果分别记录，不继承PR137绿色。

历史证据按发生时保留：[SDK布局范围](s16-sdk-consumer-layout-2026-12-03.md)先冻结07cee68；[RED47093493197](https://github.com/Darrenus/tickwitness/actions/runs/47093493197)在source `9f0bac3eeb820a56f11d2f15ffd764a1cef4fcc0` 实得原22项17FAIL/5PASS，两main旧实现exit0在input新增存储，后续baseline作业刻意取消；这些失败／取消不改成通过，不把132新增两边界追记为旧RED。PR130原首3h以5de2f4f先冻结后接受，14个实际A1成功＋3个A2实际执行及初次基础设施失败继续保留，详见[S16状态](sprint-16-status.md)。

当前决定 **ALPHA / HOLD**。S16功能原32h = 15h accepted + 5h selected + 12h UNCOMMITTED（#46原12h），原#48余5h显式重定向此spike，没有新增容量或stable parent。#131原4h维护预测已闭合，不给新spike重复借用；actual effort为UNMEASURED。owner新技术方向前瞻覆盖旧无真人不做工程的安排，但#46/#48/#24仍OPEN，真人0/0/PENDING、3/2激活、非作者人类流程、30day复用与独立安全不被Agent补数。S15原34h = 20h accepted + 14h UNCOMMITTED，不挪用。M1 DISABLED/not integrated，M2unsupported，安全UNASSIGNED/NOT_PERFORMED；原协议预算和已提交历史保持，不自动S17。以下旧日期状态按历史保留，以本段当前范围为准。


状态：滚动维护，2026-11-28 Asia/Singapore。以下是产品目标、领域规则、故事与目标验收证据的映射，不表示整行能力已实现。实际工程状态见各Sprint记录、[已接受SDK与接入状态](sprint-12-status.md)、[执行信任与隔离状态](sprint-13-status.md)及GitHub Issues。规则定义以[领域模型](../architecture/domain-model.md)及[质量策略](../quality/quality-strategy.md)为准。

| 用户目标或质量规则 | 领域责任 | 首批故事 | 发布证据 |
| --- | --- | --- | --- |
| 对研究问题形成统一语言 | 研究契约 / 实验注册 | S01-03、S02-03 | 真实问题记录、命题/协议边界、正反及未知案例 |
| 不伪造接收时点和缺失历史 Q-01/Q-02 | 数据证据 | S02-01、S03-01 | snapshot/delta/缺口/未知时间夹具和拒绝路径 |
| 不覆盖原始证据 Q-08 | 数据证据 / 证据包 | S02-02、S04-02 | 幂等导入、崩溃边界、哈希和完整性验证 |
| 离线缺件可定位且不改变原件 | 证据 / infrastructure reader / CLI | S14-01 | [baseline合同](../contracts/baseline-evidence-diagnostics-v1.md)／ADR0052、[S14状态](sprint-14-status.md)：首8h随PR117/source09→merge484实际接受；原code/exit3/回执及拒绝保留，父项余4h随PR122接受后#40 CLOSED；不继承到后续head |
| 检查错误可关联真实请求与依赖 | CLI driving adapter / 既有应用读取服务 | S14-02 | [检查上下文合同](../contracts/inspection-absence-context-v1.md)／[ADR0053](../adr/0053-inspection-absence-context.md)：先冻结64cca6f；02a已随PR118/source3e→mergefcbb接受，六lookup/code4/读取顺序/unfinalized预算保持；SDK不扩 |
| Job结果拒绝能关联已校验的持久状态 | CLI driving adapter / 原Job读取服务 | S14-02 | [Job拒绝合同](../contracts/job-result-refusal-context-v1.md)／[ADR0055](../adr/0055-job-result-refusal-context.md)：先冻结3b0eccf；02b只在full get后给四状态上下文，code9/原message/成功字节不变；get与第二result未知路线不重分类；PR120/sourcec218→merge06fe自身17job已接受，#41 CLOSED |
| Tagged-pair离线缺件能定位且不误分类其他caller | 证据 / infrastructure reader / CLI | S14-03 | [合同](../contracts/tagged-pair-missing-object-diagnostics-v1.md)／[ADR0056](../adr/0056-tagged-pair-missing-object-diagnostics.md)：先冻结3b668204；真实declared leaf stat/open ENOENT与结构/其他IO区分；verify唯一投影，实际issue caller泛型；原8h随PR121/source144db→mergee34实际接受，自身17/17/402focused/117installed，#42 CLOSED |
| Finding缺件能定位且不误表发布状态 | 证据 / infrastructure reader / CLI | S14-01 | [合同](../contracts/tagged-finding-missing-object-diagnostics-v1.md)／[ADR0057](../adr/0057-tagged-finding-missing-object-diagnostics.md)：先冻结75e1772；verify-only14role context，实际issuer发布后泛型3并保留output；原预算/回执及其他profiles不变；PR122/sourceab16→merge621已接受，自身17/17，#40 CLOSED |
| 已验真finding可阅读交接 | 应用内部投影 / CLI renderer | S15-01 | [合同](../contracts/finding-readout-v1.md)／ADR0058先冻结aeaa510；只读完整验真一次、固定12block/安全64KiB Markdown、原JSON及拒绝保留；预算消耗/剩余UNKNOWN；PR123/source55ce→merge3b47自身17/17、139focused／36installed后接受，#43余6未承诺 |
| 核验拒绝可直接阅读且不改变机器语义 | CLI driving adapter / bounded text renderer | S15-02 | [合同](../contracts/finding-refusal-readout-v1.md)／ADR0060先冻结53b5fb2；#44首6h显式--error-format text，仅既有typed映射、原exit／默认JSON／成功字节保持，安全JSON details与16KiB整体显式省略fallback；source66自身最新17／20checks和35installed后随PR125接受，不虚构取消或真人完成 |
| Job读取拒绝与研究不可评价能分开阅读 | CLI driving adapter / pure bounded renderer | S15-02b | [合同](../contracts/job-result-refusal-readout-v1.md)／ADR0062先冻结df20c2a；#44原剩余6h，仅既有JobResultNotSucceededError显式text，四状态为过去validated snapshot，generic仍JSON／成功raw与NOT_EVALUABLE不变，16KiB整体有界；复用原Catalog恰好4added reads/child15s，非shared90s；PR127/source296→merge42dd自身自然17job／20checks、370focused／16installed后接受，#44 CLOSED |
| 可稳定读取Job而不认证变动journal | infrastructure safe metadata / existing Job reader | S15持续质量 companion#124 | [合同](../contracts/job-journal-turnover-conflict-v1.md)／ADR0059先冻结ecefcbc；旧adapter真实RED11/52后相同63GREEN，heldREG0+named新REG1精确gate只拒绝为9，unsafe/写/mandatory/其他IO保持3；不改控制窗口或预算，PR123自身17/17后接受，#124 CLOSED |
| 日常源码回归不冒充真实主机资格 | 交付CI / infrastructure政策与资格决策 | S15持续质量 companion#126 | [合同](../contracts/reference-ci-separation-v1.md)／ADR0061先冻结4cd86119；旧GHA100/123opaque的严格REFUSED保持，旧自动真实资格工作流移至inactive归档；source66自身405项reference-contracts及完整20checks后随PR125接受；host_qualification=NOT_RUN，旧GHA NOT_QUALIFIED／M1关闭 |
| L2解释与新增压力分开 Q-03/Q-04 | 研究契约 / 反例搜索 | S05-01、S05-02、S06-01 | 场景类别合法性、同观测解释配对与未知边界 |
| 不把失败当反例或未发现 Q-05/Q-12 | 判定 / 作业 | S06-02、S07-02、S07-03、S10-03 | execution_status / scoped findings / completeness 三字段与负例 |
| 反例可以定位和复验 Q-06 | 回放 / 证据 | S03-02、S05-03、S08-01 | 首次分歧、输入订单账本、独立 verifier receipt |
| 缩减不改变原研究条件 Q-07/Q-11 | 搜索 / 回放 | S09-01、S09-02、S09-03 | [S09状态](sprint-09-status.md)：01a准备与01b原预算回放／terminal投影审计已接受；02有限局部缩减与独立false数值保持判定实现中，cooperative取消不扩大原预算；当前不支持checkpoint |
| 探索和确认有透明账本 Q-09/Q-10 | 实验注册 | S02-03、S07-01、S08-02 | 所有attempt、暴露继承、固定确认窗口和声明范围 |
| 长任务可控和可恢复 | 作业 / coordinator | S10-01、S10-02、S10-03 | 崩溃、重试、fencing、取消与资源限制演练；[journal质量companion](s14-02a-job-journal-2026-11-28.md)保留先冻结623／真实RED与早期失败，窄fix以34项及完整17job随PR118接受，#119关闭；期限、预算与执行权限不变 |
| 数据与策略不越过信任边界 | 导入 / 执行 / 入口；infrastructure与运维边界 | S02-01、S04-02、S13-01–S13-03 | [执行信任合同](../contracts/execution-trust-v1.md)／[ADR0044](../adr/0044-explicit-execution-trust-boundaries.md)、[S13状态](sprint-13-status.md)：M0仅现有已资格内置profile；[固定EC2 v3参考](../security/ec2-reference-recovery-v3-evidence-2026-11-27.md)24PASS／累计45、独立只读readback CLOSED，仅QUALIFIED_REFERENCE_ONLY；M1产品未集成／DISABLED，M2托管权限边界不支持。PR115接受内部参考，PR116接受[S13-03审阅／降级](../security/s13-03-review-and-degradation.md)及[采用观察](s13-03-adoption-observation-2026-11-27.md)准备；独立人类门未完成，缺证保持关闭 |
| 接入现有工作流 | 应用服务 / CLI / SDK | S04-01、S12-01、S12-02 | [已接受SDK与接入状态](sprint-12-status.md)、[自有案例流程](../user-onboarding.md)及[实际招募缺口](s12-02-recruitment-gap.md)；材料与技术成功不冒充真人激活 |
| SDK兼容与自助接入 | SDK driving adapter / 共享应用服务 / 质量 | S12-03 | [兼容合同](../contracts/sdk-compatibility-v1.md)、具名文档实际安装执行、SDK/CLI未知字段拒绝与开放参数保留、[分层支持矩阵](../support.md)；四档SDK新资格不继承历史绿色 |
| 闭合DatasetStore可从实际备份恢复 | infrastructure／运维演练，不新增领域或公开API | S16-02 | [冻结合同](../contracts/dataset-backup-rehearsal-v1.md)／ADR0063先以287d92cb实际push/readback；首6h随PR128/sourceD64→mergeDD接受，自身17／20checks、四档B01–B08及原3254文件字节保留核验通过；发布后UNKNOWN没有升级为恢复成功 |
| 最小恢复证据可判定且历史格式不被静默覆盖 | 运维一致性检查／兼容资格，不授予研究或恢复权限 | S16-02 | [合同](../contracts/minimum-recovery-gate-v1.md)／ADR0064先以0b7ae742实际push/readback；原余6h已随PR129/source7ff→merge623接受，自身17/20、四根G01–G06与六历史观察、原6382文件及包/原日志均核验，#47原12h技术范围完成；真人与beta门独立 |
| 参与者可辨识匹配候选与支持路线 | 维护者交接／人工就绪度记录，不新增执行域 | S16-03 | 原#48首3h[范围](s16-beta-preparation-2026-12-03.md)先以5de2f4f冻结；PR130当时分离PR129／PR110／PR94，source970→merge7da、实际CI dcfde同tree194f，自身20检查后接受。CURRENT132选择另列#131维护收尾，不重计#48；当时余5h未选择，现由下方S16-03b显式重定向，真人与beta门未完成 |
| 示例的误配输出不在声明输入树写入 | 示例 driving adapter／M0布局准入，不修改公共SDK合同 | S16持续质量维护#131 | [范围](s16-sdk-consumer-layout-2026-12-03.md)先以07cee68单MD实际push/readback；旧RED原22项17FAIL/5PASS及取消保留。PR132/source1cd→mergef76、实际CI d193同tree41cc，自身20检查／自然A1的17job、focused24、四实际SDK／两包／17原日志380成员ZIP均接受，#131实现CLOSED/completed。4h预测仍一次归原15h质量reserve，功能15accepted+17UNCOMMITTED不变，不记作真人反馈或隔离资格 |
| 已接受修复交付到明确匹配的候选路线 | 维护者文档选择决定，不新增领域或公开API | 同一S16持续质量#131交接收尾，非新增story | [范围](s16-fixed-candidate-handoff-2026-12-03.md)先以83a322cc冻结，随后PR133/source8926／CI984／owner c078同tree07b接受，自身20检查与原日志／四包审计保留。CURRENT132与129／110／94历史不互换，docs-only构建不自动CURRENT。同一4h维护已收尾不重计 |
| 真实执行Agent与失败诊断留证 | 测试基础设施／技术观察，不新增研究或身份权威 | S16-03b／#48原余5h／#134 | 原合同48ed950、诊断增补f7a0cc6及暂停合同各先实际push/readback。PR135／136／137相关工程已接受；PR137 source2ae／CI14f／owner21bb同treef041，自身21检查、8档runtime、四档精确恢复oracle与实际两包均核验。原run47166999241仍FAIL／1请求／0主体命令／usage UNKNOWN；[execution NO_GO停止决定](s16-agent-blind-stop-decision-2026-12-15.md)不是observation新枚举。本次文档候选的验证与owner接受由其PR实际结果分别记录；不重跑模型、补写旧wire或把controls变成Agent／真人资格 |
| 插件协商拒绝未知能力且不改旧结果 | domain契约／application端口包装／可信基础设施provider | S17-01／#49 | [先冻结合同](../contracts/replay-adapter-plugin-v1.md)／ADR0066／[S17状态](sprint-17-status.md)：固定adapter版本与engine三pin，factory前拒绝、结果canonical重载、公开纯契约套件及原Nautilus业务oracle；#49自身验证与接受以实际PR记录，不扩大M1或研究权限 |
| 长期证据可读、更正可追踪 | 证据 / 运维 | S16-02、S18-01–S18-03、S19-02 | 原件保留、迁移、撤回、依赖影响和更大规模恢复仍按后续实际合同验收；小fixture不认证生产RPO/RTO |
| 自动搜索有可测价值 | 搜索 / 产品验证 | S07-01、S20-01、S21-01 | 同预算基线、未见案例、失败结果和独立复验 |
| 用户愿意再次使用 | 产品验证 | S12-02、S16-01、S21-03、S24-03 | Beta激活门与GA满30天第二研究复用门；[空白记录](../templates/onboarding-case-v1.md)及[示例判定](../templates/onboarding-review-examples.md)不计采用 |
| 能持续维护与发行 | 交付 / 治理 | S19-01–S19-03、S22-01–S24-03 | 许可、SBOM、provenance、RC、支持矩阵和维护政策 |

S13-01三模式及威胁模型已随PR114实际接受。S13-02先实际推送[参考合同](../contracts/restricted-reference-v1.md)／[ADR0045](../adr/0045-restricted-reference-qualification.md)冻结环境／机制／数值，再实现内部控制后端与固定合成负例；宿主事实、实际负例与M1产品启用分别判定，不新增SDK模式开关或研究权限。原S13专项10+16+8=34h和持续质量容量不变；原协议预算及5／8／11槽、golden／PR94不重置或退款。既有安全解析／Job／SDK测试不构成本轮隔离攻击资格；本候选远端检查、owner接受、独立安全复核与外部真人研究复验分别记录。独立安全复核尚未完成，外部真人0／0／PENDING及实际自有案例空登记保持，不能以文档或CI成功计作采用。

2026-11-27 PR116接受后历史快照（其首8h／余24h状态已由上方S14当前记录取代）：owner已接受源码`9901edd16450d65c8a483f91912cd6108475932e`的有界准备及CI维护，
由Darrenus于23:06:02 Asia/Singapore正常合并为`4189fbe126d9447b39ba8f5981a5f5eeebb2e2eb`。
#39已按已接受准备范围实际关闭，reviewer UNASSIGNED／独立安全NOT_PERFORMED、#24真人0/0/PENDING、
空案例／无激活窗口仍是继续依赖。[S14](sprint-14-status.md)选原32h核心fallback中的首8h，余24h未承诺；
MCP／HTTP需求UNKNOWN／DEFER。当前候选尚未接受，新head检查PENDING，不继承990或4189的通过证据。

2026-11-27接受前追踪快照（历史，owner状态由后面的实际接受记录取代）：[v3参考与只读收证](../security/ec2-reference-recovery-v3-evidence-2026-11-27.md)
把资格源码`908d56db32439f38686346687a5b43239b1b7264`的24PASS／本轮24+历史21=45、
原handoff过期74／ACK不存在、后续63文件readback CLOSED及独立AWS Stopped分别记录；
原604文件封存、558项固定pins与10文件资格源码闭包均不改写。
本次文档修订前`b5ee94808861ed6eff085f71073bb703bfd7d6f9`远端专用91项、
Engineering16项及Documentation已SUCCESS；旧GHA NOT_QUALIFIED是保留的历史结果，
其作为当前参考状态的表述已由此次记录取代（SUPERSEDED），不改成GHA通过。
PR115 Draft／#38 OPEN／in-progress、[owner接受](../security/s13-02-owner-review.md)PENDING；
#39仍Planned，独立安全NOT_PERFORMED与外部真人0/0/PENDING分列，M1产品保持关闭。

2026-11-27 PR115接受后、PR116接受前（历史）：owner已接受源码89e12eb，PR115实际合并为40aede39b4d7b051b00b0dd604738e736d3f4c25；必需Docs／Engineering通过，旧非必需legacy REFUSED–FAILURE及原24/45记录保留，不称全部CI绿色。S13-02已接受，S13-03内部审阅／降级及采用观察准备中，独立安全NOT_PERFORMED、外部真人0/0/PENDING。原S13总34h、#39原8h及共同预算不变，M1仍关闭。

## 领域建模如何持续演进

当前S2代码证据：Q-01/Q-02由`tests/domain/test_data_evidence.py`的结构/缺口/未知时间案例覆盖明示的预检范围；Q-08由`tests/infrastructure/test_local_dataset_store.py`的真实CAS/SQLite完整性及故障案例覆盖本地封存范围。[协议合同](../contracts/frozen-protocol-v1.md)对应`tests/domain/test_research_protocols.py`，应用层分区绑定与confirmation拒绝对应`tests/application/test_research.py`和`tests/test_protocol_cli.py`。这些检查不认证完整回放、统计独立或Q-09/Q-10的完整attempt ledger；后者仍未完成。依赖方向由`tests/architecture/test_domain_boundaries.py`约束，安装制品链路由`scripts/smoke_distribution.py`在独立环境验证。

S1–S2 通过问题访谈和轻量 EventStorming 建立命令、事件、参与者、外部系统和热点清单。没有领域专家参与的部分标为假设，不把 AI 同意视为领域共识。每个关键规则使用 Example Mapping 写出规则、具体例子和未决问题；未决问题阻塞对应 story ready，不阻塞独立可行性试验。

每两个 Sprint 核对术语、context map 和代码依赖；新需求先归属上下文，再讨论类与表。跨域耦合或一个聚合修改多个上下文状态时，先检查模型，再决定是否需要 process manager/outbox。业务规则改变通过 ADR/RFC 和语义版本传播到契约、测试及历史证据处理。

任何发布声明必须能从此表追踪到具体 story、PR、检查和运行制品。规划期只允许显示“已规划”；只有实际完成并验收后才能转为“已实现/已验证”。
