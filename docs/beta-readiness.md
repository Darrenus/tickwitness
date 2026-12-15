# Beta 就绪度与当前候选交接：ALPHA / HOLD

**2026-12-15 当前产品方向（PROPOSED）：** 用户选择公开下载的本地／单 owner 自托管工具；见 [真实业务、研究 Agent 与隔离重规划](planning/real-workflow-release-replan-2026-12-15.md)。现阶段不满足正式 Beta 或稳定版。完成 A/B/C 技术门后拟发行另行选定的固定 Alpha 验证候选，再以真实外部使用达到 Beta 的 3／2 门；稳定版另需至少 2 人各自满 30 天观察及窗口内自发第二个不同研究及维护门。本次不选择新交接包、不发行、不推理、不启动 AWS。PR138 停止决定已接受；PR139 独立待接受。模型暂停、M1 DISABLED、M2 unsupported、外部真人 0/0 PENDING、独立安全 NOT_PERFORMED。下面 CURRENT132 的精确交接身份继续有效，旧“本次候选待接受”等措辞仅描述其原记录时点，不能覆盖本段状态。

记录日期：2026-12-15，Asia/Singapore。**当前决定为 ALPHA / HOLD，未开放 beta。**
本页是 [S16-03a 准备范围](planning/s16-beta-preparation-2026-12-03.md)内的人工审阅与交接记录，
父项 [#48](https://github.com/Darrenus/tickwitness/issues/48)原 8h 中的首 3h 已随
[PR130](https://github.com/Darrenus/tickwitness/pull/130)接受，余 5h
现选择为[S16-03b动态技术spike](planning/s16-agent-blind-spike-2026-12-03.md)。本页的人工就绪度记录不新增采用计数器或发行权限；#48 与
[#46](https://github.com/Darrenus/tickwitness/issues/46)仍 OPEN。

本轮按[显式选择范围](planning/s16-fixed-candidate-handoff-2026-12-03.md)选择 **CURRENT PR132**，
使用已经实际资格且由 owner 接受的 SDK 示例修复包。范围先以
`83a322cc5b8534106bf7b936f79bf6fda6ad4469` 单文档实际推送并精确读回，再更新本页。
这份选择说明已随[PR133](https://github.com/Darrenus/tickwitness/pull/133)接受：source8926、实际CI984、owner c078同tree07b，原20项及混合15A1＋2实际A2、四包与两轮原始日志审计保留。
未来同名包、main 或仅文档变更的 CI 产物均不自动成为 CURRENT。

这是原 [#131 示例维护范围](planning/s16-sdk-consumer-layout-2026-12-03.md)的同一次交接收尾，
沿用原 4h 预测／S16 原 15h 持续质量 reserve，不再记一次 4h。实际工时与剩余质量容量未测量。
此后owner明确要求多代理动态沙盒技术盲测，前瞻调整原#48余5h用途，
S16功能原32h现为 **15accepted＋5selected＋12UNCOMMITTED**（#46原12h）；
不追加容量、不重用#131维护4h、不新增stable parent或自动S17。

## 动态技术路径：首轮 FAIL，维护已接受，当前暂停

[冻结合同](contracts/agent-blind-reproduction-v1.md)先以48ed950实际push/readback，
[操作说明](agent-blind-reproduction.md)与[ADR0065](adr/0065-agent-blind-technical-reproduction.md)
将框架控制、实际Agent技术资格和真人产品采用分开记录。
新方向允许在没有真人时继续技术验证，旧“等真人再做工程”安排不再阻塞此spike。
框架PR135已以原21项同树检查通过并合并。首次实际BigModel运行47166999241为FAIL：1次请求、0个有效action／主体命令／grade，双条件资格未完成。原模型wire未存，实际usage和具体校验原因UNKNOWN；诊断修复已随PR136接受，其21项同树检查和73项控制保留；当前按[暂停合同](contracts/agent-model-execution-hold-v1.md)收口模型入口，workflow已可逆停用，PR137维护只做远端无Key控制并已接受，不重跑模型、不重置原预算。
[PR137](https://github.com/Darrenus/tickwitness/pull/137)已由Darrenus于2026-12-15T02:08:31Z实际合并为`21bb189336f1eca5b09b1ad6a7dc09b774628eb9`，author／committer均Darrenus。其source `2ae17e3cac68ae4f182d2c71f3278673351ef952`、实际CI `14f9360bfcf23a340b07800e000523ffc25ee2ad`与merge同tree `f0419e44147765278f958d7518488878538885a5`；21项检查通过，8套runtime各实际collected6766、87项无Key控制、4配置G01--G06与两份实际包的4payload相等均已核验。原始日志、平台0执行取消和早期真实失败保留，CLOSED原件不改。

按[停止决定](planning/s16-agent-blind-stop-decision-2026-12-15.md)，当前已终止campaign下追加执行NO_GO；原FAIL、暂停准入、维护接受及真人采用各自保留。本次仅文档收口候选自身的远端与owner接受仍单列，不新增推理或发行权限。

原PR94 scorecard及#24真人0/0/PENDING不改，实际3/2激活、非作者人类可用性、
30天复用与独立安全审阅仍未完成。首轮容器仅描述实际配置，不启用M1或授予beta。

PR130 的原首 3h 文档准备自身 20 项当前检查通过后，
由 Darrenus 于2026-12-03T11:00:39Z 合并为
`7da60736bace9a46c827bb1f02b539824742a730`；其 source970f82b、实际CI dcfde3
与 owner merge 同 tree194f7e9。A1 未取得 runner 的失败及 A2 定向恢复分别保留。
它当时只接受交接说明，没有选择其新构建为交接包；本轮是对已接受 PR132 的明确选择。

## CURRENT PR132：已接受行为候选与明确交接身份

Darrenus 于 2026-12-03T13:33:10Z（21:33:10 Singapore）实际合并
[PR132](https://github.com/Darrenus/tickwitness/pull/132)。软件仍为 **0.2.0.dev0 开发技术预览**，
没有新增 Release、PyPI 或 beta 发行。PR132 修复的是随 sdist 提供的 SDK 示例，
不增加公共 SDK 方法、错误码、执行权限或受支持资产。

| 身份 | 固定值 |
| --- | --- |
| PR132 source | `1cd2a56dc5a4af6c03876be8b57d023fabe3821d` |
| 实际 CI checkout／包 manifest 的 source_commit | `d193a66eed0e119d39dd0eaa403bc05e12d9e75a` |
| Owner merge | `f76c4d0d90ee07550f3709e69f985d4066d77a93` |
| 三者相同的 Git tree | `41cc4671e3ebe7561013b11bd0a5fd2d816958ad` |
| 自身远端资格 | [Engineering47094795283](https://github.com/Darrenus/tickwitness/actions/runs/47094795283)，自然 attempt1 全部 17 job SUCCESS；当前 20 项 PR checks SUCCESS |

PR head、实际 CI checkout、owner merge 和文件哈希分别核对；不能因版本号相同互换。
PR133交接、PR135框架、PR136诊断与PR137暂停维护各有自己的已接受验证记录。当前停止决定文档候选仍须自己的远端证据和接受，不继承旧绿色，也不替换固定CURRENT132。

## CURRENT PR132：取得两份已核验制品中的同一组文件

当前交接优先使用同一 run 的
[preview artifact15716011809](https://github.com/Darrenus/tickwitness/actions/runs/47094795283/artifacts/15716011809)。
另一份 [source-wheel artifact15712424702](https://github.com/Darrenus/tickwitness/actions/runs/47094795283/artifacts/15712424702)
也已实际取得并核验；各自外层 ZIP 哈希不同，内部四份文件逐字节相同。

| 制品 | 名称／ZIP 大小与 SHA-256 |
| --- | --- |
| Preview15716011809 | `tickwitness-preview-d193a66eed0e119d39dd0eaa403bc05e12d9e75a`；2,800,814 bytes；`2b5087f729262806890d14a1fd8fdc6b7a6b799b10b0cbe9151a042650e623c3` |
| Source-wheel15712424702 | `job-controls-packages-source-wheel-d193a66eed0e119d39dd0eaa403bc05e12d9e75a`；2,800,814 bytes；`022bd28f5cd5282fd5fdb3c1aa1cb0c8e08cb10616463c69ee8998c1d937e999` |

2026-12-03T13:36:32.266Z 本次实际取得并保存的 API 观察中，两份均为 `expired=false`。
Preview 的 created_at 为 2026-12-03T12:04:13Z、expires_at 为 2027-01-02T12:04:13Z；
source-wheel 的 created_at 为 2026-12-03T11:30:08Z、expires_at 为 2027-01-02T11:30:06Z。
这是本次观察，不承诺未来可用、永久保存或匿名下载；无法取得或核对时停止对应交接，
保留缺件事实，由 owner 转交保留的相同字节和独立确认的 checksum，不能重建同名替代包。

| 两份 ZIP 内相同的文件 | 实际大小 | SHA-256 |
| --- | ---: | --- |
| `tickwitness-0.2.0.dev0-py3-none-any.whl` | 595,695 bytes | `5945905d25d46fd41c6b01ed7c9213e25608efeb820160c1b4e2934886bc5b0d` |
| `tickwitness-0.2.0.dev0.tar.gz` | 2,229,072 bytes | `fc8cb4fd79bb6682962f179d78b767157f18447cd1959e05ad2f5fbd771fcd6e` |
| `preview-manifest.json` | 815 bytes | `1427905da478521f8168e7eb4db46ffbec9882ee42250b7229fd4f13f56c4975` |
| `SHA256SUMS` | 290 bytes | `2b326440ad00d89e9eb892323b17f5d3b37fbd89ad6a5907207e2bbd3840e9f2` |

按[接入指南](user-onboarding.md)先核外层 ZIP，再核同包校验和、manifest 与 wheel/sdist。
从**同一份 PR132 sdist**取得 `examples/sdk/` 的实际 guarded consumer、README、输入和匹配合同，
安装同一组文件内的 wheel，使用独立受支持远端环境的 Python 和 `-I`。
不以旧 PR129 consumer、未来 main 示例、editable、源码 PYTHONPATH 或内部 import 拼接公共 SDK 消费者。

PR132 sdist **已经包含本页与 user-onboarding.md**，其中的 CURRENT129 下载表是其打包时的历史快照；
只有本次 CURRENT132 选择补充不在该旧 archive 内。取得与字节核对以本页 CURRENT132 和接入页的
新选择为准，不跟随包内旧下载表换回 PR129；实际命令、README、示例代码、输入和接口合同仍来自
这份选定的 PR132 sdist。也不把本轮文档自己的新构建自动选作下一个候选。

该示例在构造 Client／调用 SDK 前检查声明的 input_root、store、registry 是否重叠；
合法分离兄弟根、已有健康根和重复调用保持支持。它只是 M0 配置检查，不能保护任意源码树、
并发路径替换或恶意同用户操作；操作者仍须选择自己拥有且位于源码／输入以外的合适输出。
布局拒绝属于示例本地 envelope／exit2，不是新公共 SDKError。

## PR132 自身已接受的技术事实

| 技术面 | PR132 自身事实 |
| --- | --- |
| 完整工程与检查 | Engineering47094795283 自然 A1 的 17/17 作业及当前 20/20 检查 SUCCESS，owner 已接受；不继承 PR130 的失败／恢复记录为自身通过 |
| 布局回归与安装消费者 | 24 项布局回归通过；四个实际 SDK profile 使用各自安装 wheel 和匹配示例，仍在原 SDK32／同一180s 内；原 22 项 RED17FAIL／5PASS 与主动取消的基线后续作业保留，不计成功 |
| 实际两包与源码边界 | 两份实际 ZIP 的 API 摘要、CRC、成员和内文件均核验；各 819 Git blobs／820 sdist 文件、173 wheel 源码模块／179 文件及 RECORD、三项校验和通过；233 个 src／合同／依赖保护文件不变，scope 与实际 consumer/smoke 来自匹配 source |
| 原始日志闭环 | 17 份直取日志和 380 成员日志 ZIP 已取回核验；这属于 PR132 自身运行，不能替代本次新文档 source 的结果 |

manifest 的 published、signed、source_rebuild_verified、test_results_included 均为 false。
这些是实际测试与字节审计，不是作者签名、恶意代码隔离、真实用户参与或获利认证。
下面保留的 PR129 恢复／历史格式 artifact IDs 属于原基线，不重新标注为 PR132 的制品。

## 历史基线 PR129：保留原身份与文件

Darrenus 于 2026-12-03T09:25:34Z（17:25:34 Singapore）实际合并
[PR129](https://github.com/Darrenus/tickwitness/pull/129)。软件仍为 **0.2.0.dev0 开发技术预览**，
没有新增 Release 或 PyPI 发行；[0.1.0a1 历史发行](releases/0.1.0a1.md)保持原身份和边界。

| 身份 | 固定值 |
| --- | --- |
| PR129 source | `7ff23601fd465c404b35792d42f881e9d33597b7` |
| 实际 CI checkout／包 manifest 的 source_commit | `d5fe88743f3481e37f1a630c46c3949e709466aa` |
| Owner merge | `623cc18adc9fc04f6a0a2a1ac1b8b3faf0dfce3b` |
| 三者相同的 Git tree | `a728f51b1e6dcef0244784fc736970c0ef173dd2` |
| 自身远端资格 | [Engineering47066037401](https://github.com/Darrenus/tickwitness/actions/runs/47066037401)，自然 attempt1 的 17/17 job SUCCESS；PR 当前 20/20 checks SUCCESS |

PR head、临时 CI checkout、owner merge 和文件哈希是不同身份。最新 main、同名包或
历史 PR 的绿色不能替代这些值。PR129 先前的失败、修正前 source 和 CLOSED 证据均保留，
没有把失败改名为通过，也没有继承旧 source 的绿色。

### PR129 原固定文件与当时观察

当时交接使用同一 run 的
[preview artifact15703076182](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15703076182)，
名称为 `tickwitness-preview-d5fe88743f3481e37f1a630c46c3949e709466aa`。
实际 ZIP 为 **2,775,587 bytes**，SHA-256 为
`e2b7fab3db00b521e4ca95ae80bf9cdb5da9f8e58b1b3c7c76b8bf3af63ea355`。
2026-12-03 保存的 API 观察为 expired=false、created_at=2026-12-03T09:11:24Z、
expires_at=2027-01-02T09:11:22Z；这是该次观察，不保证未来仍可下载或无需登录。

| ZIP 内的文件 | 实际大小 | SHA-256 |
| --- | ---: | --- |
| `tickwitness-0.2.0.dev0-py3-none-any.whl` | 595,379 bytes | `c99148f93eff39a1ebbfa793bcf966fce604340570cac740be5b3b58273037d4` |
| `tickwitness-0.2.0.dev0.tar.gz` | 2,204,603 bytes | `c39919614522ea60d288a7541ddd079e19e7df243f30b23d3c0afbf7e89e699d` |
| `preview-manifest.json` | 815 bytes | `55f3ccdf8ea44b086ae8c94706aaab38ed3c70587748536acf424eb02ab52740` |
| `SHA256SUMS` | 290 bytes | `7a695aa4e444c0d90288f63a004f2eb9cfc7cd29c7759fc911780378af4f83df` |

另一个实际取得的
[source-wheel artifact15700090753](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15700090753)
ZIP 同为 2,775,587 bytes，SHA-256 为
`fec5af8ecbd71a8041849090a4b8aef92bca4251e65934434fa64afa0c8fe9a3`。
两个外层 ZIP 各自匹配其 API 摘要，内部四个文件已逐字节比较相同；不能把两个 ZIP 哈希互换。

实际包审计逐项绑定了 815 个 Git 文件、816 个 sdist 文件（含生成的 PKG-INFO）、
173 个 wheel 源码模块、179 个 wheel 文件及全部 179 行 RECORD，并核对三个分发校验条目。
两份冻结文档与原 freeze 字节相同；checker、qualifier 和兼容 helper 均匹配实际 sdist
及对应 Git blob。manifest 的 published、signed、source_rebuild_verified、
test_results_included 均为 false；字节核验不是签名、独立作者认证或新发行。

以下历史路线保留原身份，不取代上方 CURRENT132：

- 历史 PR129 路线：先核 ZIP，再核同包校验和与 manifest；从**这一份 sdist**取得
  原随包文档和 `examples/sdk/`，安装同一份已核对 wheel，使用安装环境的 Python 和 `-I`。
  不用 editable、源码 PYTHONPATH、内部模块或移动 main 示例替代公共 SDK 消费者。
- PR110 历史 SDK 基线：保留指南中原 source／b6da checkout／包哈希和原日期；同名
  0.2.0.dev0 不表示它就是 PR129 或 PR132。旧 SDK 材料与后续 CLI／恢复能力必须按路线分开。
- PR94 原技术复验：继续使用 [原 kit、archive、wheel 和可信 pins](alpha-reproduction.md)，
  不以当前 CI 生成的同名 kit 或当前候选 wheel 替换原材料。

无权取得、已到期、字节或预期 pin 不可核对时，停止相应安装／核验并保留缺件事实。
可由 owner 转交保留的**相同字节**及独立确认的 checksum；不静默生成一个同名新包补值。
PR129 的原 sdist 没有其合并后新增的本页交接说明，也没有 PR132 的示例布局预检。
复核该历史包时，运行前须人工确认输入、store、registry 三根互不重叠；不以新说明假定旧代码已有防护。
保留上述旧包字节、pins 和原日期，不把历史路线的文件与 CURRENT132 混用。

### PR129 历史恢复与格式证据：保留原 artifact 来源

以下均属于上述 PR129 source／CI，完整保留其当次实际 artifact IDs；
不作为 PR132 新制品或本轮选择文档已通过的替代，也不认证真人参与。

| 技术面 | 实际证据与结论 |
| --- | --- |
| 完整工程与检查 | 自身 Engineering 自然 attempt1 全部 17 job、当前 20 checks 通过；原日志、实际制品与源码／发行包已取回核验 |
| PR129 四根恢复资格 | [core15698274451](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15698274451)、[Ubuntu15699264560](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15699264560)、[macOS15700580198](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15700580198)、[source-wheel15699907616](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15699907616)：每档完整 G01–G06，合计 4 次技术 PASS、16 次预期 REJECTED、4 次预期 INSUFFICIENT |
| PR129 当次历史格式观察 | 六份报告来自 [inspection15697854350](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15697854350)、[distribution15698918542](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15698918542)、[native Ubuntu15700492893](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15700492893)、[native macOS15701177431](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15701177431)及 [preview core／native15703395310](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15703395310)五组实际 artifact |
| 包与支持材料 | 上述两份实际发行包、Git／sdist／wheel／RECORD／冻结文档及 helper 来源绑定；四个内部发行文件字节相同 |

历史格式面保留原 0.1.0a1 baseline bundle pin
`bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f`，
每个消费者复用原 17 次 guarded 调用中的 FIRST verify，没有新增 CLI 或研究执行。
实际样例是 8 个 CAS 对象加 manifest，共 24,369 bytes。只有 FIRST 调用保留原始进程流；
该次 child PID／version／installed identity 未测即 UNKNOWN，历史 producer 字段不能补成当前身份。
这是 baseline-v1 的离线可读性，不是实际旧 DatasetStore 迁移、原生重放或市场来源认证。

## 按任务选择环境与范围

完整边界以 [支持矩阵](support.md)、[SDK 合同](contracts/python-sdk-v1.md)和各任务合同为准。
CURRENT132 的自身事实见上表；历史恢复／格式的具体 artifact IDs 保持 PR129 来源，不因选择新包扩大能力。

| 任务 | 已验证环境与入口 | 交接边界 |
| --- | --- | --- |
| 核心源码回归 | Ubuntu24.04／macOS15，Python3.12、3.13、3.14 六组合 | 源码回归不等于每种解释器均通过独立安装消费者；native skip 不算原生通过 |
| 核心 CLI 分发安装 | Ubuntu24.04，Python3.12，独立 wheel 安装／不同工作目录 | 不扩成 3.13／3.14 安装资格或任意操作系统支持 |
| SDK 安装、实际消费者与 strict typing | 四个 controls profile，全部 Python3.12；三个 Ubuntu24.04 host profile，一个 macOS26 | SDK 使用独立安装的 core wheel；host profile 名含 native 不表示 SDK 能执行研究 |
| SDK 自有输入准备 | 既有五方法：导入／检查数据、冻结／检查 declaration-v1、受限 development 读取 | declaration-v1 不是 executable-v2；无公共 SDK run／转换桥接，capture 成功不是激活 |
| 受限 CLI 自有研究 | Ubuntu24.04／macOS26，Python3.12，精确 nautilus-trader==1.231.0 | EUR-USD、内置 single_limit_buy_v1、receive-order 时钟和既有预检／预算合同；不是通用加密货币或任意 Python 策略执行 |
| 最小参考恢复 | 四个 controls profile 的固定 DatasetStore 合成演练与记录资格 | 只覆盖固定参考和其格式；没有公开 backup／restore API、任意用户数据恢复或全研究 authority 恢复 |

runner 标签和 py3-none-any 不认证所有架构、发行版或文件系统。Windows、网络文件系统、
未验证云盘挂载／运行时和上游源码编译不在支持范围；安全文件 IO 仍依赖已声明 POSIX、
no-follow、no-replace 与 fsync 能力。M0 只支持现有可信 owner／内置范围；
**M1 DISABLED/not integrated，M2 hosted／跨用户服务 unsupported**。

## #47 完成的内容与保留的恢复限制

[#47](https://github.com/Darrenus/tickwitness/issues/47)原 12h 已由 PR128 首 6h 和 PR129
余 6h 接受完毕，结束最小参考技术范围，不自动追加 02c。已有
[备份演练说明](dataset-backup-rehearsal.md)、[四根合同](contracts/minimum-recovery-gate-v1.md)
和 [故障操作指南](incident-recovery.md)继续定义恢复行为。

四根 checker 只检查可信当前记录的一致性：实际字节／manifest、计数、引用与 B01–B08，
不打开原 Store／SQLite、不独立重跑每一种 Job、ACK 或 campaign。既有历史机制引用
与本次实际四根观察分开。预期拒绝不是成功恢复；跨四档共有 8 次 COMPLETED restore
和 4 次发布后 durability UNKNOWN，不能把 12 次 publication 全部称为成功恢复。

已提交结果的 ACK 丢失按原合同复验／显式确认；真实重跑须用同一原协议新槽。
中断、不完整证据、损坏、WAL／SHM、未知格式和 fsync 未确认保持原拒绝／UNKNOWN与原件，
不退款、重置预算、覆盖旧 ledger、删除 sidecar 或重复执行已提交研究。
固定合成证据不提供生产 RPO／RTO、任意跨版本迁移、真实断电或全平台恢复保证。

## 真人门与当前决定

| 评审维度 | 当前事实 | 仍需的真实证据 |
| --- | --- | --- |
| PR94 外部复验／#24 | 0 attempts／0 successes／PENDING，#24 OPEN | 按原 kit 和 pins 完成真实外部参与及独立评审；owner／CI／AI／automation 不计真人 |
| 自有案例与 beta 激活 | 实际案例清单为空，激活 0；#46 原 12h 仍依赖真人 | 至少 3 位真实外部用户完成自己的研究，其中至少 2 位依靠文档和至多一次有限排错帮助完成；保留实际步骤、归属、完整结果和协助依据 |
| 非作者完成核心流程 | 尚无可核验真实记录 | 非作者使用匹配候选完成支持范围内核心流程；软件自动化通过不能补足 |
| GA 复用观察 | 无真实激活日期，尚未开始窗口；没有可计算复用率 | 至少 2 位已满 30 天观察窗口的外部用户，在各自窗口内自发完成第二个不同研究；同例重跑、代跑或未来意向不计 |
| 独立安全审阅／执行模式 | reviewer UNASSIGNED，NOT_PERFORMED；M1 关闭，M2 不支持 | 按已有安全审阅范围取得独立真人结论；当前 CI、参考控制和 owner 合并不替代它，也不自动启用 M1 |

PR94 技术复验、自有研究激活、研究决定及 GA 复用是不同轨道。SDK 成功或官方样例完成
可以是技术结果；只有按既有定义评审的自有研究才可能激活。有限协助的标准沿用[原采用计划](product/discovery-and-adoption.md#43-自助采用与复用)，没有新增评审数字门槛。
没有真实日期就不从 PR129／PR132 合并、安装成功、本次候选选择或本页创建日启动 30 天窗口，
也不把缺失信息写成 0% 复用。
联系次数、回复、投入和意向在没有证据时均 UNKNOWN；空案例不等于已经证实无人需要。

Viewer／HTTP／MCP 的真实阻塞需求仍 UNKNOWN，当前决定 **DEFER**。
已接受 CLI 可读视图不等于发行了独立 viewer；本轮不新建入口、listener 或遥测。
可选入口不作为核心 beta 的先决条件；若以后选择，仍须分别验收后才能发行。

**继续 ALPHA / HOLD。** 技术参考门已完成，非作者真实流程和 beta 3/2 采用门尚未满足；
记录齐全、绿色 CI、owner 合并、本准备切片或本次候选选择接受均不授权 beta。

## 下一项实际人工行动

1. Owner 安排真实参与者，取得分项同意并确认其自己的研究问题、合法输入、支持路线和预期决定。
   使用 [现有指南](user-onboarding.md)及 [空白记录](templates/onboarding-case-v1.md)；
   没有参与者就保持实际案例清单为空。本页不授权自动外发邮件或消息。
2. 参与者从匹配包在受支持远端环境操作，保留真实命令、包／输入／协议身份、原预算、原始输出、
   停止原因与未执行步骤；数据和同意原件留在批准的私有存储，默认无遥测。
3. 人工按 [评审示例](templates/onboarding-review-examples.md)分别核验真人参与、实际操作者、
   AI／自动化代操作、有限帮助、自己的完整研究结果和参与者确认的决定；未知保留 PENDING，
   失败不删除，也不为了凑激活把样例、未完成或 SDK capture 改名为成功研究。
4. 有真实人类返回后再评审 #46 未选择范围及 #48 尚未满足的采用／发行前提。
   #48 原余5h已选为S16-03b，不在此重选或追加；满足门槛后由owner作新的明确发行决定。
   真实激活才启动各自复用窗口，不提前承诺beta或GA日期。

原 shared5/8/11、golden、PR94、reference24+21=45、600/10/2 与已提交历史保持，
无 reset／refund／已提交研究重跑。原17 Engineering jobs、controls15min、preview900s、SDK32／同一180s不变。
所有项目执行、测试、安装与构建继续仅远端CPU；CURRENT132交接沿原维护预测，当前S16-03b停止决定沿原#48已选择5h，两者不重复计时，
不新增 reader/gate、外联、listener、AWS、主机资格、原24项或旧ACK，不发行新版本，
也不把技术材料计作真人／独立安全。完成此收尾后，没有实际新缺陷或真实回传就不继续增加交接清单。
