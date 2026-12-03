# Sprint 16 最小备份恢复演练状态

更新：2026-12-03 Asia/Singapore。S16-02a／[#47](https://github.com/Darrenus/tickwitness/issues/47)
原12h首6h已选择；自己的远端验证及owner接受PENDING。#47保持OPEN，beta未开放。

## 前置接受与选择依据

Owner接受[PR127](https://github.com/Darrenus/tickwitness/pull/127)，source
2967308fa6578c5610c4a2af88ed8e928b32b482由Darrenus于2026-12-03T05:48:48Z
（13:48:48 Asia/Singapore）正常matching-head合并42dd6f2f9f14bb19c63bd55465ecca865d0ee420，
source／实际CIcefc77c66c1a4065f356f6ed6fa2f3b1877e97d3／merge同treeef55cbfae98af73379f53c538304b1fef8288ef1。
自身Engineering47035504568自然A1全部17job、20/20checks、370项Job focused及四档16个新增
只读调用通过；#44的原12h refined CLI fallback已接受，不是视觉／键盘或真人任务验收。
[S15](sprint-15-status.md)的#43余6h、#45原8h仍UNCOMMITTED；viewer需求UNKNOWN，
实际真人任务试验缺参与者／NOT_READY，不以AI、CI或owner补位。

S16原计划的恢复工作可以独立开展，无需等待条件性viewer发行或虚构真人任务。既有
[故障恢复](../contracts/dataset-fault-budget-v1.md)R01/R02从已知合法输入向NEW store重新发布，
尚未证明从实际备份恢复Catalog和完整CAS。本切片只填补这一证据缺口。

[合同](../contracts/dataset-backup-rehearsal-v1.md)和[ADR0063](../adr/0063-dataset-backup-rehearsal.md)
已以287d92cb264b924fb2d95a6bd90ad7ebbe1a7699仅两文档实际commit/push并逐字节远端读回，
之后才允许实现。冻结文档保留冻结当时的design/PENDING文字；此记录补充实际冻结事件。

## 首6h的交付与验收

仅新增独立演练driver、有意义的driver回归、既有CI集成、完整证据与
[操作说明](../dataset-backup-rehearsal.md)。不修改src、公共CLI/SDK/应用服务、Catalog schema、
证据格式或产品backup API。运行对象均为harness私有0700父目录下新生成的可信合成DatasetStore。

| 项目 | 本切片必须取得的证据 | 当前状态 |
| --- | --- | --- |
| 实际备份与恢复 | B01真实Connection.backup；从已保存备份恢复到新根，Catalog逻辑等价、全physical manifest/CAS包括unindexed与orphan逐字节保持；现有public reader读回 | 自身远端PENDING |
| 入场拒绝 | B02实际同inode EX holder冲突；B03三种sidecar；B04缺件／同大小损坏；B05非空version0／未知version2；B06混合authority根 | 自身远端PENDING |
| 不覆盖与不确定 | B07新根成功、显式重复／已存在空非空目录拒绝；B08真实部分复制前故障NOT_PUBLISHED及发布后fsync EIO为IO_UNCONFIRMED／durability UNKNOWN | 自身远端PENDING |
| 预算与取证 | launch前预扣且不退grant；charged与observed actual分开，原始流／exit／timeout／cleanup、全images及schema/rows/hash可核对 | 自身远端PENDING |
| 原件保留 | 原controls、retention、fault三完整树的所有regularfiles前后binary hash及成员集合相等；不开它们的Store/Catalog | 自身远端PENDING |
| 安装与回归 | 原四个controls profile使用独立core wheel；source-wheel driver来自匹配sdist；新artifact完整保留，原17job与15min不变 | 自身远端PENDING |

EX gate期间不嵌套普通SH reader；source只在释放EX后以create=False读回。源的普通SQLite
WAL/SHM效应另列phase，保留原件且不隐藏RW quiesce；仅恢复working copy可显式兼容准备。
SQL连接存活时不额外raw-open/close同Catalog inode。逻辑等价和数据库物理字节各自记录。

冻结上限为24 charged children、32 operations、8 SQLite backup admissions、8 restore attempts；
每child普通wait≤30s、共享monotonic admission/wait≤180s，holder ready/release≤2s、owned
cleanup/reap单列≤5s。parent launch前预扣child ceiling，startup失败、超时或缺report不退款，
实际未观测为UNKNOWN而非0。原四个controls job15min及所有旧测试／控制上限不增加。

每snapshot≤64个manifest/CAS、每Catalog/CAS≤1MiB、每manifest≤16KiB、总≤8MiB；
原始images总≤64MiB、transcripts总≤8MiB／每child≤1MiB、outer report≤1MiB。
达到界限或缺任何固定case须明确不完整，不能accepted=true或截断成貌似完整的记录。
这些是本实验的操作预算，不是新研究slots，也不保证kernel IO/fsync物理时长。

## 容量与后续决定

| 原父项 | 原预测 | 本次状态 |
| --- | ---: | --- |
| S16-01/#46 | 12h | UNCOMMITTED；3位外部激活／2位有限协助完成的实际门未满足 |
| S16-02/#47 | 12h | 首6h选择本技术spike；余6h UNCOMMITTED；父项OPEN |
| S16-03/#48 | 8h | UNCOMMITTED；采用和关键恢复门通过前不beta |
| S16总计 | 32h | 0accepted＋6selected＋26UNCOMMITTED，实际工时未测量 |

首6h预测为合同1.5＋有界远端演练2＋反例／证据1.5＋runbook／决定1，不挪用S15余14h
或原15h持续质量reserve。稳定72父故事及每父项原容量保持。若固定实验不可行，保留失败
或不完整证据，在#47余6h内提出下一次有界决定，不扩范围或降低oracle。即使此spike通过，
也不关闭#47、不宣称稳定backup服务、跨格式迁移、真实断电、生产RPO≤24h／RTO≤4h或beta。

## 保留的门与共同预算

M1DISABLED/not integrated，M2不支持；安全reviewerUNASSIGNED/NOT_PERFORMED。
[#24](https://github.com/Darrenus/tickwitness/issues/24)外部真人0attempts/0successes/PENDING，
案例表空、联系／回复／意向／协助UNKNOWN，无激活日期或30天复用窗口。
原shared5/8/11、golden、PR94、reference24+21=45、600/10/2不变；无reset/refund/已提交重跑。
所有项目import/test/lint/format/type/build/install/native仅远端GitHub Actions CPU；
不启动AWS、不新做host资格／原24项、不回写旧ACK、不外发联系、不启listener或release。
CI、AI与owner接受不替代外部真人或独立安全审阅；历史CLOSED原件不修改。
