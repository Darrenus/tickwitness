# Sprint 16 当前候选交接与 beta 门状态

更新：2026-12-14，Asia/Singapore。#47原12h技术范围、#48原首3h准备、PR132／#131示例修复及PR133显式CURRENT132交接均已接受。用户明确要求多代理独立远端沙盒中的动态技术盲测，现从#48余5h选择[S16-03b spike](s16-agent-blind-spike-2026-12-03.md)，覆盖旧“无真人则不选择该技术工作”的安排。S16功能原32h为15accepted＋5selected＋12UNCOMMITTED（#46原12h）；#131原4h已闭合，不再借用。框架PR135已合并，同树21项检查通过；首个真实campaign47166999241为FAIL（1请求、0有效action／主体命令／grade）。PR136诊断修复已接受；当前完成验收与暂停入口收口，仅远端无Key控制，不重跑模型或重置预算。当前 **ALPHA / HOLD**，人类采用和安全门独立未完成，不自动S17。

## 已接受的最小恢复技术范围

Darrenus 于2026-12-03T09:25:34Z（17:25:34 Singapore）实际合并 [PR129](https://github.com/Darrenus/tickwitness/pull/129)：source `7ff23601fd465c404b35792d42f881e9d33597b7` → owner merge `623cc18adc9fc04f6a0a2a1ac1b8b3faf0dfce3b`。实际CI `d5fe88743f3481e37f1a630c46c3949e709466aa` 同 tree `a728f51b1e6dcef0244784fc736970c0ef173dd2`。

[最小恢复合同](../contracts/minimum-recovery-gate-v1.md)／[ADR0064](../adr/0064-minimum-reference-recovery-gate.md)先以0b7ae742184f0d624d89af4700dfe3a4a18e34c9仅两文档实际push/readback，再实现只读四根checker、G01–G06、真实旧格式观测与[故障清单](../incident-recovery.md)。

| PR129 自身证据 | 实际接受事实 |
| --- | --- |
| 完整远端 | Engineering47066037401 自然A1的17/17作业、当前20/20检查通过；最终preview642s在原900s内 |
| 新增回归 | 74项（checker47/qualification11/compatibility16）0失败/错误/跳过；8个完整runtime各收集6625项并成功 |
| 当前四档资格 | 24个G案例=4固定参考技术PASS+16REJECTED+4INSUFFICIENT；coherent语义负例与真实缺件分别命中；零新增children/SQLite/native/network |
| 原件保留 | 16原根6382文件、其中12个旧controls/retention/fault树3254文件，完整文件集/字节与before/after一致；SDK之后的真实原件也核对 |
| 历史兼容 | 5组实际制品中的6份观察，固定0.1.0a1 bundle pin、原始stdout/stderr/receipt与库存；复用原17次N+9调用，不增加研究入场 |
| 包与原日志 | 两实际包各815 Git文件+PKG-INFO=816 sdist文件、173wheel源码/179RECORD与3校验和，四分发文件逐字节相同；17直取日志与原378成员ZIP逐字节相同，全部129metadata100+29、37实际body已取回 |

PR128 的首6h也已由Darrenus于07:21:22Z合并dd34264765053e4882c9d370d84939d72aa3661a接受；source d64f515、实际CI9105536与owner merge同tree82a4ba1。其[备份合同](../contracts/dataset-backup-rehearsal-v1.md)／ADR0063先以287d92cb264b924fb2d95a6bd90ad7ebbe1a7699仅两文档实际push/readback，再演练真实SQLite.backup、完整physical manifest/CAS和NEW-root恢复。

每档B01–B08的19操作为5COMPLETED/12REFUSED/1NOT_PUBLISHED/1IO_UNCONFIRMED；每档3次restore publication仅2次COMPLETED，另1次发布后durability UNKNOWN。四档8次完成恢复与4次UNKNOWN不混同。PR129完整记录门只接受这些预期判定；它不是恢复执行器或独立作者/native/市场历史认证。历史合成schema0/2拒绝不冒充真实旧数据库迁移。

#47原12h由上述6h+6h完成，已按接受范围关闭。不自动追加02c，也不宣称产品backup API、任意用户恢复、一般迁移或生产RPO/RTO。PR128合并关联曾误关父项，剩余6h阶段已纠正恢复OPEN；本次是完整技术范围实际接受后的关闭。旧CLOSED证据保持不变，本新文档source不继承其绿色。

## 已接受的 S16-03a 原首3h交接准备

[#48](https://github.com/Darrenus/tickwitness/issues/48)原8h的首3h已随[PR130](https://github.com/Darrenus/tickwitness/pull/130)接受。[范围](s16-beta-preparation-2026-12-03.md)先以 `5de2f4fc4069c1cff40fe3061f29056f82f3ae67` 单文档实际推送并精确读回，之后才准备[当前候选就绪度记录](../beta-readiness.md)和[接入指南](../user-onboarding.md)。

| 已接受的3h交付 | 必需结果 | PR130状态 |
| --- | --- | --- |
| 固定当前候选 | source/CI/owner/tree/run/artifact/ZIP与分发哈希分列；从同一sdist取得匹配examples/指南 | PR130交接准备已接受；当时固定PR129，后续显式选择另行记录 |
| 保留历史轨道 | PR110历史SDK与PR94原kit/pins保留；同名0.2.dev不能跨build拼材料；新增readiness页不伪装在129旧sdist内 | 已接受；不扩大旧包能力 |
| 支持/采用清单 | SDK声明准备、受限CLI、实际安装环境与源测试分开；恢复局限、真人PR94/3-of-which2/GA30day分开，结论ALPHA/HOLD | 真实案例仍空、外部门未满足 |
| 文档交付资格 | 现有远端docs及所有真实CI检查、实际source/package核对；不造镜像文字单测或新增执行/研究调用 | PR130自身20项当前检查SUCCESS后由owner接受；初次基础设施失败保留 |

Darrenus 于2026-12-03T11:00:39Z（19:00:39 Singapore）实际合并PR130为 `7da60736bace9a46c827bb1f02b539824742a730`。其source `970f82b1e03ca15f3366b8068c16413420fd922f`、实际CI `dcfde3b4a9873d0780f44885ac1a8f13f4f5ba6b` 和owner merge同tree `194f7e9222aceb9fae0de97d359c2767b2b09236`。Engineering的17个实际成功作业由14个A1成功及3个A2实际执行组成；20项当前检查SUCCESS，不把A1基础设施失败改成通过。

这只接受人工维护者交接准备，不是新CLI/SDK/schema、入件reader、自动计数/开门系统或发行。PR130接受时显式固定PR129；本轮另按下面的冻结决定选择已接受PR132，不能把后续同名构建自动晋升。PR130新增页与CURRENT129说明不在旧129sdist内，原包按其自身source版本保留。

## 已接受的质量维护：SDK示例输出布局准入

[#131](https://github.com/Darrenus/tickwitness/issues/131)修复已有`development_consumer`示例未落实README所述输入/输出分离的问题，不增加公共SDK限制或方法。[冻结范围](s16-sdk-consumer-layout-2026-12-03.md)先以 `07cee68dc707c9ecf9dab298f0e5bfc5a9a86d9f` 单文档实际推送、精确读回后才推进测试与实现；冻结时的“suspected／未复现”文字保留为当时状态。

实际远端[RED47093493197](https://github.com/Darrenus/tickwitness/actions/runs/47093493197)在测试源码 `9f0bac3eeb820a56f11d2f15ffd764a1cef4fcc0` 上运行22项：17FAIL、5PASS。两种`main`入口的旧实现实际exit0，并在input树新增Catalog/CAS/protocol；旧文件字节没有修改，不等于目录未变化。保留focused失败后刻意取消的其余baseline作业，不把失败／取消改成通过。这确认代码审查发现的缺陷，不是真实用户反馈、激活或外部复验。

维护仅在该示例构造Client/调用SDK前检查声明的input_root、store与registry布局；保持合法分离兄弟根、已有健康store和重复调用。未知解析明确拒绝，错误/exit只属于示例；不改通用SDK、另一recipe或研究权限，也不把M0布局检查称为安全隔离。

Darrenus 于2026-12-03T13:33:10Z（21:33:10 Singapore）实际合并PR132为 `f76c4d0d90ee07550f3709e69f985d4066d77a93`，接受source `1cd2a56dc5a4af6c03876be8b57d023fabe3821d`；实际CI `d193a66eed0e119d39dd0eaa403bc05e12d9e75a` 与source/owner merge同tree `41cc4671e3ebe7561013b11bd0a5fd2d816958ad`。#131实现已实际CLOSED/completed。

| PR132 自身证据 | 实际接受事实 |
| --- | --- |
| 完整远端 | Engineering47094795283自然A1的17/17作业、该PR自身20/20检查SUCCESS；preview638s在原900s内 |
| 布局与完整回归 | focused24通过；原22项外另加两条边界，不追记为旧RED。8档runtime各收集6649项，实际passed＋skipped均为6649且whole job在原1800/2400s内 |
| 实际安装 | 四档SDK消费者和类型资格来自独立安装core wheel；各自27functional／31combined planned、32max及同一180s预算未改，11布局负例在同一个原child中验证零Client构造及原件不变 |
| 实际包与日志 | 两份实际包的源码、分发哈希与四payload相同字节已核验；17原始直取日志与原380成员ZIP逐字节一致，全部CRC通过，16checkout完整CI读回与无checkout汇总job分列 |

本维护4h为原S16的15h持续质量reserve内一次预测，不占#48余5h或#46原12h、不新增stable story/功能容量；实际已用及剩余质量工时均未测量。原SDK32次／180s、既有child调用/typing预算、controls15min、preview900s不扩大；原件保留和无额外native/研究执行要求沿用冻结范围。

## 已接受的显式 CURRENT132 交接收尾

[选择范围](s16-fixed-candidate-handoff-2026-12-03.md)先以 `83a322cc5b8534106bf7b936f79bf6fda6ad4469` 单MD实际推送并精确读回，之后才推进[接入页](../user-onboarding.md)与[就绪度记录](../beta-readiness.md)。它显式选择已接受PR132的实际preview15716011809／source-wheel15712424702，保留完整PR129历史表及其无布局guard警告、PR110原SDK与PR94原kit/pins。两个既存ZIP已重新取得并核对各自API摘要、全部CRC和四个相同payload，不重建同名替代物。

PR132 sdist已含这两份指南，但里面的CURRENT129表是当时快照；只有本次CURRENT132选择补充不在该旧包中。新下载身份以本次明确固定的132表为准，实际consumer、README、输入与接口材料仍取同一132sdist和匹配wheel，不跟旧表换包，也不把当前或未来docs-only构建自动设为CURRENT。PR129既有恢复／兼容制品仍保持其原source身份，不重标为132。

Owner已接受[PR133](https://github.com/Darrenus/tickwitness/pull/133)，source `8926b3b71a878329b2b6baa68a3b23699788423e`、实际CI `984ecde07b64c3f048259ca4977b94f3c1230e48`、merge `c078ee1689b419ae0e41f4930a0d7cbd850d0055` 同tree `07b95247d167c1373dfe190e333aac0c51f23d47`。其自身20项当前检查通过；Engineering17个成功作业由15个A1成功与2个A2实际成功组成，先前排队／基础设施失败不改称通过。原四包／18份原始日志按既有封存审计保留，不改写口径、不继承为新source绿色。

本收尾接受了明确CURRENT132选择，未将PR133的文档构建晋升为CURRENT；#131原同一4h维护／交接已闭合，不再计4h。旧范围中“无真人／缺陷则停止新增技术工作”的前瞻安排由下面用户新指令及新合同替代；原冻结文件与当时PENDING文字仍按历史保留，不回写旧CLOSED证据。

## 当前唯一活动：S16-03b 动态 Agent 技术盲测 spike

用户选择其他模型API或远端Agent入口，要求实际执行智能体从说明书操作、不同初态和完整终端Trace，以[子项#134](https://github.com/Darrenus/tickwitness/issues/134)跟踪原#48余5h，不新增父故事。[合同](../contracts/agent-blind-reproduction-v1.md)已先以 `48ed95087a134298b692df54d5f118a094028955` 单文档实际推送并精确读回（9694bytes／SHA `e3efd3988e0dbb5f775814e40be6582c607380a79d06adea1ed0e4c2bb54f426`），再推进框架；见[ADR0065](../adr/0065-agent-blind-technical-reproduction.md)及[原余5h范围](s16-agent-blind-spike-2026-12-03.md)。这不是旧无真人停止条件下自动扩张，而是用户明确要求的重新选择。

| 资格层 | 当前实际状态 | 不能替代的门 |
| --- | --- | --- |
| controller／sandbox框架与remote controls | PR135 source a7927e5、实际CI a637391及merge809f446同tree9dbe254；21项检查通过，混合14保留A1＋3实际A2的原失败也保留 | 诊断修复的新source须取得自身远端证据，controls不能冒充实际Agent |
| 原PR94两Agent技术campaign | run47166999241/attempt1首次BigModel glm-4-flash-250414请求收到响应后action校验FAIL；1请求、0action／主体命令／grade，仅1容器创建并清理 | 双条件资格未完成；原wire未保存，具体错误和usage仍UNKNOWN，不补写／重跑 |
| 真人／市场采用及独立安全 | 历史0/0/PENDING，无激活／30天窗口，独立安全NOT_PERFORMED | Agent结果不增加3/2真人激活、非作者人类可用性、研究决定或复用计数，不启用M1 |

原PR94完整archive与损坏副本分配到两个新模型会话／独立非root Docker容器；可共用一台远端VM，必须记录共享host/kernel，不称独立机器或统计IID。actor仅见公开指南、任务、可信pins及自己的terminal history；判定材料与其他session Trace在外。必须按真实返回选择后续行动，预录script＋事后Agent报告只能是control fixture。

合同固定一个campaign／两subjects、总16 model requests／12 terminal commands、同一1200s deadline、64 controller subprocess入场及180s cleanup；全部网络、资源、流量／存储和失败前缀限额不可提高。外部verifier核实际安装／automation submission／scorecard／发布证据及损坏副本的原pin拒绝。原`alpha_scorecard_v1`固定external0/PENDING不改，新观察为AUTOMATION／AGENT_BLIND_TECHNICAL，框架接受、实际动态门和真人采用分别记录。

## 当前失败诊断修复：原请求不重跑

[新增诊断合同](../contracts/agent-model-diagnostics-v1.md)先以f7a0cc64a5d41516436d0594e409a6ccd689aec5单文档实际push/readback（5436bytes），再实施安全结构投影、校验stage/code和失败时usage保留。原[run47166999241](https://github.com/Darrenus/tickwitness/actions/runs/47166999241)的819B wire没有保存，216B脱敏描述不可能补出原文；该真实FAIL与两个CLOSED根均不改写。

[PR136](https://github.com/Darrenus/tickwitness/pull/136)已由Darrenus于2026-12-04T04:19:03Z实际合并为`606dc46a1b9c1d35588e1e08cb736e5bab50dfa1`。其source `bf7c4cfe65eba2b563fac794160618e360550995`、实际CI `fea98c4e19abf259db367d8e5fc81284808a08fc`与merge同tree `f2f0a4ababb701302ef7295945367a6cf99f0f6e`；自身21项检查通过，Engineering为14保留A1＋3实际A2，73项诊断控制与完整包／原日志已核验，原失败和CLOSED证据保留。诊断修复接受不完成实际两条件资格；本暂停候选自身验证PENDING，不继承PR136绿色。已用1/16请求，15未使用不等于跨run余额，原invalid action立即stop、无resume实现；不做探针、Re-run、第二dispatch、模型替换或reset/refund。M1保持关闭，#134／#48继续OPEN，原余5h选择及全部研究预算不变。

## 当前下一步：暂停入口与停止决定

按[暂停合同](../contracts/agent-model-execution-hold-v1.md)收口原#134/#48余5h中的证据／决定工作。原手动模型workflow已可逆停用；CLI／直接campaign入口／workflow首步在新Budget、输出根、配置／Key、HTTP和容器之前拒绝，固定NOT_RUN/PREFLIGHT_REFUSAL/blind_campaign_paused；该记录不替代原FAIL。controls继续，73原case保留，其中缺transport的campaign反例按暂停优先迁移为不创建observation。无解锁旁路、跨run恢复或新账本，原15未用请求不重新发放。下一次真实执行政策与授权未选择；本候选只跑远端无Key负例，M1与人类／安全门继续关闭／PENDING。

本候选首轮远端还实证发现[先验报告元数据读取边界缺陷](s16-prior-report-read-2026-12-14.md)：Mac合格上游report1095952B被默认1MiB拒绝，0备份child，原件未变。先单独发布范围，再仅给三份上游元数据使用既有8MiB JSON记录界限；默认读写1MiB、Catalog/CAS、所有备份操作与时间预算保持。保留首轮真实拒绝并验证修复后的新source，不将其归为runner容量或模型问题。

读取修复后的实际备份已通过；随后三份Linux恢复G01按旧PR128摘要拒绝新驱动，诊断为backup_report_driver_pin，原始失败保留。按先发布的[显式驱动版本准入合同](../contracts/minimum-recovery-driver-revisions-v1.md)增加两个固定revision；默认仍仅接受旧9c5a，当前CI显式选择已审阅的b1be元数据修复版。报告、完整helper源码及各stage argv绑定同一选定摘要，未知revision在输入IO前拒绝。六个G案例、精确oracle和原共享预算不变；新候选自身完整远端资格仍PENDING，不继承此前绿色。

## 尚无可核验完成记录的真人依赖

#24 原PR94技术复验仍为已核验外部真人0attempts/0successes/PENDING，不用CI/Claude/owner代跑补数。#46外部自有案例登记为空；beta仍需至少3位真实外部激活，其中至少2位有限协助下完成，并取得非作者实际完成核心流程的可核验记录。联系人/回复/意向在无证据时为UNKNOWN，不推断无人联系或没有需求。

沿用[接入合同](../contracts/onboarding-evidence-v1.md)、[空白案例](../templates/onboarding-case-v1.md)和[评审示例](../templates/onboarding-review-examples.md)。分项同意、脱敏/公开授权、人类与自动化工作和真实帮助分别评审，未核实不激活。当前无激活日期/30天窗口；GA的第二个不同研究复用与每人满30天观察另行判断，不能从合并日、SDK安装或演示开始计时。

## 容量与停止点

| 原父项 | 原预测 | 当前范围 |
| --- | ---: | --- |
| S16-01 / #46 | 12h | UNCOMMITTED；3/2实际采用与非作者流程尚无可核验完成记录，未自动选择 |
| S16-02 / #47 | 12h | PR128首6h+PR129余6h技术接受完成，CLOSED；不自动02c |
| S16-03 / #48 | 8h | 首3h准备已接受；原余5h现选择S16-03b动态技术spike，父项OPEN，人类／beta前提仍未满足 |
| S16功能合计 | 32h | 15accepted+5selected+12UNCOMMITTED，实际工时未测量 |

新选择5h预测为协议／入口1h、controller／sandbox2h、远端controls／能力1h、证据／决定1h，不是实际已花工时。框架在等待入口时可先实现／验证；实际campaign在provider／driver、model、可达入口和image profile未绑定前保持NOT_RUN。timebox结束或依赖缺失时交付实际control证据和剩余依赖，不把fixture变成动态PASS，不自动补额或S17。

此spike可前瞻承接技术复验任务，不关闭历史真人0/0事实；#46原12h仍UNCOMMITTED，#46/#48/#24不因框架PR自动关闭，也不因Agent运行而开放beta。#131原4h已闭合，不再借用。S15原34h仍20accepted+14UNCOMMITTED（#43余6+#45原8），不挪用；稳定72父故事不变。

## 保留的预算、信任与运行边界

原shared5/8/11、golden、PR94、reference24+21=45、600/10/2及已提交历史保持，无reset/refund/已提交研究重跑。原17job、controls15min、备份24child/32operation/8SQL/8restore/30s/shared180s、checker与六次既有历史核验调用不增加。所有项目import/test/lint/format/type/build/install/native仅远端GitHub Actions CPU；本机只编辑、Git/gh和惰性数据核验。

M1 DISABLED/not integrated，M2 unsupported；独立安全reviewer UNASSIGNED/NOT_PERFORMED，外部真人0/0/PENDING；无激活/复用窗口，当前ALPHA/HOLD。viewer/HTTP/MCP需求UNKNOWN/DEFER。没有AWS启动、新主机资格/原24项/旧ACK、外联消息、listener、beta或Release；CI、AI辅助审查与owner接受不代替独立真人或安全复核。
