# Sprint 15 CLI证据报告交接状态

更新：2026-12-02 Asia/Singapore。原条件性viewer仍保留；核实需求UNKNOWN，未选择实现。

## 前置接受与本次选择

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

## S15-02a当前候选：可读的finding核验拒绝

选择原S15-02/#44的可读错误fallback首6h，依据交接指南里维护者需从JSON拒绝再查支持矩阵的
既有任务，帮助区分缺目录、声明CAS缺件、无效证据和确认拒绝。没有viewer需求或真人试验结论。
原12h余6h仍UNCOMMITTED；本次6h为合同1.5＋实现2＋远端验收1.5＋文档1的预测。
[合同](../contracts/finding-refusal-readout-v1.md)／[ADR0060](../adr/0060-readable-finding-refusals.md)
先以53b5fb2仅两文档commit/push并逐字节远端读回，之后才推进实现。

尚未接受的PR125/sourcef80ffc2866c88a363b38b26a172e5b95d9fe97a3已取得自身
Engineering46813720106自然17/17、68新增测试／35安装调用，CLOSED924收证；
实际19SUCCESS＋1legacyREFUSED／0pending。Owner未接受、PR仍Draft，不能自动合并。
下表PENDING指加入后述#126维护后的新head自身验收；不把f80绿色继承给新源码。

仅verify-tagged-findings增加--error-format json|text，默认json；默认／显式JSON stderr与F05六字段、
成功JSON／Markdown字节、空成功stderr、原退出码及confirmation／pin／读取顺序保持。
text只映射既有typed拒绝，不从message猜原因，不吞未知异常；它明确取代0058仅在显式text时的JSON stderr要求。
所有动态details为安全转义JSON，固定ASCII建议；完整视图≤16384bytes后一次写stderr，stdout为空。
超限或不可序列化整体换成明确details omitted的固定拒绝，保留原exit/code，不截断或输出半份。
缺件应索取完整封存包，不自动补件／修复／重试；核验失败不是无反例或研究执行失败。
不增加空finding、取消或其他未观测状态；不扩SDK/domain/application/stored schema或执行权限。

| 类别 | 本候选必须取得的实际证据 | 当前状态 |
| --- | --- | --- |
| Typed与排序 | 六类既有映射、F05完整字段、future reason保守泛型；confirmation／pin／formats及无reader副作用 | 自身远端PENDING |
| 兼容与安全 | 默认／显式JSON及三truth成功JSON／Markdown字节不变；语义攻击仍拒绝；控制字元／bidi／巨大details整体有界；未知异常不吞 | 自身远端PENDING |
| 安装交接 | 原standard-gt包／receipt／实际attack／既有Markdown，最多7readonly calls/shared90s/child15s；父独立完整text oracle与无排除inventory | 自身远端PENDING |
| 完整回归 | 新head自己的完整17job、Docs／transport／reference-contracts及实际sdist/wheel；旧legacyREFUSED独立保留，不继承PR123或f80绿色 | 自身远端／owner PENDING |

安装helper只在既有readout helper之后原TemporaryDirectory内一次复用；不增加freeze/issue/export/native/
Job/research。保留真实stdout/stderr字节／SHA、exit／timeout、原件／副本差异；guards是instrumentation，
不是恶意代码隔离或事后独立远端FS审计。语义攻击payload若未保留，不能声称独立重算其pin。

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
新head自己的完整17job／Docs／transport／reference-contracts／安装证据及owner接受仍PENDING。

## 容量与未承诺工作

| 原父项 | 原预测 | 本次状态 |
| --- | ---: | --- |
| S15-01/#43 | 14h | CLI交接首8h随PR123接受；余6h UNCOMMITTED，父项OPEN |
| S15-02/#44 | 12h | 可读拒绝首6h选择中／自身远端与owner PENDING；余6h UNCOMMITTED，父项OPEN |
| S15-03/#45 | 8h | UNCOMMITTED，未发生真人任务试验 |
| S15总计 | 34h | 8accepted＋6selected＋20UNCOMMITTED（6＋6＋8），实际工时未测量 |

剩余范围须按实际任务重新refine；不能自动消耗容量或把CLI读取当成独立真人可用性验证。

## 保留的门与原共同预算

M1DISABLED/notintegrated，M2不支持；安全reviewerUNASSIGNED/NOT_PERFORMED。
[#24](https://github.com/Darrenus/tickwitness/issues/24)外部真人0/0/PENDING，案例表空，
联系/回复/意向/协助UNKNOWN，无激活日期或30天复用窗口。CI、AI、owner不代填人类门。
原shared5/8/11、golden、PR94、reference24+21=45、600/10/2不变；无reset/refund/committed rerun。
全部项目import/test/lint/format/type/build/native只在远端；无AWSStart、新资格、原24重跑、
旧host export/ACK、外发联系、listener或release。历史CLOSED封存不修改。
