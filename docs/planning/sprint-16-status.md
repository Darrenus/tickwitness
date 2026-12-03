# Sprint 16 当前候选交接与 beta 门状态

更新：2026-12-03，Asia/Singapore。#47 原12h固定参考技术范围已接受完成；当前仅选择 #48 原8h首3h的 S16-03a 交接准备。当前决定 **ALPHA / HOLD**；#46/#48仍OPEN，真人采用与 beta 均未完成。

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

## 当前唯一活动：S16-03a 原首3h准备

[#48](https://github.com/Darrenus/tickwitness/issues/48)原8h仅选择首3h。[范围](s16-beta-preparation-2026-12-03.md)已先以 `5de2f4fc4069c1cff40fe3061f29056f82f3ae67` 单文档实际推送并精确读回，之后才准备[当前候选就绪度记录](../beta-readiness.md)和[接入指南](../user-onboarding.md)。

| 本3h交付 | 必需结果 | 本source状态 |
| --- | --- | --- |
| 固定当前候选 | source/CI/owner/tree/run/artifact/ZIP与分发哈希分列；从同一sdist取得匹配examples/指南 | 已准备；自身远端与owner接受PENDING |
| 保留历史轨道 | PR110历史SDK与PR94原kit/pins保留；同名0.2.dev不能跨build拼材料；新增readiness页不伪装在129旧sdist内 | 已准备；独立静态审查不代替本source资格 |
| 支持/采用清单 | SDK声明准备、受限CLI、实际安装环境与源测试分开；恢复局限、真人PR94/3-of-which2/GA30day分开，结论ALPHA/HOLD | 真实案例仍空、外部门未满足 |
| 当前文档交付资格 | 现有远端docs及所有真实CI检查、实际新source/package核对；不造镜像文字单测或新增执行/研究调用 | 自身远端和owner接受PENDING |

这是人工维护者交接准备，不是新CLI/SDK/schema、入件reader、自动计数/开门系统或发行。PR129固定包仍是当前被交接候选；本次新source的自动构建不因版本同名或CI成功而继承接受。新的页与CURRENT说明属于本PR准备，旧129sdist中的原指南按其自身source版本保留。

## 尚无可核验完成记录的真人依赖

#24 原PR94技术复验仍为已核验外部真人0attempts/0successes/PENDING，不用CI/Claude/owner代跑补数。#46外部自有案例登记为空；beta仍需至少3位真实外部激活，其中至少2位有限协助下完成，并取得非作者实际完成核心流程的可核验记录。联系人/回复/意向在无证据时为UNKNOWN，不推断无人联系或没有需求。

沿用[接入合同](../contracts/onboarding-evidence-v1.md)、[空白案例](../templates/onboarding-case-v1.md)和[评审示例](../templates/onboarding-review-examples.md)。分项同意、脱敏/公开授权、人类与自动化工作和真实帮助分别评审，未核实不激活。当前无激活日期/30天窗口；GA的第二个不同研究复用与每人满30天观察另行判断，不能从合并日、SDK安装或演示开始计时。

## 容量与停止点

| 原父项 | 原预测 | 当前范围 |
| --- | ---: | --- |
| S16-01 / #46 | 12h | UNCOMMITTED；3/2实际采用与非作者流程尚无可核验完成记录，未自动选择 |
| S16-02 / #47 | 12h | PR128首6h+PR129余6h技术接受完成，CLOSED；不自动02c |
| S16-03 / #48 | 8h | 首3h为当前交接准备，余5hUNCOMMITTED；整个父项OPEN、beta未满足 |
| S16合计 | 32h | 12accepted+3selected+17UNCOMMITTED，实际工时未测量 |

本3h自身证据和owner接受后，也只完成交接准备，不关闭#46/#48或启动beta。余5h须根据真实返回/依赖显式选择，不自动追加。S15原34h仍20accepted+14UNCOMMITTED（#43余6+#45原8），不借用；稳定72父故事不变。

## 保留的预算、信任与运行边界

原shared5/8/11、golden、PR94、reference24+21=45、600/10/2及已提交历史保持，无reset/refund/已提交研究重跑。原17job、controls15min、备份24child/32operation/8SQL/8restore/30s/shared180s、checker与六次既有历史核验调用不增加。所有项目import/test/lint/format/type/build/install/native仅远端GitHub Actions CPU；本机只编辑、Git/gh和惰性数据核验。

M1 DISABLED/not integrated，M2 unsupported；独立安全reviewer UNASSIGNED/NOT_PERFORMED，外部真人0/0/PENDING；无激活/复用窗口，当前ALPHA/HOLD。viewer/HTTP/MCP需求UNKNOWN/DEFER。没有AWS启动、新主机资格/原24项/旧ACK、外联消息、listener、beta或Release；CI、AI辅助审查与owner接受不代替独立真人或安全复核。
