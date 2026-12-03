# Beta 就绪度与当前候选交接：ALPHA / HOLD

记录日期：2026-12-03，Asia/Singapore。**当前决定为 ALPHA / HOLD，未开放 beta。**
本页是 [S16-03a 准备范围](planning/s16-beta-preparation-2026-12-03.md)内的人工审阅与交接记录，
父项 [#48](https://github.com/Darrenus/tickwitness/issues/48)原 8h 中的首 3h 已随
[PR130](https://github.com/Darrenus/tickwitness/pull/130)接受，余 5h
保持 UNCOMMITTED。它不新增软件状态、可执行门禁、采用计数器或发行权限；#48 与
[#46](https://github.com/Darrenus/tickwitness/issues/46)仍 OPEN。

下面的技术通过属于已经接受的 PR129 固定候选。本页在其合并后新增，不包含于 PR129
的 sdist，也不是旧包已经运行过的新说明。PR130 的文档准备自身 20 项当前检查通过后，
由 Darrenus 于2026-12-03T11:00:39Z 合并为
`7da60736bace9a46c827bb1f02b539824742a730`；其 source970f82b、实际CI dcfde3
与 owner merge 同 tree194f7e9。A1 未取得 runner 的失败及 A2 定向恢复分别保留。
这接受交接说明，不把 PR130 的构建替换为本页固定交接包。

当前另行推进[既有 SDK 示例布局维护](planning/s16-sdk-consumer-layout-2026-12-03.md)，
仅记入原质量 reserve；修复版自身远端资格与 owner 接受仍 PENDING。
**固定 PR129 包中的示例没有这次布局预检。** 使用旧包时，须在运行前人工确认声明的
输入、store、registry 三根互不重叠；不以同版本号或本页新文字假定旧代码已有防护。
新修复包及其匹配示例须独立验证和选择，不替换旧包字节或混用材料。

## 已接受候选的身份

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

## 交给参与者的固定文件

当前交接优先使用同一 run 的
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

按 [接入指南](user-onboarding.md)先选路线，再取得该路线匹配的文件：

- CURRENT PR129 路线：先核 ZIP，再核同包校验和与 manifest；从**这一份 sdist**取得
  原随包文档和 `examples/sdk/`，安装同一份已核对 wheel，使用安装环境的 Python 和 `-I`。
  不用 editable、源码 PYTHONPATH、内部模块或移动 main 示例替代公共 SDK 消费者。
- PR110 历史 SDK 基线：保留指南中原 source／b6da checkout／包哈希和原日期；同名
  0.2.0.dev0 不表示它就是 PR129。旧 SDK 材料与后续 CLI／恢复能力必须按路线分开。
- PR94 原技术复验：继续使用 [原 kit、archive、wheel 和可信 pins](alpha-reproduction.md)，
  不以当前 CI 生成的同名 kit 或当前候选 wheel 替换原材料。

无权取得、已到期、字节或预期 pin 不可核对时，停止相应安装／核验并保留缺件事实。
可由 owner 转交保留的**相同字节**及独立确认的 checksum；不静默生成一个同名新包补值。
本页和本轮新接入说明是包外补充记录，不能冒称已经包含于旧 PR129 包内或通过其随包文档资格。所选 sdist 若仍列旧候选下载表，只保留为其历史身份快照；本次 CURRENT 下载/字节核对以本页 PR129 表和接入页为准，实际操作材料仍来自同一所选 sdist，不循旧链接另换包。

## 当前实际技术证据

以下均属于上述 PR129 source／CI，不代表本轮新文档 source 已通过，也不认证真人参与。

| 技术面 | 实际证据与结论 |
| --- | --- |
| 完整工程与检查 | 自身 Engineering 自然 attempt1 全部 17 job、当前 20 checks 通过；原日志、实际制品与源码／发行包已取回核验 |
| 当前四根恢复资格 | [core15698274451](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15698274451)、[Ubuntu15699264560](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15699264560)、[macOS15700580198](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15700580198)、[source-wheel15699907616](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15699907616)：每档完整 G01–G06，合计 4 次技术 PASS、16 次预期 REJECTED、4 次预期 INSUFFICIENT |
| 实际历史格式观察 | 六份当前报告来自 [inspection15697854350](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15697854350)、[distribution15698918542](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15698918542)、[native Ubuntu15700492893](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15700492893)、[native macOS15701177431](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15701177431)及 [preview core／native15703395310](https://github.com/Darrenus/tickwitness/actions/runs/47066037401/artifacts/15703395310)五组实际 artifact |
| 包与支持材料 | 上述两份实际发行包、Git／sdist／wheel／RECORD／冻结文档及 helper 来源绑定；四个内部发行文件字节相同 |

历史格式面保留原 0.1.0a1 baseline bundle pin
`bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f`，
每个消费者复用原 17 次 guarded 调用中的 FIRST verify，没有新增 CLI 或研究执行。
实际样例是 8 个 CAS 对象加 manifest，共 24,369 bytes。只有 FIRST 调用保留原始进程流；
当前 child PID／version／installed identity 未测即 UNKNOWN，历史 producer 字段不能补成当前身份。
这是 baseline-v1 的离线可读性，不是实际旧 DatasetStore 迁移、原生重放或市场来源认证。

## 按任务选择环境与范围

完整边界以 [支持矩阵](support.md)、[SDK 合同](contracts/python-sdk-v1.md)和各任务合同为准。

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
没有真实日期就不从 PR129
合并、安装成功或本页创建日启动 30 天窗口，也不把缺失信息写成 0% 复用。
联系次数、回复、投入和意向在没有证据时均 UNKNOWN；空案例不等于已经证实无人需要。

Viewer／HTTP／MCP 的真实阻塞需求仍 UNKNOWN，当前决定 **DEFER**。
已接受 CLI 可读视图不等于发行了独立 viewer；本轮不新建入口、listener 或遥测。
可选入口不作为核心 beta 的先决条件；若以后选择，仍须分别验收后才能发行。

**继续 ALPHA / HOLD。** 技术参考门已完成，非作者真实流程和 beta 3/2 采用门尚未满足；
记录齐全、绿色 CI、owner 合并或本准备切片接受均不授权 beta。

## 下一项实际人工行动

1. Owner 安排真实参与者，取得分项同意并确认其自己的研究问题、合法输入、支持路线和预期决定。
   使用 [现有指南](user-onboarding.md)及 [空白记录](templates/onboarding-case-v1.md)；
   没有参与者就保持实际案例清单为空。本页不授权自动外发邮件或消息。
2. 参与者从匹配包在受支持远端环境操作，保留真实命令、包／输入／协议身份、原预算、原始输出、
   停止原因与未执行步骤；数据和同意原件留在批准的私有存储，默认无遥测。
3. 人工按 [评审示例](templates/onboarding-review-examples.md)分别核验真人参与、实际操作者、
   AI／自动化代操作、有限帮助、自己的完整研究结果和参与者确认的决定；未知保留 PENDING，
   失败不删除，也不为了凑激活把样例、未完成或 SDK capture 改名为成功研究。
4. 有真实返回后再评审 #46 与 #48 的剩余范围，另行选择 #48 余 5h；满足门槛后由 owner
   作新的明确发行决定。真实激活才启动各自复用窗口，不提前承诺 beta 或 GA 日期。

原 shared5/8/11、golden、PR94、reference24+21=45、600/10/2 与已提交历史保持，
无 reset／refund／已提交研究重跑。所有项目执行、测试、安装与构建继续仅远端 CPU；
本准备不启动 AWS、不重跑原 24 项或旧 ACK，不发行新版本，也不把技术材料计作真人／独立安全。
