# S16-03a：当前候选交接与 beta 就绪度准备范围

冻结日期：2026-12-03，Asia/Singapore。原父项 [#48](https://github.com/Darrenus/tickwitness/issues/48) 的 8h 中仅选择首 3h 文档与维护者交接准备，余 5h 保持 UNCOMMITTED。该准备切片不是新故事、可执行判定器或 beta 发行。

## 接受前提与真实缺口

Darrenus 已于 2026-12-03T09:25:34Z（17:25:34 Singapore）合并 [PR129](https://github.com/Darrenus/tickwitness/pull/129)：source `7ff23601fd465c404b35792d42f881e9d33597b7`，owner merge `623cc18adc9fc04f6a0a2a1ac1b8b3faf0dfce3b`。其实际 CI `d5fe88743f3481e37f1a630c46c3949e709466aa` 与两者同 tree `a728f51b1e6dcef0244784fc736970c0ef173dd2`。自身 Engineering47066037401 自然 A1 的 17/17 job、20/20 PR checks、四档恢复资格、六份历史兼容观察及完整制品/源码包/原日志已取回核验。旧 CLOSED 证据不回写，也不作为本新 source 的绿色。

#47 的原 12h 固定参考技术范围已由 PR128 首 6h 与 PR129 余 6h 接受完毕；不再自动追加 02c。真实自有案例仍为空，#24 为外部真人 0 attempts / 0 successes / PENDING，#46 的 3 位外部激活和其中至少 2 位有限协助完成尚未发生。联系、回复和意向没有证据时保持 UNKNOWN。

当前接入页仍固定 PR110 的同名 0.2.0.dev0 SDK 包，当前 SDK/CLI 交接、恢复证据和支持边界则散在不同资料。维护者需要一个可审阅入口，明确交给参与者哪一份已接受的包、哪些材料必须匹配、哪些任务/环境实际支持，以及仍缺哪些真人事实。现有手工接入合同、模板和评审示例已覆盖身份、分项同意/脱敏、协助、激活与复用；本轮复用这些材料。

## 仅交付的内容

1. 新的 [当前 beta 就绪度记录](../beta-readiness.md)：固定 PR129 候选身份、实际证据入口、任务/环境支持矩阵、恢复局限、分别标明 PR94 复验、beta 自有案例 3/2 门与 GA 30 天复用门，以及明确 ALPHA / HOLD 决定。它是人工审阅记录，不是自动计数或开门系统。
2. [接入指南](../user-onboarding.md) 新增 CURRENT PR129 路线，同时保留 PR110 历史包及其原日期/pins。PR94 原 kit/archive/wheel 路线另行保持，不用当前 CI 的同名材料替换。每条路线从自己的同一 sdist 取得匹配文档与 examples，不能只凭 0.2.0.dev0 包名混用。
3. 回填当前接受、#48 本 3h 选择和剩余依赖的 backlog、traceability、支持与 S16 状态；不覆盖发生时的历史失败/PENDING。实际制品可用性与 expiry 只记录本次 API 观察，不承诺长期或匿名下载。

本切片不新增 public CLI/SDK/schema、回传目录 reader、自动采纳 ledger、门禁、listener、遥测、输入执行、恢复 API 或一般迁移。未发生的真人案例不预创建；不代表联系人已被触达或同意。外部联络仍由 owner 安排，本任务不外发消息。

## 人工可复核验收

- 正例：能从完整 source / CI / owner merge / tree / run / artifact / ZIP 与分发哈希确定一份 PR129 已接受候选，并定位它实际验证的 CLI/SDK/恢复范围；记录仍为 ALPHA / HOLD。
- 反例：PR110 的同名 wheel、移动 main 文档或当前 CI 的 PR94 kit 不可拼接成 PR129 候选；automation/owner/AI 或自报 external_user 不升级为独立真人。
- 无法判断：制品到期、无权取得、字节/pin 不可核对、身份/协助/同意/真实步骤缺件，保持 UNKNOWN / PENDING，按既有指南停止相应安装/评审；不以同名新构建补值。
- 支持矩阵区分源测试 Python3.12–3.14 与实际安装消费者 Python3.12，区分 SDK declaration 准备、受限 EUR-USD/native CLI 与 M1/M2。固定参考恢复的 8 次完成和 4 次发布后 durabilityUNKNOWN 不混称成功。
- 对本新文档 source 运行既有远端 docs 与所有实际 CI 检查，核验当前 source/package；无需为可逆文字变化制造镜像单测，不增加原脚本调用、研究槽或预算。原接受候选证据仅说明该固定候选，不把新 docs 构建自动提升为当前交接包。

## 容量与停止点

3h 是预测切片：范围与决策 0.5h、候选/支持/交接映射 1h、远端文档/源码包核对 1h、审阅与接受记录 0.5h；不是实际已花工时。

S16 原 32h = 12h accepted + 3h selected + 17h UNCOMMITTED（#46 原 12h + #48 余 5h）。S15 原 34h = 20h accepted + 14h UNCOMMITTED，不挪用、不增加故事。#48 与 #46 保持 OPEN；本 3h 的 owner 接受也不能完成非作者实际核心流程、3/2 采用门或 beta。剩余 5h 需真实依赖和后续显式选择，不自动追加。

## 保留约束

原 shared5/8/11、golden、PR94、reference24+21=45、600/10/2 与已提交历史保持；无 reset/refund/已提交研究重跑。M1 DISABLED/not integrated，M2 unsupported；安全 reviewer UNASSIGNED/NOT_PERFORMED；外部真人 0/0/PENDING/#24OPEN，无激活或复用窗口。当前决定 ALPHA / HOLD。

所有项目 import/test/lint/format/type/build/install/native 仅远端 GitHub Actions CPU；本机只编辑、Git/gh 与惰性数据核验。不启动 AWS、不新做主机资格/原 24 项/旧 ACK，不发起外联、不启 listener、不发行 beta/Release。不把 CI、自动化审查或 owner 合并计作外部真人或独立安全复核。
