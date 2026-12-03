# Sprint 15 CLI证据报告交接状态

更新：2026-12-03 Asia/Singapore。原条件性viewer仍保留；核实需求UNKNOWN，未选择实现。

## 当前接受与后续选择

Owner接受[PR127](https://github.com/Darrenus/tickwitness/pull/127)，source
2967308fa6578c5610c4a2af88ed8e928b32b482由Darrenus于2026-12-03T05:48:48Z
（13:48:48 Asia/Singapore）正常matching-head合并42dd6f2f9f14bb19c63bd55465ecca865d0ee420；
实际CIcefc77c66c1a4065f356f6ed6fa2f3b1877e97d3与source／merge同treeef55cbfae98af73379f53c538304b1fef8288ef1。
自身Engineering47035504568自然A1全部17job、20/20checks通过；370项Job focused、
四个安装profile共16个新增只读调用、原5/8/8/8 populations及native原11账本未改变均已核验。
#44原12h的finding／Job可读拒绝fallback范围已接受；未声称视觉／键盘、空／取消或真人任务完成。

S15原34h=20accepted＋14UNCOMMITTED（#43余6＋#45原8），不是已完成整个S15。
viewer需求仍UNKNOWN，实际真人任务试验NOT_READY／参与者未有记录，不能用AI或owner替代。
唯一活动切片转为[S16-02a](sprint-16-status.md)／#47原12h首6h技术演练；S15余14h不挪用。

## 前置接受记录（PR127前历史）

Owner接受[PR125](https://github.com/Darrenus/tickwitness/pull/125)，source
66d7f8d377ee212f4bc68a96541562350d0986e6由Darrenus于2026-12-03T03:58:20Z
（11:58:20 Asia/Singapore）正常合并4c2c1323d1bdf2b5889be920c1f62ae2e23f4902；
source、实际CI702998538e278643ce036fa2a41f6406ea5b8339及merge同tree95f628cf0ae5289895dcc4fca35b0461ed86c4f4。
其自身最新Engineering17/17及总20/20检查成功：实际A1十三项＋A2 native Mac＋A3
inspection/preview/aggregate，不称首轮自然17或A3重跑全部17；前两轮容量取消与汇总失败保留。
#44首6h finding拒绝和#126参考CI维护已接受；本次只选择#44原剩余6h的S15-02b。
新切片须取得自己的远端及owner接受，不能继承PR125绿色。下述PR122／123为此前接受来源。

Owner接受[PR122](https://github.com/Darrenus/tickwitness/pull/122)，sourceab16于
17:02:12 Asia/Singapore由Darrenus正常matching-head合并621178073ea047d6e274d05060d9d91a4316fa59，
同treeaddd898b4caafd93876d33dd42154ade81d284aa；自身17/17通过，19SUCCESS＋1披露legacyREFUSED。
#40/41/42 CLOSED，S14原32h全部接受，不能借用其容量。原旧失败与CLOSED证据不回写。

原S15-01/#43允许的CLI报告／证据交接fallback首8h已接受，基于既有安装consumer实际阅读任务：
维护者收到relocated fourteen-role finding，需要从23,678-byte标准JSON回执定位声明、
两见证、模型内结论与未知范围。这是维护者任务，不是外部真人需求或viewer采用证据。
父项原14h余6h仍未承诺；没有把维护者阅读或owner接受计作真人采用。
8h分配2合同＋3实现＋2远端验收＋1文档；都是预测，不冒充实际工时。

[合同](../contracts/finding-readout-v1.md)／[ADR0058](../adr/0058-verified-finding-readout.md)
先以aeaa510adaa04dbcd2e71ed8ad48f0f01ff5885f仅两文档commit/push并逐字节远端读回，之后才实现。

Owner接受[PR123](https://github.com/Darrenus/tickwitness/pull/123)，source
55ce9ccdccaf615027abcedfbfcfc957b7398965由Darrenus于2026-12-02T04:45:50Z
（12:45:50 Asia/Singapore）正常matching-head合并3b47cf21e79aa0dd27fdd7de45e6d9b52391865f，
同tree8256239c4ed9a298dd6cc08b73a630e7ecd98e54。其自身Engineering46251012623自然17/17SUCCESS，
实际20checks=19SUCCESS＋1披露legacyREFUSED／0pending，必需Docs/Engineering通过，保护未改／无admin。
接受只覆盖该PR披露例外，不提供后续豁免。#124 CLOSED；#43 OPEN，首8h接受／余6h UNCOMMITTED。

## S15-01a已接受范围

既有verify-tagged-findings新增--format markdown/default json，完整十四角色读取及
应用验真恰好一次之后构建immutable内部12block投影，单独CLI renderer呈现。
默认与显式JSON原字节保持；新Markdown不是可导入证据／签名／研究权限。

完整显示identity、原tagged声明、scope、model+parameter_basis、strategy、两个9field witnesses、
所有finding及不同conclusion_target、coverage、原tagged预算、finalization、12verification flags和10limitations。
不从上游baseline取预算，不从两个见证推断用量：consumed/remaining均UNKNOWN。
False为NOT_VERIFIED；FINAL只表示内容闭合，非来源、发表、作者、账本或真人审批。
混合truth同时保留不识别及反例结论；T/T只限列明policies，没有全世界穷尽或实际历史结论。

所有值在ensure_ascii JSON code fence内，固定可信heading，逐block自适应backtick长度。
整个最终UTF-8/LF输出≤65536bytes；在映射异常try内部、任何stdout之前完成渲染和上限检查。
失败空stdout，原JSON stderr/code/pin/confirmation顺序及F05六字段/3保持。
SDK导出、domain/stored schema、authority/issuer/publication不扩；无listener或HTTP/MCP。

| 类别 | 本次必须取得的实际证据 | 当前状态 |
| --- | --- | --- |
| 正例 | 原recorded F/F、T/F、T/T；精确facts、完整limitations与unknown；重复/迁移同字节；default/explicit JSON保持；freshverify once无副作用 | PR123自身139focused通过，含84新项；owner接受 |
| 反例 | F05缺件、wrong profile、真正rehash语义攻击、wrong/malformed pin与confirmation原路线；安全转义/64KiB整体拒绝无部分stdout | PR123自身通过；攻击payload未保留，pin仅为harness记录 |
| 安装交接 | 原2/4profile包和原receipt：N Markdown＋显式JSON＋缺leaf＋原rehashattack actualpin＋wrongpin，N+4≤8/shared90s/child15s；父独立12blockfactoracle/完整原件副本inventory | 实际36calls，16Markdown绑定各自原receipt，192blocks／224roles核对 |
| 完整回归 | 接受源码自己的完整17job、focused JUnit、旧diagnostic/Job与actual sdist/wheel | 17/17自然通过；19SUCCESS＋1legacyREFUSED另记，owner接受 |

安装只在原findingloop及F05后一次复用已有包；不增加freeze/issue/export/native/Job/protocol/research。
保留实际Markdown、child/stream/timeout与source/copy前后差异，guard/inventory沿用不改的纯工具。
这些是instrumentation，不是恶意代码隔离或事后独立远端文件系统审计。


本次发现的[quality companion #124](s15-journal-turnover-2026-11-29.md)先冻结0059/ecefcbc，
保留4979的Ubuntu原生真实失败与UNKNOWN stat起因，再取得旧adapter真实RED11FAIL/52PASS。
仅对严格限定的readonly optional-journal不稳定tuple拒绝观察为原conflict9；unsafe/写/mandatory/其他IO仍3。
原控制断言及5s/10s窗口不改；其4h预测归原15h持续质量，不增加feature8/34或父项余6。
相同63tests GREEN，接受源码完整17job通过，#124随PR123接受后关闭；详情及历史失败见上述记录。

## S15-02a已接受：可读的finding核验拒绝

已接受原S15-02/#44的可读错误fallback首6h，依据交接指南里维护者需从JSON拒绝再查支持矩阵的
既有任务，帮助区分缺目录、声明CAS缺件、无效证据和确认拒绝。没有viewer需求或真人试验结论。
该切片6h为合同1.5＋实现2＋远端验收1.5＋文档1的预测；原剩余6h由下一节S15-02b本次明确选择。
[合同](../contracts/finding-refusal-readout-v1.md)／[ADR0060](../adr/0060-readable-finding-refusals.md)
先以53b5fb2仅两文档commit/push并逐字节远端读回，之后才推进实现。

早期f80ffc2866c88a363b38b26a172e5b95d9fe97a3的Engineering46813720106自然17/17、
68新增测试／35安装调用和CLOSED924是该旧source历史，不替代最终source66验收。
加入#126后，最终source66自身Engineering46894725140最新17/17、总20/20通过，
完整35新增安装调用、16回执／192blocks／224roles及实际source/wheel校验后随PR125接受。
其17项实际来源为A1十三项＋A2一项＋A3三项，原失败、取消、未执行与分轮恢复分别保留。

仅verify-tagged-findings增加--error-format json|text，默认json；默认／显式JSON stderr与F05六字段、
成功JSON／Markdown字节、空成功stderr、原退出码及confirmation／pin／读取顺序保持。
text只映射既有typed拒绝，不从message猜原因，不吞未知异常；它明确取代0058仅在显式text时的JSON stderr要求。
所有动态details为安全转义JSON，固定ASCII建议；完整视图≤16384bytes后一次写stderr，stdout为空。
超限或不可序列化整体换成明确details omitted的固定拒绝，保留原exit/code，不截断或输出半份。
缺件应索取完整封存包，不自动补件／修复／重试；核验失败不是无反例或研究执行失败。
不增加空finding、取消或其他未观测状态；不扩SDK/domain/application/stored schema或执行权限。

| 类别 | 已接受source66的实际证据 | 当前状态 |
| --- | --- | --- |
| Typed与排序 | 六类既有映射、F05完整字段、future reason保守泛型；confirmation／pin／formats及无reader副作用 | 自身远端通过／owner接受 |
| 兼容与安全 | 默认／显式JSON及三truth成功JSON／Markdown字节不变；语义攻击仍拒绝；控制字元／bidi／巨大details整体有界；未知异常不吞 | 自身远端通过／owner接受 |
| 安装交接 | 原standard-gt包／receipt／实际attack／既有Markdown，最多7readonly calls/shared90s/child15s；父独立完整text oracle与无排除inventory | 实际35calls／16回执绑定通过 |
| 完整回归 | 自身最新17job、Docs／transport／reference-contracts及实际sdist/wheel；旧legacyREFUSED和恢复保留，不继承PR123或f80绿色 | 自身20/20通过／owner接受 |

安装helper只在既有readout helper之后原TemporaryDirectory内一次复用；不增加freeze/issue/export/native/
Job/research。保留真实stdout/stderr字节／SHA、exit／timeout、原件／副本差异；guards是instrumentation，
不是恶意代码隔离或事后独立远端FS审计。语义攻击payload若未保留，不能声称独立重算其pin。

## S15-02b已接受：可读的Job结果状态拒绝

选择#44原12h中剩余6h，依据既有安装consumer的QUEUED／core FAILED结果读取及
SUCCEEDED／NOT_EVALUABLE读取任务，帮助区分未返回结果和研究本身不可评价。
这仍是维护者任务，不是外部真人试验或viewer需求。原6h预测为合同1.5＋实现2＋远端验收1.5＋文档1。
[合同](../contracts/job-result-refusal-readout-v1.md)／[ADR0062](../adr/0062-readable-job-result-refusals.md)
先以df20c2a9026a38fa991d52f30c348fccb807ecac仅两文档实际commit/push并精确远端读回，再推进实现。

仅read-job-result增加--error-format json|text，默认json；text只处理既有JobResultNotSucceededError。
原六字段JSON／exit9、空stdout及完整get后的原raise位置保持；默认／显式json不变。
其他通用错误仍为原JSON，包括普通conflict、missing、validation、integrity、BUSY、journal、IO、
第二result异常或None；不从message猜根因，不增加catch或lookup。
四个stored_state仅为已验证的过去QUEUED/RUNNING/FAILED/LOST快照，非当前／effective状态；
不造CANCELLED，不读clock/lock/job_view，不调用额外result或修改Catalog。
SUCCEEDED仍get后result两个原事务，返回原字节／空stderr；NOT_EVALUABLE及null truth/value保持。
纯CLI renderer固定ASCII边界和建议，完整六字段作为转义JSON数据，整体≤16384bytes后一次写stderr；
超限／不可序列化整体显式省略details，保留exit9/code，不推断真值、无反例、重试、退款或checkpoint权限。

| 类别 | 本切片实际证据 | 当前状态 |
| --- | --- | --- |
| 正例与边界 | 原SUCCEEDED与NOT_EVALUABLE成功字节不变；四持久状态typed text保留完整六字段；默认／显式JSON同字节 | PR127自身远端通过／owner接受 |
| 反例与未知 | 原缺件／损坏／BUSY／journal／second-read路线不重分类，同message泛型不映射；控制字元／bidi／超限整体有界，未知异常不吞 | PR127自身远端通过／owner接受 |
| 安装交接 | 复用原阶段／Catalog／guard，每次完整invocation累计恰好4个新增readonly调用，每个child15s，保留实际流／SHA与无排除inventory | PR127自身远端通过／owner接受 |
| 完整回归 | 当前source自己的17job及Docs／transport／reference-contracts、实际source archive/wheel安装证据，不继承PR125绿色 | PR127自身17job／20checks通过／owner接受 |

四次新增调用的child上限合计最多60s，不是跨阶段共享elapsed deadline；其间旧run-job／控制仍用原边界。
原120s child、5s／10s控制与CI30／40／15min不变，不套用finding的shared90s／7call合同。
不新增submit/run/reconcile/retry/recover、worker、freeze、reservation、native或Job/protocol/research attempt；
复用原11slots／ledger并核对不变。guard／source-copy仍为instrumentation，非独立宿主隔离或事后FS审计。
#44的refined CLI fallback原12h范围已接受；不宣称视觉／键盘可访问性、空／取消状态或真人任务完成。

## 持续质量companion #126：分开源码回归与真实主机资格

[实际原因与状态](../security/reference-ci-separation-2026-12-02.md)：legacy46813720188
在123条loaded profile中读取到100条内核`<unknown>` attachment，按原合同正确REFUSED，
commands=[]／loadfalse／qualifierSKIPPED；admission／charge未记录，不解释为零。
ADR0047已改选独立EC2参考，旧GHA自动push／PR资格调度仍在重复无法满足的闭包要求。

[CI职责合同](../contracts/reference-ci-separation-v1.md)／[ADR0061](../adr/0061-reference-ci-purpose-separation.md)
以4cd86119b937d714b2482fce0e4dd9a1bb7b9f3d仅两文档实际发布并精确读回后，才推进修复。
原GHA政策／parser／bootstrap／qualifier／provider及旧负例字节保持；旧工作流原字节归档在
research/security、active Actions之外。自动与手动workflow_dispatch均只运行明确命名的
reference-contracts非特权合成回归，不运行真实资格、加载政策、启动AWS或产生新探针窗口。
重新启用旧主机资格需要另行冻结可观测环境与原预算入场，归档不是手动捷径。

新回归报告严格读取真实有界JUnit；只有非空、完整、无fail/error/skip才PASS。
失败保留FAILURE，缺损／未知／零测试／跳过证据为UNKNOWN，两者非零；host_qualification始终NOT_RUN，
legacy_GHA_reference仍NOT_QUALIFIED，product_m1仍DISABLED。源码回归成功不认证宿主隔离。
本修复4h预测为合同1＋实现1＋远端验收1.5＋文档0.5，归原15h持续质量；
先前#124 journal4h＋本次4h为同一原reserve内预测，不是实际工时，不挪用S15功能余量。
最终source66已取得自身最新17job／总20checks、405项reference回归和实际安装证据，随PR125接受。
报告仍host_qualification=NOT_RUN，旧GHA NOT_QUALIFIED；不把源码成功或owner接受当M1资格。

## 容量与未承诺工作

| 原父项 | 原预测 | 本次状态 |
| --- | ---: | --- |
| S15-01/#43 | 14h | CLI交接首8h随PR123接受；余6h UNCOMMITTED，父项OPEN |
| S15-02/#44 | 12h | finding首6h随PR125接受；Job视图余6h随PR127接受，refined CLI范围CLOSED |
| S15-03/#45 | 8h | UNCOMMITTED，未发生真人任务试验 |
| S15总计 | 34h | 20accepted＋14UNCOMMITTED（#43余6＋#45原8），实际工时未测量 |

剩余范围须按实际任务重新refine；不能自动消耗容量或把CLI读取当成独立真人可用性验证。

## 保留的门与原共同预算

M1DISABLED/notintegrated，M2不支持；安全reviewerUNASSIGNED/NOT_PERFORMED。
[#24](https://github.com/Darrenus/tickwitness/issues/24)外部真人0/0/PENDING，案例表空，
联系/回复/意向/协助UNKNOWN，无激活日期或30天复用窗口。CI、AI、owner不代填人类门。
原shared5/8/11、golden、PR94、reference24+21=45、600/10/2不变；无reset/refund/committed rerun。
全部项目import/test/lint/format/type/build/native只在远端；无AWSStart、新资格、原24重跑、
旧host export/ACK、外发联系、listener或release。历史CLOSED封存不修改。
