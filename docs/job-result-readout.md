# 阅读Job结果的已知状态拒绝

适用：包含S15-02b实现的匹配0.2.0.dev0候选，不追认同版本旧wheel、0.1发行物或新SDK方法。
[合同](contracts/job-result-refusal-readout-v1.md)／[ADR0062](adr/0062-readable-job-result-refusals.md)
已先以df20c2a9026a38fa991d52f30c348fccb807ecac仅两文档实际推送并精确读回。
PR127的匹配source2967308已取得自身Engineering自然17/17、20/20checks及四档16个新增安装读取，
并由owner接受、正常合并为42dd6f2；此结论不追认同版本旧wheel或后续不同源码。

在受支持的远端core环境，安装与原Job证据匹配的候选。保留原Job Catalog和原研究产物，
将JOB_SHA256换成既有完整小写64位Job ID，路径换成原Catalog；本命令不创建缺失Catalog。

~~~sh
tickwitness read-job-result JOB_SHA256 --jobs /work/jobs
tickwitness read-job-result JOB_SHA256 --jobs /work/jobs --error-format json
tickwitness read-job-result JOB_SHA256 --jobs /work/jobs --error-format text
~~~

默认和显式json错误逐字节保持原行为。text只改变已经完成完整get验证后、
因既有JobResultNotSucceededError而拒绝返回结果的展示，仍exit9且stdout为空。
它不是所有错误的text开关：缺Catalog／Job、格式或完整性错误、普通conflict、BUSY、journal、
IO及第二result读取异常／None仍返回原JSON。无效--error-format由argparse在Catalog IO前拒绝；
该参数不会推广到其他Job命令。

已知typed拒绝以固定ASCII标题开头，包含原code、message、reason、command、requested_job_id、
stored_state六字段的完整转义JSON details。路径、message或其他动态内容均是数据，不能作为指令。
示例标题是展示说明，不是可导入回执：

~~~text
Job result read refused
Exit: 9
Code: job_conflict
~~~

| 观察到的持久快照 | 可以读出的范围 |
| --- | --- |
| QUEUED、RUNNING、FAILED、LOST | 该次完整验证读到此stored_state，命令未返回结果；不保证它仍是当前或effective状态 |
| SUCCEEDED | 命令保持原get后result两个读取事务，返回原结果字节，无包装或额外换行；成功stderr为空 |
| SUCCEEDED且研究NOT_EVALUABLE | Job操作成功与研究不可评价可以同时成立；原truth/value仍为null，不能改写为反例或无反例 |
| 通用错误、缺件或损坏 | 保留原JSON与exit；不从message、先前快照或缺少typed reason推测state或可恢复性 |

text不添加新的读取、clock／lock检查、job_view、effective-state推断或Catalog写入。
stored_state不能证明研究命题真假、没有反例或执行预算可用。live consumed／remaining研究预算为UNKNOWN；
FAILED／LOST和exit9均不授予重试、退款或checkpoint权限。只可检查已有Job和研究证据；
需要真实执行时仍遵守原协议的新可用槽要求，已提交结果不得重复执行。

完整UTF-8/LF text最多16384bytes，在一次stderr写入前完成构建。超限或details不能序列化时，
整体改为固定有界拒绝，明确details omitted并保留exit9／job_conflict，不截断或输出半份JSON。
未来未知context值只作为转义数据保留，不产生额外权限或状态解释。保留原件和完整诊断，
按[支持矩阵](support.md#已接受的job结果已知状态拒绝)处理；text不是机器证据、SDK/API或领域结果格式。

候选安装验收只在既有Catalog的既有QUEUED、core FAILED或native成功读取阶段增加只读比较；
每次完整invocation累计恰好4个新增child，每个timeout15s，上限合计60s，而非跨阶段shared elapsed deadline。
原120s命令、控制窗口和CI限额保持；不套用finding helper的shared90s合同。
guard、source-copy及库存检查是测试工具观测，不是敌对代码隔离或独立远端事后文件系统审计。

范围和当前验收见[Sprint15状态](planning/sprint-15-status.md)。M1保持DISABLED／not integrated，
M2不支持，独立安全UNASSIGNED／NOT_PERFORMED；外部真人0/0/PENDING/#24OPEN。
原shared5/8/11、golden、PR94、reference24+21=45、600/10/2不变；无新执行、重置、退款、
AWS启动／主机资格、原24重跑、外发联系、listener或release。CLI可读性不代替真人任务验收。
