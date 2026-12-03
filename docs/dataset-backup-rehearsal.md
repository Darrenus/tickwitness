# DatasetStore备份恢复演练操作说明

适用：S16-02a／#47原12h首6h的维护者技术spike，2026-12-03 Asia/Singapore。
[合同](contracts/dataset-backup-rehearsal-v1.md)／[ADR0063](adr/0063-dataset-backup-rehearsal.md)
已以287d92cb264b924fb2d95a6bd90ad7ebbe1a7699仅两文档实际推送并精确读回，之后才开始实现。
匹配source d64f515已取得自身远端17／20checks、四档完整B01–B08及原件保留审计，
随PR128由owner接受并合并dd342647。新候选须有自己的证据；此接受不追认旧同版本wheel。
原剩余 6h 的[最小恢复门合同](contracts/minimum-recovery-gate-v1.md)／[故障操作说明](incident-recovery.md)已随 PR129 取得自身 17/20 checks、四档资格与六份兼容观察并由 owner 接受，#47 固定参考技术范围结束。当前仅进行[交接准备](beta-readiness.md)，该新文档 source 自身检查/接受仍 PENDING；不自动扩展恢复或 beta 范围。

## 演练对象与运行入口

当前无产品backup/restore CLI或SDK方法。独立driver只为固定合成DatasetStore生成新fixture、
实际备份、新根恢复和故障观察；不接受用户原目录／archive／callback作为恢复输入。
不要拿它处理已有研究Catalog、ledger、Job、campaign、registry或真实用户数据。旧记录树
只是二进制前后保留校验的对象，不构造它们的Store、不打开／查询它们的SQLite。

所有项目执行在既有GitHub Actions CPU远端完成。Engineering的原四个controls profile
在原dataset-fault演练后、SDK消费者之前使用各自独立installed core wheel运行；
source-wheel profile使用实际匹配sdist中的driver。原17个Engineering检查、controls15min、
旧子进程／控制限额及原研究预算保持。不会为本演练启动AWS或GPU。

下列是既有远端controls任务的接线形状，不是建议在维护者本机执行的产品命令。
路径由该远端job生成，三个source-records树已存在，新的输出路径须尚不存在：

~~~sh
python3 scripts/smoke_dataset_backup.py \
  --python /tmp/tickwitness-controls-core/bin/python \
  --report /tmp/dataset-backup.json \
  --records-dir /tmp/dataset-backup-records \
  --source-records /tmp/job-controls-records \
  --retention-records /tmp/dataset-retention-records \
  --fault-records /tmp/dataset-faults-records
~~~

driver的harness私有0700父目录与源、备份、恢复、失败stage全为新合成对象。记录中的
文件权限和instrumentation只覆盖可信cooperating POSIX环境，不认证恶意owner、同UID攻击、
网络文件系统、物理崩溃或断电持久性。

## 操作顺序与必须核对的原件

1. 保留实际source commit、driver SHA、匹配sdist/wheel、安装解释器和distribution身份。
   远端输出单独artifact包含report和完整records；先读取完整manifest与原始文件，
   不能从绿色check、accepted字段或摘要推断固定case已实际发生。
2. 先取原controls／retention／fault完整regularfile成员集合和binary SHA，包含它们的
   manifests；之后只读字节保存。新演练结束再逐成员比较，不用SQLite查询代替字节保留。
3. 新fixture的源根只允许catalog.sqlite3、objects/sha256、manifests。先打开实际根目录
   inode并取得非阻塞EX gate，再做Catalog／CAS IO；同inode已有holder必须先拒绝。
   sidecar、额外authority namespace、不安全entry、未知schema均拒绝，不自行清理后重试。
4. 在闭合无sidecar的EX阶段校验严格schema和ordered rows，FULL hash所有physical
   manifest与CAS，包括valid unindexed manifest及safe orphan；每份manifest closure／
   canonical report都要成立。全部保留，不能仅备份Catalog可达集合。
5. 使用实际SQLite Connection.backup生成staging Catalog，保存progress／terminal事实，
   再次验证逻辑rows和完整内容、fsync staging后发布完整备份。SQL连接活着时不另外
   raw-open/close同Catalog inode；SQL前后分别记录原始DB images／SHA。数据库物理
   字节相同不是唯一正确性要求，逻辑Catalog和manifest/CAS精确内容分别比较。
6. 从已保存闭合备份复制Catalog image与全physical inventory到NEW sibling stage，
   完整验证再发布到NEW根。已存在空目录、非空目录或显式重复目标必须原样保留并拒绝；
   不覆盖、不merge、不原地修复。rename仅依据harness独占private-parent假设，
   不宣称通用race-safe no-replace。
7. 关闭snapshot SQL、释放EX后，用现有LocalDatasetStore(create=False)及
   list_datasets/get/read_artifacts读源与恢复working copy，比较全部indexed IDs、
   canonical manifests和raw/normalized/report bytes。完整physical inventory另比，
   因public reader不枚举unindexed/orphan。
8. 单独保存普通SQLite生命周期前后DB／sidecar／payload观察。source不隐藏RW quiesce，
   public read若留下WAL/SHM就保留原件；不immutable重开它来补当前rows，未知为UNKNOWN，
   之前phase的rows保持之前的来源。仅恢复working copy可显式执行需要的WAL兼容准备；
   闭合backup原件保留。所有cleanup／reap／partial effects先记录再有界处理。

SQLite官方描述见[Backup API](https://www.sqlite.org/backup.html)、
[immutable URI约束](https://www.sqlite.org/uri.html)及
[Python Connection.backup](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.backup)。
本合同额外要求私有静止源、同inode gate、sidecar拒绝和完整closure验证；不把immutable参数
当成仍有写者／sidecar时安全恢复的替代品。

## 固定案例与失败处置

| Case | 必须看到的实际操作／故障 | 允许得出的结论 |
| --- | --- | --- |
| B01 complete_roundtrip | 两indexed dataset共享CAS、valid unindexed manifest及safe orphan；实际SQLite backup到新根再恢复；全部public bytes与physical inventory匹配 | 固定synthetic内容恢复COMPLETED；不代表生产恢复服务 |
| B02 exclusive_gate | 独立owned process持有实际根EX，ready/PID/dev/inode与退出保留；backup在Catalog/CAS读取前拒绝 | gate REFUSED；不是成功backup |
| B03 sidecar_present | synthetic WAL、SHM、journal三个fresh变体分别拒绝，marker/source保留 | 证明入场sidecar拒绝；不证明真实WAL恢复 |
| B04 content_invalid | 引用CAS缺失与同大小一byte翻转分别拒绝，坏原件保留 | 发现无效内容；不自动repair或补件 |
| B05 unsupported_catalog | 非空version0、未知version2分别拒绝，不初始化／迁移 | 当前格式边界明确；不表示支持一般旧格式 |
| B06 mixed_authority_root | fresh根加入synthetic reservations namespace，在Catalog/CAS IO前整体拒绝 | DatasetStore恢复不复制或回退研究authority |
| B07 existing_destination | 实际backup的新目标首恢复、重复、已存在empty/nonempty目标；原目标逐字节保持 | 首次可COMPLETED；后三项REFUSED，不覆盖 |
| B08 interrupted_publication | 复制真实prefix后注入ENOSPC；完整stage rename后private-parent fsync注入EIO | 前者NOT_PUBLISHED并保留partial证据；后者IO_UNCONFIRMED／durability UNKNOWN，保留完整目标，不升级为成功 |

每个变体保留fault origin／hit／errno、实际phase、published与durability事实。
REFUSED是操作拒绝，NOT_PUBLISHED保留已知部分副作用，IO_UNCONFIRMED保持持久性未知；
readback能证明内容完整也不能补认证fsync失败后的durability。不确定发布不自动重试、
删目标或覆盖。固定case漏跑、预期边界未命中、超界或报告缺损均为不完整／不接受。

## 预算和证据缺损

共享上限24 charged child invocations、32 operation admissions、8 SQLite backup admissions、
8 restore attempts（含known-existing／repeat早拒绝）；parent在launch前预扣child ceiling，
child逐操作核对。startup失败、timeout、部分执行、report丢失都保留原grant，不退款或复用index。
charged与observed starts／completion／publication分开，缺actual观察是UNKNOWN而非0。

每child普通wait≤30s并裁剪到共享180s monotonic admission/wait deadline，holder ready/release
各≤2s；耗尽后不启动新操作／恢复／child。owned cleanup/reap单列≤5s并记录，可能延长
观察walltime；不宣称能preempt kernel IO／fsync。snapshot entries／bytes和总images／transcripts
按[冻结上限](contracts/dataset-backup-rehearsal-v1.md#frozen-operational-budget-and-evidence)检查。
任何限制命中保留已知prefix与明确failure，不能静默截断成完整记录。

下载该source自己的四个`dataset-backup-{core,ubuntu-24.04,macos-26,source-wheel}-{checkout}`
artifacts与focused `dataset-backup-rehearsal` JUnit artifact，核对report引用的完整records、原始stdout／
stderr bytes及exit／timeout／cleanup，独立复算images与完整inventory；再核对protected源
集合与SHA前后相等、实际sdist driver及core wheel绑定。无需且禁止打开旧研究Catalog来核对。
CI树与归档中的原始字节检查不认证作者、真实行情来源或独立宿主隔离。

## 下一步判定

首6h实际演练已接受；原剩余6h现选择S16-02b可执行最小参考门、真实旧格式锚点和故障清单。
父项47在该切片自己的远端证据与owner接受前保持OPEN；接受后结束其最小技术范围，不自动追加02c。
关键失败或缺失证据保留alpha，不扩cap、改oracle或重跑已提交研究来换成功。
当前没有自动备份、公开恢复API、任意用户数据恢复、跨版本迁移、生产RPO/RTO或beta保证。
S18/S19的升级／回滚和扩大规模仍是后续计划。

原shared5/8/11、golden、PR94、reference24+21=45及600/10/2不变；不reset/refund或重跑
已提交结果。M1DISABLED/not integrated、M2unsupported、安全reviewerUNASSIGNED/NOT_PERFORMED、
外部真人0/0/PENDING/#24OPEN，无激活／30天复用窗口。CI／AI／owner不是真人或安全验收；
本步骤不启动AWS、不做新host资格、不回写旧ACK、不联系外部、不启listener、不发行。
