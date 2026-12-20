# Sprint 17：显式插件契约

**2026-12-20 兼容性处理范围：** 用户已授权先处理 [PR139](https://github.com/Darrenus/tickwitness/pull/139)，与已接受 main9dd6eb3（PR140/143/145）完成兼容性检查、必要修复和自身远端验证，通过后合并。见 [本轮范围](pr139-main-compatibility-2026-12-20.md)。S17-01沿用原12h，S17余20h未选择；R1保持10h accepted +4h selected（独立待审PR147）+18h UNCOMMITTED=32h，专项198h/质量90h预测不增加，actual effort UNMEASURED。PR147未纳入此次合并。原预算不重置，模型暂停、M1关闭、真人0/0 PENDING、安全NOT_PERFORMED、ALPHA/HOLD及CURRENT132保持。下方有日期的待审、未合并和选择文字保留为历史快照；本轮实际资格与合并结果由PR139和最新交接记录给出。

更新：2026-12-15，Asia/Singapore。Owner已明确选择[S17-01／#49原12h](s17-adapter-contracts-2026-12-15.md)，先冻结再实现；S17原32h为12selected＋20UNCOMMITTED，#50／#51尚未选择。实现、当前source自身远端验证及owner接受分别按实际PR结果记录。actual effort UNMEASURED，不以CI时长推算。

[PR138](https://github.com/Darrenus/tickwitness/pull/138)已由Darrenus于2026-12-15T04:22:06Z合并为ecacfab9cfeafc91b5c396f35a28182368e59346。source9d9e1c0bdfca9232323fdf90ffeda84070e669b5／实际CI32f84e90d6a286bfec39f2b08ddd7eb272a181eb／owner merge同tree898ff169a22d4e3bd7c5a64e126f3fd1269c0c50，Git author／committer均Darrenus。其自身21项检查、8套runtime各6766、87无Key控制、两实际包及全部所需证据已接受；同树main重复Engineering主动取消另存，不冒称新资格。旧CLOSED根保持。

## 冻结先于实现

三文档先以bbcc4ed18ba9cf02587bd2d6661c4937136b1362实际push，并通过GitHub contents API逐字节读回。该提交仅三文档，parent为已接受PR138 merge，无实现：

| 文档 | 字节数 | SHA256 |
| --- | ---: | --- |
| [范围](s17-adapter-contracts-2026-12-15.md) | 4323 | 305258cf96ebc60a16e978f765d70afd5d6c14772fff55608f3220f12c9808d5 |
| [插件合同v1](../contracts/replay-adapter-plugin-v1.md) | 7443 | e986cddcb258dda8487779f88a38038f2a64b51c5fcce04fe9979c45d8843112 |
| [ADR0066](../adr/0066-versioned-replay-adapter-contracts.md) | 2849 | a1392718074202a1ed843d796b1fc39f65357c883a51a2d24e1233c8eee58de7 |

## 领域与验收边界

Domain不可变descriptor／requirements与纯协商，application的ContractReplayAdapter以显式trusted factory实现旧ReplayPort。未知能力、类型、合同版本和pin错配在factory前拒绝；实际provider声明在run前核对。返回canonical bytes经旧loader复验，核原输入三身份、完整engine三元组和实际事件前缀／数量；合法incomplete不升级为completed。

只把replay-dataset资格composition接入固定Nautilus1.231.0 provider。Native与Subprocess同adapter_id/version是不同传输；旧research/Bounded、reserve／deadline收费、worker IPC、SDK、旧结果格式／解释器不动。公开core契约断言无隐藏执行或pytest/native依赖；原真实native业务oracle与调用次数保留。测试、格式／类型、构建、安装及native仅远端GitHub Actions CPU。

## 门与容量

这是owner显式选择的有限技术工作，覆盖旧“不自动S17”停止安排，不假定S16全部Done。S16仍15accepted＋5selected＋12UNCOMMITTED，#46／#48／#134继续OPEN；S15余14h与#131已闭合4h不借用。S17-02完整开发指南与参考实现、S17-03第二引擎选择、S18迁移未启动。原72稳定父故事和各Sprint预测不变。

原真实模型run47166999241 A1仍FAIL／1of16／0action／主体命令／grade，819B wire不可恢复、model／usage UNKNOWN。workflow disabled_manually，无新推理、probe、dispatch、refund、reset或15未用再准入。原共同研究预算、5/8/11、golden、PR94、reference45与600/10/2、SDK32／同一180s、17 Engineering jobs/caps保持。没有AWS／原24／旧ACK重跑、listener、自动发行或CURRENT132晋升。

M1 DISABLED、M2unsupported，真人0/0 PENDING、安全NOT_PERFORMED，ALPHA-HOLD；不以插件或CI资格补足人类、beta或隔离门。
