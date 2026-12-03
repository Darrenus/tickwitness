# Sprint 16 最小兼容与恢复验收状态

更新：2026-12-03 Asia/Singapore。S16-02a首6h已随PR128接受；当前唯一活动S16-02b选择
父项47原剩余6h。新切片自己的远端资格与owner接受PENDING；父项保持OPEN，beta未开放。

## 已接受的首6h

Owner接受[PR128](https://github.com/Darrenus/tickwitness/pull/128)，source
d64f515ddcfa29c60b481e48489277819c6d3db3由Darrenus于2026-12-03T07:21:22Z
（15:21:22 Asia/Singapore）实际合并dd34264765053e4882c9d370d84939d72aa3661a。
source、实际CI9105536951fd47bd6cb5a101848cc9e79bd90ded、merge同tree
82a4ba1ebfc7952716d7389eda9a53327fff0493。其自身Engineering47049074344自然A1
17job及20/20checks通过，40新增测试、八个完整runtime各6551collected均已取回核验。

[备份合同](../contracts/dataset-backup-rehearsal-v1.md)／ADR0063先以
287d92cb264b924fb2d95a6bd90ad7ebbe1a7699仅两文档实际push/readback，再实现真实SQLite.backup、
全physical manifest/CAS及NEW-root恢复。四档B01–B08各19操作为5COMPLETED、12REFUSED、
1NOT_PUBLISHED、1IO_UNCONFIRMED；每档3个restore publication只有2个COMPLETED，
另一发布后durability UNKNOWN。跨四档8次完成恢复和4次UNKNOWN，不把发布全部叫作恢复成功。

实际四份backup记录、完整images／raw streams、实际source-wheel／preview包，以及原12份
controls／retention／fault制品3254个原文件已核验。新演练前后清单与实际原文件字节相同，
没有打开旧Store或查询其SQLite。上述接受只适用于该固定源码及材料；旧CLOSED证据不回写，
不继承为本新source的通过记录。[操作范围](../dataset-backup-rehearsal.md)仍是固定合成参考，
不是产品backup／restore API或任意用户目录恢复服务。

PR128合并关联曾使父项47短暂转为CLOSED；剩余6h的范围记录已恢复OPEN／in-progress。
这个状态修正不改变首6h的真实接受，也不把整个原12h提前记作完成。

## 当前剩余6h：完成最小参考技术门

[合同](../contracts/minimum-recovery-gate-v1.md)／[ADR0064](../adr/0064-minimum-reference-recovery-gate.md)
已以0b7ae742184f0d624d89af4700dfe3a4a18e34c9仅两文档实际推送并逐字节读回，之后才实现。
冻结文档保留冻结时的design／PENDING文字；此处补充实际freeze事件。
预测6h为合同1＋实现2＋远端资格2＋runbook／接受记录1，不是实际工时。

| 交付 | 必需当前证据 | 当前状态 |
| --- | --- | --- |
| 四根记录checker | 读取当前controls／retention／fault／backup，检查原manifest、完整文件集、实际字节、raw refs／旧text口径、driver pin、charged与actual、B01–B08原始观察；SDK之后原三树与backup before／after完全相同 | 自身远端PENDING |
| G01–G06资格 | 当前原件正例、未rehash损坏、coherent超grant、删除必需raw stream、coherent升级B08成功、旧copied record与backup inventory矛盾；仅fresh副本变更，原四树保留 | 自身远端PENDING |
| 真实历史格式锚点 | 保留0.1.0a1实际bundle pin bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f，复用六个既有FIRST GUARDED verify回执与原始stdout／stderr，保存完整样例／inventories | 自身远端PENDING |
| 故障操作清单 | [incident guide](../incident-recovery.md)明确保全、既有只读入口、显式写操作、ACK／原槽新尝试、STOP与UNKNOWN；当前事实和已接受历史机制分列 | 文档已准备；不代替演练通过 |
| 完整外层合取 | 四份当前G01–G06、六份历史兼容观察／五组artifact、完整17job／当前20checks及实际source／wheel／sdist／原始payload审计 | 自身远端与owner PENDING |

checker结果为TECHNICAL_PASS_FIXED_REFERENCE／exit0、REJECTED／exit1或
INSUFFICIENT_EVIDENCE／exit2。完整预期B08 UNKNOWN可满足负例判定，仍不是成功恢复；
缺raw bytes、未知actual、不完整coverage不能填0或当作通过。已观察的矛盾不能因后续缺件消失。

本checker只检查可信当前CI记录的一致性，不独立认证作者、原生执行或实际市场历史。
它零子进程／SQLite／native／network，不实例化Store、不恢复数据／authority；
原旧格式可能保存normalized text，只核对真实文件与其声明，不重编码成“原始binary stream”。
core transport-only不能变成native资格；四个根没有的历史／Job／campaign事实不臆造输入。

历史兼容面只在paired opt-in模式要求固定发行pin，默认／自定义example语义不改。
六个既有smoke调用来自inspection、distribution、native Ubuntu／macOS、preview core／native，
保持原N+9 calls／shared90s／child15s，不加identity或health子进程、不新建研究协议。
它只证明原baseline-v1 bundle在当前核验路径可读；B05 schema0／2是合成拒绝，
不能将二者写成真实旧版DatasetStore迁移。未测child PID／version／安装事实保留UNKNOWN。

## 固定预算与保留范围

每次checker跨四根最多4096regular files＋4096directories（8192entries），64MiB/file、
JSON8MiB、actual read256MiB、ordinary monotonic30s、report1MiB；输出NEW且disjoint。
失败也尽可能保存完整前后hash；超限／IO只取得prefix时如实标不完整，不宣称全树不变。
资格driver最多6次in-process checker invocation，预扣不退，shared90s、actual read1GiB、
copies128MiB，零子进程／SQLite／native／network。限额不保证preempt kernel IO。

历史兼容样例8MiB、records16MiB、report1MiB，准备与持久化仍在原90s诊断相位内。
原四个controls job／15min、全部17job、六个既有核验调用、原backup driver／B01–B08及其
24child／32operation／8SQL／8restore／30s／180s限额不增。新增byte-only资格不增加研究slots。

## 容量与明确停止点

| 原父项 | 原预测 | 当前状态 |
| --- | ---: | --- |
| S16-01／#46 | 12h | UNCOMMITTED；3位外部激活／2位有限协助完成仍未满足 |
| S16-02／#47 | 12h | 首6h随PR128接受；原剩余6h为本轮；自身远端和owner接受前OPEN |
| S16-03／#48 | 8h | UNCOMMITTED；采用及关键恢复门达标前不beta |
| S16总计 | 32h | 6accepted＋6selected＋20UNCOMMITTED；实际工时未测量 |

本轮自己的证据完整且owner接受后，结束父项47的最小参考技术范围，不自动追加02c，
不借#46／#48或S15余14h。范围是明确旧格式支持／拒绝、原件保留、固定参考实际备份恢复及
已有故障runbook证据；不是公开backup服务、通用迁移、任意用户数据或生产RPO／RTO保证。
关键失败或缺失当前必需面保持技术门不满足与平台alpha，不靠日历或文档存在补足。

## 保留的产品与真人门

M1DISABLED/not integrated，M2unsupported；安全reviewerUNASSIGNED/NOT_PERFORMED。
[#24](https://github.com/Darrenus/tickwitness/issues/24)外部真人0attempts／0successes／PENDING，
联系／回复／意向／协助UNKNOWN，无激活或30天复用窗口。CI、AI、owner接受不能替代真人或独立安全。
S15原34h保持20accepted＋14UNCOMMITTED，viewer／HTTP／MCP需求UNKNOWN。
原shared5／8／11、golden、PR94、reference24+21=45、600／10／2保持，无reset／refund／已提交重跑。
所有项目import／test／lint／format／type／build／install／native仅远端GitHub Actions CPU；
不启动AWS，不新做host资格／原24项，不回写旧ACK、不外发联系、不启listener或发行／beta。
