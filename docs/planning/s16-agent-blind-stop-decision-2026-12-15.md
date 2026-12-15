# S16-03b：原campaign的停止决定

记录日期：2026-12-15，Asia/Singapore。沿[#134](https://github.com/Darrenus/tickwitness/issues/134)／[#48](https://github.com/Darrenus/tickwitness/issues/48)原已选择5h中的证据／决定工作，整理[spike](s16-agent-blind-spike-2026-12-03.md)与[暂停合同](../contracts/agent-model-execution-hold-v1.md)已经生效的停止边界。本次文档候选仍须自身远端验证与owner接受。

当前决定：对已终止的原campaign追加模型执行 **NO_GO**。这个准入决定只约束本campaign；首轮结果不足以判断整个Agent方向的长期可行性。NO_GO不加入冻结观察枚举，不修改JSON报告、错误码或SDK。实际观察仍为FAIL，当前调用仍按既有NOT_RUN／PREFLIGHT_REFUSAL在准入前拒绝。

## 已接受的维护与实际技术结果

[PR137](https://github.com/Darrenus/tickwitness/pull/137)已由Darrenus于2026-12-15T02:08:31Z实际合并为`21bb189336f1eca5b09b1ad6a7dc09b774628eb9`，author／committer均Darrenus。其source `2ae17e3cac68ae4f182d2c71f3278673351ef952`、实际CI `14f9360bfcf23a340b07800e000523ffc25ee2ad`与merge同tree `f0419e44147765278f958d7518488878538885a5`；21项检查通过，8套runtime各实际collected6766、87项无Key控制、4配置G01--G06与两份实际包的4payload相等均已核验。原始日志、平台0执行取消和早期真实失败保留，CLOSED原件不改。

| 身份 | 固定值 |
| --- | --- |
| PR137 source | 2ae17e3cac68ae4f182d2c71f3278673351ef952 |
| 实际CI checkout | 14f9360bfcf23a340b07800e000523ffc25ee2ad |
| Owner merge | 21bb189336f1eca5b09b1ad6a7dc09b774628eb9 |
| 三者同tree | f0419e44147765278f958d7518488878538885a5 |
| 原远端检查 | [Engineering49314524184](https://github.com/Darrenus/tickwitness/actions/runs/49314524184)，17项有效Engineering加4项aux／control合计21SUCCESS |
| 两份实际包 | [A1 source-wheel16766417888](https://github.com/Darrenus/tickwitness/actions/runs/49314524184/artifacts/16766417888)、[A4 preview16784430840](https://github.com/Darrenus/tickwitness/actions/runs/49314524184/artifacts/16784430840)，各3319606B；4份内层载荷逐字节相同 |
| Owner保留的CLOSED证据身份 | S16-model-hold-20261214；3437indexed／3438physical；index SHA256 ce9ec240963cfd6cd2679eb1ad6a6d420b091fb6b2f0c3a4041c0f83c09bb5b2；外置完成回执SHA256 6176ebe6ab4f582f35fdcee0569e324137dbf1299e5fd8524cd41d97dc17d235 |

合并后同tree的main自动Engineering49444240828作为重复运行主动取消并归档，不列为新主线资格；同批Docs／Reference通过。上表21SUCCESS专指PR137原run49314524184及其aux／control记录，本次文档候选另验。

14个成功任务按实际原执行保留：12个A1、Mac恢复A2、MacPython3.13 A3；A4只实际执行最后native及必要汇总／preview。只对已有完整证据证明0runner／0steps的平台取消做定向恢复，未把已成功任务重复执行。20份主任务原raw、3份aux原raw、独立87项控制产物、4个Engineering原ZIP与130项artifact完整清单均已取回；原失败及260份前轮文件保持原字节。owner保留证据按其固定身份核验；平台链接只定位本次对象，不承诺永久可取，也不授权重建同名替代包。

读取修复、driver版本准入与4配置恢复资格属于维护验证。100项恢复／格式回归包含26项新增driver用例；44项备份回归包含4项新增读取边界用例。本次Mac先验report为1045881B，低于1MiB；原1095952B真实失败与大于1MiB／exact8MiB／over8MiB-before-open的确定性回归分开保留，不虚称本次触发超阈值实机路径。各配置G01--G06、共享6calls／90s／1GiB读取／128MiB复制、备份11children及grants[19,3,7]不变；3publish仍只有2COMPLETED与1UNKNOWN。

## 三道门的当前决定

| 门 | 已知事实 | 当前结论 |
| --- | --- | --- |
| 框架、诊断、暂停及维护控制 | PR135／PR136／PR137已接受，87项无模型控制及实际Docker／字节证据保留 | 维护接受；CONTROL_FIXTURE_ONLY不转换为真实Agent成功 |
| 两条件动态技术资格 | [原run47166999241](https://github.com/Darrenus/tickwitness/actions/runs/47166999241) attempt1为FAIL，1请求、0有效action／主体命令／grade；两条件未完成 | 原FAIL保留，当前追加执行NO_GO |
| 真人采用与独立安全 | 外部真人0/0/PENDING，3/2激活、非作者流程、30天复用与独立安全未完成 | 人类PENDING／安全NOT_PERFORMED，ALPHA/HOLD；M1DISABLED，M2unsupported |

原819B wire不可恢复，model／usage及具体旧错误未知部分继续UNKNOWN。新的安全投影和诊断控制不能补造旧响应或用量，也不计作新的真实actor Trace、真人采用、盈利或密码学执行证明。CURRENT132、原PR94 kit及旧scorecard字节不变；137及本次文档产物不自动成为CURRENT。

## 共同预算与再次准入边界

[原合同](../contracts/agent-blind-reproduction-v1.md)固定一个campaign、两subjects、总16次模型请求／12次主体命令和同一1200s时钟；每subject最多8／6，64次controller subprocess及另限180s清理保持。原run已终止，已用1/16；15未使用请求没有被重新发放。原时钟不续期，不新建Budget冒充原余额；禁止退款、重置、自动重试、第二次dispatch、探针、换模型或重新启用workflow来绕过暂停。

当前CLI／直接campaign入口／workflow首步在配置、Key、Budget、Evidence、网络及容器前拒绝，manualworkflow保持disabled_manually。重新启用workflow本身也不是推理授权；没有解锁参数或环境变量旁路。

未来执行需要另行明确与原终态、预算和时钟相容的政策、选择相应工作范围、形成可审阅实现，并取得owner对实际执行的明确授权。本次不选择持久预算账本、跨run resume、新模型政策、更多subjects／初态或新推理。维护代码的接受及“继续”不覆盖仍然明确的“先不要重跑模型”。

## 范围收口与尚未满足的依赖

S16原32h保持15accepted＋5selected＋12UNCOMMITTED；此决定在原5h中，不再新增1h。实际工时UNMEASURED，不以CI排队／运行时长推算已用或剩余工时。#131原4h已闭合不再借用，#46原12h与S15余14h未选择；稳定父故事数不变。#134／#48继续OPEN，不把接受维护或停止决定写成动态门完成。

原shared5/8/11、golden、PR94、reference24+21=45及600/10/2、SDK32／同一180s、原17Engineering jobs和caps保持。测试、安装与构建只在远端CPU，本机仅静态编辑、Git/gh及惰性字节审计。无新research attempt／reservation、AWS／host资格、原AWS24项或原后置ACK收尾重跑、外联、listener、telemetry、beta／release或自动S17；既有CI Job／ACK回归仍按原协议验证。

接续输入分别记录：真人参与／采用依赖继续PENDING；独立安全依赖继续NOT_PERFORMED；未来推理政策与实际执行授权尚未选择。没有新实际缺陷、真实回传或另行明确选择的范围时，不通过追加reader、gate、ledger、适配器或交接清单延长本切片。
