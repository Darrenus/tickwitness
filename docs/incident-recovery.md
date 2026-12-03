# 故障诊断、原件保全与最小恢复决策

适用：现有可信owner／development入口和S16最小参考技术范围，2026-12-03 Asia/Singapore。
[合同](contracts/minimum-recovery-gate-v1.md)／[ADR0064](adr/0064-minimum-reference-recovery-gate.md)
已以0b7ae742184f0d624d89af4700dfe3a4a18e34c9仅两文档实际推送、精确读回，之后才开始实现。
匹配 source7ff2360 的当前记录门与历史兼容观察已随 [PR129](https://github.com/Darrenus/tickwitness/pull/129) 获得自身完整远端证据并由 owner 合并623cc18接受。#47 固定参考技术范围结束；本次[交接准备](beta-readiness.md)文档修订仍需自身检查/接受，不扩展下面的处置规则或产品恢复能力。

先记录真实命令、包／源码／解释器来源、冻结ID、stdout／stderr原字节、退出码、时间和当前目录。
保留原Catalog、CAS、manifest、ledger、registry、Job／campaign记录、所有sidecar和诊断。
若读取被拒绝或观察不完整，保留已知前缀与UNKNOWN；不要用空目录、0用量或假成功补齐。
原件保全是诊断材料，不把打开中SQLite路径的普通拷贝称为一致、可恢复备份。
旧记录若仅保存normalized text，按原口径保全并注明，不从文字倒造“原始binary stream”。
原件放在受控位置；对外分享按已有许可／脱敏流程提供副本，不改原件或pin，不默认展开完整私有策略。

本页列出的产品命令须在匹配支持矩阵的远端环境显式执行。将大写ID和`/owner/...`替换为
原有真实值；预期pin来自已冻结可信记录，不能为适配损坏输入临时重算后接受。
示例不调用confirmation、不创建新的研究协议，也不把同版本号当作相同wheel字节。

## 先选择处置路径

| 观察／症状 | 先保全与只读诊断 | 允许的下一步或必须停止的条件 |
| --- | --- | --- |
| 当前最小恢复门缺件、超限、未知actual或格式不支持 | 保留四个原记录根、其manifest、报告和完整／不完整inventory；读取对应检查理由 | INSUFFICIENT_EVIDENCE不是通过。补取同次已产生的完整原件；不重新执行研究来补一个想要的结果 |
| 原件hash不匹配、actual超过charged、core被冒充native、B08未知被改成成功 | 保留矛盾原件与源pin；检查实际字节和依赖引用，不只读accepted | REJECTED保持非通过；先修复判定器／输入交接问题并取得本source自己的验证，不改原记录换通过 |
| 旧baseline bundle需要兼容判断 | verify-evidence只读核验完整包；核对下表实际发行锚点与当前兼容报告 | 无效／缺件就拒绝并索取完整包；不改旧manifest、生成替代历史ID或推断数据库迁移支持 |
| Job看似仍RUNNING，但worker或coordinator已消失、lease过期或时钟倒退 | inspect-job --events保留stored／effective状态与时钟诊断；原Catalog和lease事件不改 | 只读诊断不持久改状态。需要显式当前owner reconciliation时才用reconcile-jobs；它显式持久化符合条件的LOST，不resume、退款或授予新槽 |
| 返回／ACK丢失，但原研究outcome可能已提交 | 先inspect-reduction-job或inspect-reduction-attempt核对原nonce／reservation／intent／outcome／closure，再读Job结果 | 有效已提交结果或失败只复验／按原合同显式ACK，不重新跑native。Job的SUCCEEDED或ACK成功仍不等于研究命题成立 |
| reserved_without_intent、reserved_unfinalized或未确认发布 | 保留原reservation、准备对象、intent／outcome及缺失事实；用原pins只读审计 | 未终结不表示确认失败，也不退款。真正再次执行必须由既有显式retry路径从冻结origin消费同一原协议新槽；不能复用原nonce或复制旧ledger获额度 |
| campaign时间、存储、评估次数或原协议attempt预算终止 | inspect-bounded-search-campaign核对预算头、每次入场、已提交结果、停止原因和未派发后缀 | 保留committed payload；停止不是整份计划完成，未派发不算已评估。不得删除运行根、改预算／elapsed或用新plan克隆原额度来“继续” |
| 取消intent、deadline／resource故障或scratch仍存在 | inspect-job-control与inspect-job-resources核对实际stop、cleanup、lifetime与观测来源 | intent被接受不等于实际停止／回收。仅原合同证明inactive且owned的一个Job可显式reclaim；live／替换路径／未知lifetime时保留诊断并STOP，不猜PID或删其他目录 |
| DatasetStore保留对象损坏或引用缺失 | 先保留坏原件、全部closure／sidecar和真实拒绝；匹配条件下再用inspect-dataset | 普通内容reader会拒绝，retention READY的protected payload可能仅stat过。R01/R02的已知合法源到NEW store恢复只在其固定资格范围内；没有任意用户数据自动修复入口 |
| sidecar存在、根混入authority、未知Catalog或不安全entry | 保留完整根及WAL／SHM／journal，记录具体入场拒绝 | 备份演练拒绝此根。不得删除sidecar、隐藏RW checkpoint、混合namespace或把旧研究authority副本覆盖live状态；不支持时STOP |
| retention为PARTIAL或IO_UNCONFIRMED | 保留原sealed plan、已知unlink前缀、逻辑字节及errno／同步事实；读原合同 | 只有该retention合同允许的显式原plan重试，且须重新验证当前目录。不得泛化为备份发布UNKNOWN的自动重跑，或声称历史释放字节／durability已恢复 |
| 备份／恢复发布前部分写入或发布后fsync未确认 | 保留部分stage或完整已发布目标、源、原始流、故障来源与当前观察 | NOT_PUBLISHED保留已知部分；IO_UNCONFIRMED／durability UNKNOWN不升级成功。内容读回不能补认证同步；不自动删目标、覆盖或重复恢复 |

## 已存在的只读入口

这些入口不授予恢复执行权限。读取可能因IO／并发／格式问题被拒绝；保持原错误分类。
尤其不能把Job的read-conflict9套用为DatasetStore忙／损坏的错误码。

~~~sh
tickwitness inspect-job JOB_SHA256 --jobs /owner/current-jobs --events
tickwitness inspect-reduction-job JOB_SHA256 --jobs /owner/current-jobs
tickwitness read-job-result JOB_SHA256 --jobs /owner/current-jobs --error-format text
tickwitness inspect-job-control JOB_SHA256 --jobs /owner/current-jobs
tickwitness inspect-job-resources JOB_SHA256 --jobs /owner/current-jobs
~~~

inspect-job区分stored与effective状态；COORDINATOR_LOST、LEASE_EXPIRED、CLOCK_UNCERTAIN
是诊断，不是静默写回。read-job-result的QUEUED／RUNNING／FAILED／LOST拒绝只描述那次
已校验的持久快照；text只适用于这一既有typed拒绝，通用错误仍按原JSON处理。
成功结果仍为原始payload，NOT_EVALUABLE及null真值保持原含义。
resource的RSS／cleanup逻辑字节是有口径的观测，不自动成为整树RAM或总磁盘quota。

~~~sh
tickwitness inspect-reduction-attempt ATTEMPT_SHA256 /owner/inputs/prepared-prefix \
  --expected-preparation-id PREPARATION_SHA256 \
  --expected-bundle-id BUNDLE_SHA256 --expected-report-id REPORT_SHA256 \
  --input-root /owner/inputs --source-evidence portable/source \
  --runs /owner/original-runs

tickwitness inspect-reduction-run RUN_SHA256 \
  --input-root /owner/inputs --source-evidence portable/source \
  --runs /owner/original-runs

tickwitness inspect-bounded-search-campaign PLAN_SHA256 \
  --plans /owner/plans --store /owner/data --registry /owner/registry \
  --runs /owner/original-runs
~~~

有效的失败／未终结恢复报告可以exit0；必须读status、recovery、completeness和实际outcome。
没有matching reservation只是当前观察，不表示可重新建立authority、原用量为0或可免费执行。
campaign检查不启动supervisor／native、不reserve、不补写停止，也不重计elapsed。

~~~sh
tickwitness verify-evidence /owner/portable-baseline-bundle
tickwitness inspect-dataset DATASET_SHA256 --store /owner/current-data
tickwitness plan-dataset-retention --store /owner/current-data
~~~

inspect-dataset使用create=False，但普通SQLite生命周期仍可能留下WAL／SHM；
它不是取证字节不变的承诺。先保全原观察，不能把正常reader效应隐藏为备份EX阶段零写入。
plan-dataset-retention成功报告BLOCKED仍是有效读取，不是删除权限；READY不代表全部
protected raw／normalized／report payload已经内容校验。不要把维护plan当作损坏数据修复工具。

## 需要显式选择的写操作

先完成上面的诊断，并满足各自合同要求。下列命令不是自动恢复序列，也不新增checkpoint。

~~~sh
tickwitness reconcile-jobs --jobs /owner/current-jobs

tickwitness recover-reduction-job PARENT_JOB_SHA256 \
  --recovery-key operator-ack-1 --jobs /owner/current-jobs
tickwitness run-job ACK_JOB_SHA256 --jobs /owner/current-jobs
tickwitness read-job-result ACK_JOB_SHA256 --jobs /owner/current-jobs
~~~

ACK请求只排队；真正执行还须使用其返回的ACK Job ID。显式recovery重新核对已提交outcome，
不会因为旧Job失败／丢失就再跑engine；ACK wrapper也可能包含已提交failure。
相同descriptor／key的幂等读取和新的恢复key有各自合同，不能通过换Catalog或恢复旧副本绕过。

~~~sh
tickwitness retry-reduction-job PARENT_JOB_SHA256 \
  --retry-key operator-retry-1 --jobs /owner/current-jobs
tickwitness run-job NEW_JOB_SHA256 --jobs /owner/current-jobs
~~~

真实retry只在原协议有新槽且原状态／准备／family约束满足时执行，从冻结origin起跑；
它不是原attempt第二次执行。读到已提交outcome时原合同转向ACK；耗尽不能借新key退款、
抬高cap或重建ledger。原5／8／11、golden、PR94及本次来源／slot历史分别保留。

需要回收owned scratch时，按控制合同先核对实际停止和lifetime，再显式选择一个Job：

~~~sh
tickwitness reclaim-job-workspaces JOB_SHA256 --jobs /owner/current-jobs
~~~

该操作取得Catalog ownership并显式reconcile，不是只读检查；不能扫描／删除无关workspace，
也不能用cleanup成功表示研究结果、预算或宿主进程树已被全局恢复。

只有retention原合同允许的显式重试才使用同一原plan及pin：

~~~sh
tickwitness apply-dataset-retention --store /owner/current-data \
  --plan /owner/original-retention-plan.json --expected-plan-id PLAN_SHA256
~~~

M01的已知删除前缀与M02的同步未知有不同恢复事实；后续观察到absence或新一次fsync成功
不能重构一份不存在的历史成功回执。当前root／references／fingerprints不再匹配时拒绝原plan。
本轮没有产品backup／restore命令，不能把固定合成driver当成处理用户任意目录的工具。

## 格式与当前技术资格

| 对象 | 明确边界与证据 |
| --- | --- |
| 真实旧baseline bundle | [0.1.0a1发行](releases/0.1.0a1.md)原样例pin为bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f；本轮在六个既有guarded verify中的同一次回执增加显式锚点观察，当前本source待验证 |
| 当前固定参考DatasetStore | schema1／manifest v1的实际备份和NEW-root恢复随PR128接受；本轮四根记录门检查其事实一致性，不重新执行SQLite或研究 |
| Catalog version0／version2 | B05是非空0／未知2的合成拒绝证据，不是实际0.1数据库迁移资格 |
| 研究authority及其他格式 | ledger／registry／Job／campaign不属于DatasetStore恢复输入；任意跨版本或任意用户数据恢复未资格，保留原件并STOP |

当前门分两面，不能互相填补缺失输入：

- 四个controls profile各在SDK之后读取当前controls／retention／fault／backup四个记录根。
  checker检查原manifest、完整文件集、实际字节、raw refs／旧normalized text的各自口径、
  预扣与actual、原三树的before／after绑定、B01–B08和固定driver pin；不打开旧Store／SQLite。
- 另六个既有smoke_evidence.py调用产生历史兼容观察：inspection、distribution、
  native Ubuntu／macOS、preview core／native，共五组always-upload artifact。
  复用FIRST GUARDED verify，原N+9调用／90s／每次15s不变，没有新增CLI或研究执行。
  只记录requested executable；当前child PID／version／安装事实未测即UNKNOWN，
  不能借旧回执producer字段填成当前环境身份。

四根checker的TECHNICAL_PASS_FIXED_REFERENCE／exit0只说明其固定输入事实完整一致；
REJECTED／exit1保留字节或语义矛盾；INSUFFICIENT_EVIDENCE／exit2保留缺失、未知、
IO、不支持或限额。B08完整预期UNKNOWN可以满足负例判定，但仍不是成功恢复。

G01–G06使用原件或fresh disposable copies：正例、未rehash损坏、coherent actual超grant、
删除必需raw stream、coherent升级B08成功、修改旧copied record而保留原backup inventory。
每个refusal／insufficient case要保留实际checker输出和故障来源；原四树始终不改。
checker本身零子进程／SQLite／native／network，资格driver在同进程最多6次调用，
不创建恢复动作。具体参数、源SHA、原始payload与是否完成以当前工作流／PR实际记录为准。

完整最小技术接受要求四份当前G01–G06、六份历史兼容实际观察、原完整17job／20checks及
源码／真实wheel／sdist／原始制品审计的合取，当前本source自己的证据与owner接受PENDING。
单个exit0、绿色UI、runbook存在、历史接受记录都不能代替缺少的当前面。

## 既有机制与历史证据索引

下表是已接受机制的来源，不表示四根checker本轮重新评价了所有Job／campaign状态。
新的实际记录和历史引用必须在验收表分列；不可将unit fixture算成原生中断或真人复验。

| 处置机制 | 合同与已接受来源 |
| --- | --- |
| stored／effective Job、LOST与只读冲突 | [Job lifecycle](contracts/job-lifecycle-v1.md)，[PR101](https://github.com/Darrenus/tickwitness/pull/101)；窄journal修正见[PR123接受记录](planning/s15-journal-turnover-2026-11-29.md) |
| 原attempt四种恢复观察 | [只读恢复合同](contracts/reduction-attempt-recovery-v1.md)，[PR102](https://github.com/Darrenus/tickwitness/pull/102)；未终结与committed failure／result不混合 |
| 显式原槽retry、已提交outcome ACK | [followup合同](contracts/job-followups-v1.md)，[PR104](https://github.com/Darrenus/tickwitness/pull/104)；无跨Catalog／ledger原子事务或checkpoint |
| 取消、deadline、资源与scratch | [controls](contracts/job-controls-v1.md)、[resources](contracts/job-resources-v1.md)，[S10](planning/sprint-10-status.md)／[S11](planning/sprint-11-status.md)接受记录 |
| 时间／存储／attempt预算终止 | [campaign预算](contracts/campaign-budgets-v1.md)，[S07实际资格](planning/sprint-07-status.md)；保留committed结果与未派发后缀 |
| retained损坏、missing、PARTIAL／fsync未知 | [故障预算](contracts/dataset-fault-budget-v1.md)、[retention](contracts/dataset-retention-v1.md)，[PR108](https://github.com/Darrenus/tickwitness/pull/108)实际演练 |
| 真正从备份恢复与目标不覆盖 | [B01–B08合同](contracts/dataset-backup-rehearsal-v1.md)，[PR128](https://github.com/Darrenus/tickwitness/pull/128)实际四档完整记录；发布后UNKNOWN不升级 |

所有项目执行继续仅远端CPU。原shared5／8／11、golden、PR94、reference24+21=45、600／10／2
不变，无reset／refund／已提交重跑。M1DISABLED/not integrated、M2unsupported、安全reviewer
UNASSIGNED/NOT_PERFORMED、外部真人0/0/PENDING、[#24](https://github.com/Darrenus/tickwitness/issues/24)
保持OPEN，无激活／30天复用窗口。本页不启动AWS、不做新host资格、不回写旧ACK、不外发联系、
不启listener或发行。技术最小恢复范围不提供任意数据恢复、生产RPO／RTO、真实断电、beta、
采用或独立安全保证；S18／S19扩展范围另行验收。
