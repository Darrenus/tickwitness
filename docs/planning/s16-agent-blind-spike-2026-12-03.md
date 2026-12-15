# S16-03b：动态 Agent 技术盲测 spike

选择日期：2026-12-03，Asia/Singapore。用户明确要求多代理在独立沙盒中依说明实际执行，以不同初态和完整终端Trace替代技术复验中的人工操作。此新方向覆盖此前[交接收尾范围](s16-fixed-candidate-handoff-2026-12-03.md)中无真人时停止选择技术工程的限制；原冻结记录按发生时保留，不改旧证据。

## 当前停止收口：2026-12-15

[PR136](https://github.com/Darrenus/tickwitness/pull/136)已由Darrenus于2026-12-04T04:19:03Z实际合并为`606dc46a1b9c1d35588e1e08cb736e5bab50dfa1`。其source `bf7c4cfe65eba2b563fac794160618e360550995`、实际CI `fea98c4e19abf259db367d8e5fc81284808a08fc`与merge同tree `f2f0a4ababb701302ef7295945367a6cf99f0f6e`；自身21项检查通过，Engineering为14保留A1＋3实际A2，73项诊断控制与完整包／原日志已核验，原失败和CLOSED证据保留。

[PR137](https://github.com/Darrenus/tickwitness/pull/137)已由Darrenus于2026-12-15T02:08:31Z实际合并为`21bb189336f1eca5b09b1ad6a7dc09b774628eb9`，author／committer均Darrenus。其source `2ae17e3cac68ae4f182d2c71f3278673351ef952`、实际CI `14f9360bfcf23a340b07800e000523ffc25ee2ad`与merge同tree `f0419e44147765278f958d7518488878538885a5`；21项检查通过，8套runtime各实际collected6766、87项无Key控制、4配置G01--G06与两份实际包的4payload相等均已核验。原始日志、平台0执行取消和早期真实失败保留，CLOSED原件不改。

本次沿原5h的证据／决定工作补齐[停止决定](s16-agent-blind-stop-decision-2026-12-15.md)：当前已终止campaign下追加执行NO_GO，动态技术门保持原FAIL，人类与安全仍PENDING／NOT_PERFORMED。该决定不新增报告状态、恢复入口或未来推理政策；本次仅文档候选自身的检查和接受单列，不继承137绿色。

原实际run47166999241/attempt1仍FAIL：1/16请求，0action／主体命令／grade，wire819B不可恢复，model／usage UNKNOWN不补写。两条件未完成；已终止的单一1200s时钟不续期，15未使用请求不构成resume或fresh run额度。

本轮承接原5h中的证据／决定工作，以[暂停合同](../contracts/agent-model-execution-hold-v1.md)先发布/readback，再补有限入口保护：模型workflow已可逆disabled_manually；CLI、直接campaign入口和workflow第一步在Key／Budget／Evidence／网络／容器之前返回明确preflight拒绝，无解锁旁路。PR137的远端无Key负例与原controls维护已接受；未实现持久预算账本、跨run恢复或新推理授权。

下一次实际准入条件需要另行明确：原终态停止与全部保留预算／时钟相容的执行政策、可审阅实现和owner明确授权；当前不选择该工作或调用模型。#134/#48保持OPEN，S16原32=15accepted+5selected+12UNCOMMITTED，原#131同4h不再计入；实际工时未测量。M1关闭、人类0/0/PENDING、安全NOT_PERFORMED、ALPHA/HOLD。后文最初入口未提供／NOT_RUN文字是历史前提。

## 范围、预算与实际前提

本项属于原[#48](https://github.com/Darrenus/tickwitness/issues/48)余5h，ID为S16-03b，由[子项#134](https://github.com/Darrenus/tickwitness/issues/134)跟踪，不新增stable parent。S16原32h＝15accepted＋5selected＋12UNCOMMITTED（#46原12h），S15原34h＝20accepted＋14UNCOMMITTED。#131原同一4h持续质量维护／交接已接受闭合，不再借用。本5h预测为协议／入口1h、controller／sandbox2h、远端控制／能力1h、证据／决定1h；实际已用／剩余工时未测量。

实施以已实际先推送／精确读回的[合同](../contracts/agent-blind-reproduction-v1.md)为准：`48ed95087a134298b692df54d5f118a094028955`，9694bytes，SHA-256 `e3efd3988e0dbb5f775814e40be6582c607380a79d06adea1ed0e4c2bb54f426`；理由见[ADR0065](../adr/0065-agent-blind-technical-reproduction.md)。不修改该冻结合同或旧alpha／onboarding格式。

接受基线为PR133：owner已接受source `8926b3b71a878329b2b6baa68a3b23699788423e`，实际CI `984ecde07b64c3f048259ca4977b94f3c1230e48`，merge `c078ee1689b419ae0e41f4930a0d7cbd850d0055`，同tree `07b95247d167c1373dfe190e333aac0c51f23d47`。其自身20项当前检查通过；Engineering17个成功作业为15个A1成功＋2个A2实际成功，先前基础设施／排队失败及原四包／18份原始日志封存口径保持。它接受显式CURRENT132交接，不接受本新spike的框架或动态结果。

以下是2026-12-03选择时的历史前提，已由上方当前事实取代，保留当时记录：用户选择已有其他模型API或远端Agent入口，但具体URL、model、协议／SSH入口尚未返回。**实际campaign NOT_RUN，transport未达到实际执行DoR。** 框架与控制回归可以先推进；其自身远端结果、owner接受也仍PENDING。不得把一个预录script、固定driver或伪造API回复当作执行Agent。

## 最小纵向工作

1. 由可信controller绑定模型／入口、fresh-session语义、image digest及冻结campaign预算；未确认前不猜provider或发起实际推理。初始OpenAI-compatible adapter只在owner确认该协议和可达HTTPS base/model后使用，凭证仅留controller。
2. 两个新模型会话各进非root、无网络、无共享可写cache的Docker容器；可共用一台VM，记录共享host/kernel。actor看不到host checkout、grader、另一actor Trace或凭证；同模型会话不视为统计独立样本。
3. 只提供原PR94公开kit指南／任务与独立可信pins。原archive为415320bytes／SHA `0d70d81486c4286c0dbe60d2858ee6afcdd8a05d9f54c9c511b9101d7ef80f8f`，kit ID `1948ec39d572eb928fbfe73eaafe1f48b9df5523d8e4533754865a26e7b599b9`，wheel SHA `b2da2e18d425cca869628948d4e2a48cbb63642451ad4d4356e9b5fbb039a6ce`。只制作独立损坏副本，不改原件／原pin，不复制owner回传或私人环境材料。
4. 随机分配完整与损坏副本两种初态给opaque session IDs；actor必须根据真实终端返回再决定后续命令。controller只接受合同的严格JSON action；不执行模型prose或代码围栏，不自动重试或增加会话。
5. 由actor之外的verifier重验完整条件的实际安装wheel、automation submission、scorecard与发布证据；损坏条件要求实际原pin不符、blocked完成且没有解压kit、安装subject或submission。保存完整时间序列、终端原始流、请求／响应来源、前后库存及所有失败，再生成独立agent观察。

仓库[PR94 fixture](../../research/agent-blind/fixtures/pr94/alpha-reproduction-kit.tar.gz)仅复制上述415320bytes原归档；原件不动，不复制owner回传记录或私人环境说明。保留fixture不代表已启动Agent或完成动态资格。

CURRENT132 SDK的两个固定交接包与本次原PR94技术subject是不同路线；不会把一份旧kit wheel和当前SDK材料混装，也不以本spike自动改变CURRENT。

## 三道门分开记录

| 门 | 当前状态 | 接受条件 |
| --- | --- | --- |
| 框架与remote controls | PR135／PR136／PR137维护已接受；本次停止决定文档候选单列验收 | 真正覆盖无入口、错误action、伪造／缺Trace、预算／超时、oracle泄露检查、失败保留和cleanup；确定性driver／fake API／Docker控制均标CONTROL_FIXTURE_ONLY |
| 实际两Agent动态技术门 | 原run47166999241终态FAIL，1请求／0主体命令；当前新调用暂停 | 实际两会话、两容器、完整与损坏条件、真实行动／原始流、外部grader和所有预算／证据绑定均合格；非fixture替身 |
| 真人采用／安全 | 0/0/PENDING；3/2、非作者人类流程、30天复用与独立安全仍未完成 | 沿用既有人类定义；Agent次数、CI、owner接受不转换为人类证据 |

新观察状态仅NOT_RUN、INFRA_UNAVAILABLE、INCOMPLETE、FAIL、PASS。实际PASS仅表示此两条件技术campaign通过；正确拒绝损坏副本不等于成功安装该副本。完整条件未运行、缺Trace、限额停止或未完成重验不能PASS，已发生失败不得用重新输出成功覆盖。

旧`alpha_scorecard_v1`的external0/PENDING和#24历史真人状态不变；新报告role为AUTOMATION、scope为AGENT_BLIND_TECHNICAL。该技术门可前瞻承接技术复验任务，不证明市场采用、参与者决定、盈利或独立安全。#46/#48/#24不因本框架PR自动关闭，beta不开放，不自动选择S17。

## 共同操作预算与停止条件

遵守合同的一个campaign、两subjects、总16次model requests／12次terminal commands，每subject最多8／6，无自动重试或补额。每请求1024 output tokens是请求额度而非跨provider硬计费保证；usage未返回即UNKNOWN。request bodies总256KiB、response各128KiB；单一1200s deadline覆盖setup、推理、terminal和verifier，model等待45s／terminal90s还须受同一剩余时间限制。

总controller subprocess入场不超过64次；cleanup另有180s且不得接纳新subject工作。各容器CPU1、memory1GiB、pids128、只读root、无capabilities、no-new-privileges、networkNONE、/work tmpfs512MiB、/tmp tmpfs64MiB；实际digest／控制不可证实即INFRA_UNAVAILABLE，不退回无约束执行。

每条terminal stream上限256KiB，campaign保存32MiB。超限保留明确不完整前缀并停止；secrets／authorization不进入actor或制品，provider envelope如需脱敏明确标注。输出根必须NEW，失败、超时路径也在finally回收容器；不确定和未完成记录如实保留，不能伪称完整Trace或清理成功。框架验证不认证M1或恶意host隔离。

原5h的timebox／缺依赖停止安排由本次证据与停止决定收口。已经终止的原run保持FAIL；未准入的后续调用只返回既有NOT_RUN／PREFLIGHT_REFUSAL，不创建新campaign观察。不得重选5h、补额或增加fixture层数来凑动态PASS。下一次真实执行须另行选择与原终态／预算／时钟相容的政策并获owner明确授权，当前未选择；框架接受、实际动态资格和人类采用分别记录。

原shared5/8/11、golden、PR94、reference24+21=45、600/10/2不变；禁止native、confirmation、新研究attempt／reservation、reset／refund或已提交重跑。原SDK32／同一180s、原17 Engineering jobs/caps保持。所有项目执行／测试／安装／构建仅远端GitHub Actions CPU；本机仅静态编辑、Git/gh和惰性字节核验。无AWS、新host资格、原24项／旧ACK、外联、listener、telemetry或发行；M1关闭、M2不支持、独立安全NOT_PERFORMED、ALPHA/HOLD不变。
