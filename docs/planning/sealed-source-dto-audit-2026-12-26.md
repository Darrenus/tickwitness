# R2-01c：封存 source-v2 DTO 的只读可适配性审计

日期：2026-12-26 UTC。执行 [#156](https://github.com/Darrenus/tickwitness/issues/156)。用户已接受 [PR155](https://github.com/Darrenus/tickwitness/pull/155)，基线为 `b0c6c33c2e82b8a1b9f04564eca96d685ed45195`。本轮从原 R2-01 剩余容量中选择 **4h**，先冻结输入、语义、远端资源、私有权限和回传合同，再实现与验证。它承接[产品现货边界](../contracts/product-spot-adapter-v1.md)和[合成预检](../contracts/spot-synthetic-preflight-v1.md)，采用新的 [ADR0075](../adr/0075-read-only-sealed-dto-admissibility.md)及[独立只读审计合同](../contracts/sealed-source-dto-audit-v1.md)／[机器profile](../../research/contracts/sealed-source-dto-audit-v1.json)，不修改或借用原两种语言的准入。新format为 `tickwitness.sealed-spot-dto-audit.v1`，不是产品general record或155 synthetic request。

本轮回答一个有限问题：**已封存的 source-v2 DTO 实际保留了哪些结构、origin 和控制证据，哪些产品适配所需信息仍不可知？** 它只读取已选两份 DTO，不生成产品 observation、重建状态、执行回放或研究。真实字节尚未因本计划的起草而被读取；新语义与机器合同必须先独立发布并精确读回，代码和私有执行资格随后分别成立。

## 容量和交付边界

| 容量项 | 当前口径 |
| --- | --- |
| R1 原32h | 已接受工程结果；live／业务就绪不因此完成 |
| R2-01 原16h | 01a合同4h＋01b合成预检4h accepted；01c只读审计4h selected；余4h UNCOMMITTED |
| R2-02／R2-03 | 原10h／8h继续 UNCOMMITTED |
| R2 总34h | 8h accepted＋4h selected＋22h UNCOMMITTED |
| 原专项／日常质量 | 198h／90h不增；actual effort UNMEASURED |

4h预测包含合同、实现、必要远端回归、私有合成资格、一次有界真实审计、取证和审阅，不从90h再次计价，也不是实测工时或完成保证。若完整验收不能纳入选定范围，应在实际读取前缩小交付或等量后移未来未选工作；不恢复旧容量、不削减负例。后续 CASH／worker 候选改记 R2-01d，余4h仍未选择，也不保证能完成 CASH、完整 crosswalk、PIT 或纵向链路。

| 本轮选择 | 本轮不执行／不授予 |
| --- | --- |
| 独立关闭格式、输入身份与单次只读工程准入 | 旧 v2 转换、raw 重解释、重新取数或补最新 metadata |
| DTO framing／shape、origin／计账关系和 opaque 控制库存 | 产品 observation_id、完整 source→product crosswalk、状态或UTC/PIT时间线 |
| 完整、部分、非法及 UNKNOWN 的分别返回 | NativeInstrument、Money／CASH、策略、engine／worker执行、DatasetStore写入 |
| owner-private CPU 审计和完整回传／清理／ACK | 研究槽、Protocol／Budget／ledger、新 Agent 工具、模型调用 |
| 现有 M0 下的受信代码资源约束 | M1、host-group／kernel隔离、托管多租户、Beta或稳定版资格 |

原 source-v2 PASS 只作为限定来源的既有证据。6,807 等旧计数不是新审计的预置通过条件；新流必须自己完成 EOF、hash、fstat 和计账验证。新审计也不能把真实 DTO 转写成155的 synthetic request，借合成声明替代来源准入。缺失 control 值、作用域或时间不由相邻行、最终 book、后续 bootstrap 或计数补齐。

## 先冻结精确原件和权限

旧 `offline-v2` delivery manifest 的身份为 SHA256 `d5e17d1358926808000ca33305d3931035c3dd6b66d2311eb11b4d2194e1904c`，49917B，CLOSED。只允许从其成员元数据选择以下两个完整原件；不打开其余成员，不扫描目录，不取 raw 或 `metadata.original.json`。

| 原件（相对旧 v2 case） | 精确bytes | SHA256 |
| --- | ---: | --- |
| `evidence/actual-50644958174/decrypted/source-events.jsonl` | 7199395 | `6bd2ffb03e7c7efde8a7631ee3d6e9960d389a4d0ed5a912f248764857f84cd5` |
| `evidence/actual-50644958174/decrypted/dispositions.jsonl` | 15178575 | `a8b9992fc4377125fa16c9ff2089c2e1825bb6e578370b01dcd343ab3aab8c15` |

总量为 **22377970B**。包内 input manifest 只绑定旧 manifest、source-v2 profile、本轮新audit profile及这两个原路径／size／hash，不绑定包含它自身的packet commit／blob／cipher／gzip／tar或manifest hash，避免自引用。包内仅允许 `source-events.jsonl`、`dispositions.jsonl` 和不含原行的 input manifest，恰3个 flat regular 成员；禁止链接、PAX、devices、重复、绝对或越界路径。

packet制作后，由**包外 prospective admission记录**绑定其private commit／blob、cipher／认证后gzip／tar／manifest hashes，以及source／harness和private controls结果；先独立精确冻结并读回该记录，再actual dispatch。未知hash不填猜测值，包内manifest不反向引用这份包外记录。

第一次 payload 读取前，语义／资源／权限合同必须已经允许限定的 opaque transport 准备；公共代码回归及完整private synthetic controls返回／ACK先通过，再按指定路径复制／hash／打包／加密原 bytes，不在本机解析 DTO 或运行项目审计。包外packet身份记录在制作后、actual dispatch前另行精确冻结／读回，不要求尚未制作的包先提供自引用hash。封存原件不 chmod、不重写、不裁剪或重排序；不能重解整个旧 custody 包作为便利输入。所有实际语义解析仅在远端新只读 worker 中进行。

传输使用新专用公开证书 `research/spikes/source_dto_audit/transfer.cert.pem`，1497B，SHA256 `139870b1eca060d9d7ccf4cddb21f706e4829d8e92cfaeb9685c227c9d425a84`。它只用于本轮临时 input transfer，不是登录凭据；对应私钥由 root 保存在 case 外，从未进入 Git。新 Actions secret 名为 `TW_SOURCE_DTO_AUDIT_TRANSFER_KEY_20261226`：公共源码远端回归先PASS，再配置此临时key供新private authenticated synthetic controls；完整same-harness controls返回／ACK之后才可能实际准入。不得要求authenticated controls在没有其专用key时先通过，不在聊天、命令输出或制品中暴露值。

该凭据的固定准入截止为 **2026-12-27T19:00:00Z**。GitHub secret没有本计划可依赖的自动TTL删除机制，不能冒称时间到会由平台删除；supervisor在该UTC之后拒绝使用input key或启动／继续worker，受保护的input-decrypt／semantic-worker阶段deadline还须受其剩余时间限制。公开证书自身 `notAfter=2027-01-02T19:32:04Z` 不是准入窗口。该新工程凭据停止点不延长任何旧clock；过期后只允许在原global／job剩余内cleanup／seal、已有加密结果返回／读取和控制面撤销，不重新读取／解释DTO。return公钥加密不需要临时input key，但也没有新的240s时钟。

返回继续使用既有公开 `research/spikes/tardis_sample/recipient.cert.pem`，1497B，SHA256 `1da3f76da5e5abd90318462378815e0bcb741539bb2199d4addfe0b52a3ee38f`；原 custody 私钥绝不 remote。不得复用旧 transfer secret、GLM secret 或把 Apache-2.0／加密误作行情公开授权。

## 私有远端参考路径

选择新的 `.github/workflows/source-dto-audit.yml`，仅在 `Darrenus/tickwitness-private-validation`、`private=true`、`actor` 和 `triggering_actor` 均为 `Darrenus`、手动事件及精确 `source-audit-controls`／`source-audit-run` refs 下运行。目标是 **ubuntu-24.04／Python3.12、trusted M0**，不需要 GPU 或启动 AWS。

root 已以 fresh metadata 确认该私有库 private、仅 Darrenus admin、default branch 为 `validation`、当前 secret 列表为空。这是前置 owner readback，不代表 M1、可用容量或本轮 effective limits 已通过；实际 admission 仍绑定精确 repo／workflow／ref／run_attempt1／source／harness。旧转换 workflow **461497506** 必须保持 disabled，不 enable、不 dispatch，也不通过修改旧配置执行新任务。

私有最小 harness 只装载本审计必需代码、合同、合成 tests 和新 workflow；不在 private 重跑 public17jobs。公共 source SHA、private harness Git SHA、每个 protected 文件的 SHA 和实际 `GITHUB_SHA` 分别保留，不伪称两个 Git commit 相同。protected source manifest必须包括实际纯import closure，至少包括 `src/tickwitness/__init__.py`、`src/tickwitness/domain/__init__.py`、`src/tickwitness/domain/data_evidence/__init__.py`、`src/tickwitness/domain/data_evidence/events.py`、`src/tickwitness/application/__init__.py` 和新kernel／app及其实际依赖。正常package导入保留类型路径，不用spec加载伪造路径或漏掉包初始化代码。`events.py`的定义和`_DEFAULT_LIMITS`本身不等于调用normalizer；本轮不得调用旧`normalize_events`。checkout 不持久化凭据；父 broker 只获得必要 GitHub read 权限和固定 custody 能力。worker 只保留 PATH／LANG／TZ 等 env 白名单，无 GitHub token、transfer／AWS／模型凭据。

新代码可以复用现有低层 authenticated custody、写入 accounting、process-group supervisor 的模式，但不得调用 `qualify_tardis_offline_v2.py --run`、旧 converter 或 `_interpret_twice`。既有旧 hook 完全禁止 `tickwitness` 导入，不能原样照搬后阻断本轮纯域入口；新合同固定受信模块清单和禁止 native／model／run／network／process 的边界。Python hook 和最小 env 只是 M0 约束，不是恶意代码隔离证明。

## 固定资源与阶段账

| 维度 | 冻结值与执行含义 |
| --- | --- |
| 实际工程准入 | 1 actual attempt1，1 semantic pass；setup／拒绝／失败／取消／启动不确定均消费，不自动重试、换ID或退款 |
| 全操作 parent wall | 240s；从 Git attestation／准入／解密之前起算，包含 worker、报告、seal 和受控 cleanup；唯一 monotonic deadline |
| worker | CPU soft=hard60s；wall≤120s且不晚于 global deadline−50s；按剩余时间拒绝或停止 |
| 内存／FD／core | RLIMIT_AS soft=hard1GiB、NOFILE32、CORE0；AS不是整组RSS或宿主内存限额 |
| worker writable file | RLIMIT_FSIZE1MiB；只写报告，与输入文件16MiB上限分开 |
| 输入表示 | 每文件≤16MiB、总≤24MiB；physical record≤16MiB；两文件合计≤100000 records；depth≤32 |
| 报告与stdio | 单audit report≤1MiB；stdout／stderr各≤64KiB、合计≤128KiB；全部 plaintext output／journal／诊断聚合≤4MiB |
| 封装 | input cipher≤32MiB、认证后gzip≤24MiB、USTAR≤24MiB；input manifest≤32KiB；key／其他receipts／metadata合计≤1MiB；return cipher≤8MiB |
| managed scratch | ≤96MiB、≤32 regular files；包含受控cipher／gzip／tar／DTO／keys／output／seal，不是仅最终4MiB输出 |
| fixed direct children | 最多4：Git attest1、CMS decrypt1、只读worker1、CMS encrypt1；custody孩子最多2，逐次intent／return，无retry |
| 终止 | 每个固定child独立session；2s terminate／reap／group-absence窗口；不启动任意新后代 |
| 外层新private job | 6min，覆盖240s数据操作之外的checkout／setup／upload；旧5min workflow和public17jobs／caps不变 |
| public resource canary | 仅public synthetic：最多16cases、每case≤3s、suite共享≤60s、最多16 direct children；不读取真实payload |

所有阶段、GitHub metadata 读取和固定子进程 timeout 都取各自合同上限与 global remaining 的较小者；不得对重连、seal 或恢复新建父时钟。broker网络仅有以下两个固定GET，各恰最多1次，不开放通用网络：

- `https://api.github.com/repos/Darrenus/tickwitness-private-validation/actions/workflows/source-dto-audit.yml/runs?branch=source-audit-controls&event=workflow_dispatch&per_page=100&page=1`
- `https://api.github.com/repos/Darrenus/tickwitness-private-validation/actions/workflows/source-dto-audit.yml/runs?branch=source-audit-run&event=workflow_dispatch&per_page=100&page=1`

每份响应≤2MiB、timeout≤10s且≤global remaining；显式只读page1，禁止redirect、retry和后续pagination。`total_count`、返回数量、唯一ID／必要字段或分页标记不完整／不一致即拒绝，不忽略第101条。repo/private/actor使用已核验的workflow context，source／harness用固定Git attest和protected-file hashes；不另GET repo／commit／job。checkout／upload等固定workflow actions不因此变成worker任意网络权。setup 过慢或 job 余量不足时拒绝实际启动，不以外层6min承诺一定能跑足240s。

96MiB按同时存活的实际文件执行，必须遵守下列阶段，而不是把输入 staging 隐藏到4MiB输出之外：

1. 单份 input cipher32＋认证后gzip24，最多56MiB；认证及 compressed hash 成功前不解析。
2. inflate 为 USTAR：cipher32＋gzip24＋tar24，最多80MiB；删gzip并核验不存在。
3. materialize：cipher32＋tar24＋DTO24，最多80MiB；删tar并核验不存在，再启动worker。
4. worker完成／终止、前后hash后移除DTO／key／staging；只封装≤4MiB报告，return cipher≤8MiB；清除plaintext报告后生成safe finalizer。

禁止 cipher＋gzip＋tar＋DTO 同时存活，那会达到104MiB。每个受控写入前 reserve，失败也计算partial bytes，删除后回核存量；receipts／keys也计账。私有 input checkout 的 cipher workingfile只保留一份并纳入 extra accounting；checkout／dependencies／Git objects 是另列job资源，不能宣称全runner磁盘被限制为96MiB，也不能宣称删ref等于平台物理擦除。

输入完整性prehash与posthash可各流式1次，semantic parse恰1次；正常固定原件三轮预期DTO读取量为67133910B，不是3次解释。各轮仍以bounded+1检测增长／超限，正常0-byte EOF不增加数据量；额外1byte必须计账并立即拒绝／停止，不把错误路径冒称低于正常预期。传输封装I/O按固定阶段另记，不增加语义次数。hash／fstat／完整EOF均成立才可说审计 COMPLETE；前缀hash、截断行、资源终止或半份报告不能伪装完成。全部输出禁止原行、价格／数量原值、原错误body或secret；错误只给稳定enum、已知字段指针／ordinal和有界安全计数，不能把未知原键或payload放进日志。

## DDD实现顺序与资格门

1. **Prospective freeze。** 发布本计划、ADR、新关闭语言及机器合同、公开transfer certificate与protected-file声明；root从发布commit逐字节读回。先冻结允许opaque准备的范围，private packet完成后再由包外admission精确pin其commit／blob／cipher／gzip／tar／manifest及source／harness／权限／返回身份，并在actual dispatch前独立读回。不得实施未发布语义，不把文件名或issue当执行资格。
2. **Pure domain。** 放在 data-evidence bounded context；负责 source-v2 shape、origin／计账一致性、opaque inventory、typed拒绝及不评价范围。不能 import native、network、预算或存储。结构库存完整与状态／时点可重建分别返回。
3. **Application与ports。** 只读owned reader按精确manifest提供两份stream；1 semantic pass中计算hash／计数，完整EOF及前后fstat/hash相符才形成不可变receipt。报告getter／owner ACK不再解析DTO。无DatasetStore、ProtocolRegistry、Budget／ledger、Job或研究Agent入口，stable SDK不扩方法；不新增公开CLI实际读取入口或general product record。
4. **Infrastructure supervisor。** 新独立private harness负责准入、authenticated materialization、rlimits、固定children、有限stdio／outputs、加密custody、清理和归档。资源设置失败必须拒绝；不能仅回显config当effective证明。
5. **Synthetic controls先行。** 公共代码远端回归先PASS，相关schema／计账／拒绝／wrong-context／limit等使用原创合成输入。public resource canary最多16cases、每case3s、suite共享60s、最多16 direct children，只在public synthetic路径以小限额证明机制，不能成为actual profile的override或新准入。再配置新专用key，运行同一harness的private authenticated synthetic完整profile链；它只使用Git／decrypt／worker／encrypt四个固定child，不额外跑canary。该链须返回并owner ACK，实际profile effective getrlimit也须读回，之后才可进入真实packet／实际准入。wrong key/hash、额外member／path／link／FIFO、truncation、ENOSPC、CPU／wall／AS／FD／FSIZE、stdio／report上限及normal/fail/cancel/timeout／ACK负例均须有前置远端合成留证，不能消耗真实原件来补资格。canary和private control都不授予真实重跑或M1。
6. **唯一实际审计。** 代码、完整合成结果、私有权限、exact packet及same-harness controls返回均通过后，root按已选新工程准入执行一次。完整限定registry必须证明 earliest／only actual attempt1；uncertain start、旧消费或rerun不换ID规避。任何非法／资源／缺证据结果按事实返回，不扩大限额或重跑数据补日志。

本轮不宣称历史源许可、状态、时间校准、费用／filters、CASH／native或研究就绪。旧parent dispositions缺失的值继续opaque，旧暴露窗口不变成confirmation。无数据、不支持或信息不足本身可以是有意义的结果；不能为了生成正例而从raw、未来metadata或相邻事件补证。

## 清理、私有返回和ACK

成功、失败、取消和超时使用同一有界收尾路径：终止并reap子进程／确认group不存在，核验输入未变，移除plaintext inputs和key／未认证staging；将私有报告及inventory加密为return cipher，清理plaintext reports；最后写post-cleanup safe finalizer。清理不明或失败必须原样记录false／UNKNOWN，不能回填true。

只向owner-private artifact上传allowlist中的cipher、seal／safe summary／finalizer，retention1day；不得上传DTO、raw、密钥或原行日志。`if: always()`是失败收尾配置，不保证硬杀／runner丢失后还能seal或上传；缺artifact／无后置记录就是 RETURN_INCOMPLETE／ACK_PENDING，实际attempt仍已消费。

owner只读取回后核对实际run／attempt／source／harness、平台SHA、ZIP CRC、认证解密inventory／report及finalizer，生成工程custody ACK；它不是研究ledger或外部真人计数。**凭据撤销不得等待ACK**：actual达到任一terminal或不确定启动已消费，即使artifact缺失／ACK_PENDING，也立即由root删除新临时secret并核验names（不读value）、disable新workflow并取回状态。controls失败／拒绝／取消／不确定启动，或不再进入actual／凭据准入到期，也执行有限收尾，不能为了等实际dispatch而长期保留key。后续纯GET／artifact恢复只用owner读取权限及本地原custody私钥，不需要临时input key。

最终owner CLOSED仍必须同时有custody ACK、scratch finalizer／清理证据、专用secret删除及新workflow disabled读回。撤销完成不填补缺失的ACK／cleanup，ACK完成也不能代替撤销；任一不全继续如实PENDING，不能再次actual dispatch补证。

control-plane收尾与只读恢复不伪装在已结束的worker240s内，也不能再启动worker。已有结果只读恢复，GitHub／解密／校验reader错误先保留诊断与旧reader、修复惰性读取，再读原件；不dispatch真实数据补证。原件与所有旧CLOSED不修改。

## 验收和保留状态

验收分别核对：冻结身份；代码／harness每文件身份；完整remote regression／synthetic controls；effective rlimits及负例；一次实际准入、single-pass完整／部分／未知语义；两DTO前后hash；stdout／report资源计账；child/group收尾；private返回与ACK；secret删除／workflow禁用；source与原预算不变。公共项目测试、import、lint、format、typing、build等继续仅远端跑，采用原required工作流／caps，新的实际collection N必须从该源码日志观察，不借PR155旧绿色。本切片不承诺新公开CLI／新wheel marker；相关合成pytest与既有全CI验证兼容性，旧示例回归仍按原含义存在，不提升真实审计资格。

真实审计成功只说明本合同内的来源库存／可适配性结论，不完成product observations、完整crosswalk、状态／PIT、CASH、native或纵向研究。DataReady／product executable／发布门继续关闭。原研究5／8／11、SDK32/shared180、public17jobs及原caps、旧offline180、AWS24／45与已结束模型／旧CI读回时钟不重置、不退款或续命。

模型PAUSED，M1DISABLED，M2unsupported，外部真人0/0PENDING，独立安全NOT_PERFORMED，ALPHA/HOLD和CURRENT132保持。AWS平时停机；本轮不start／stop／SSH／probe，不冒称新的live状态。新scope不需要AWS或GPU资格，也不触发Beta／稳定版或自动选择后续任务。
