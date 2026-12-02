# Sprint 15 CLI证据报告交接状态

更新：2026-11-29 Asia/Singapore。原条件性viewer仍保留；核实需求UNKNOWN，未选择实现。

## 前置接受与本次选择

Owner接受[PR122](https://github.com/Darrenus/tickwitness/pull/122)，sourceab16于
17:02:12 Asia/Singapore由Darrenus正常matching-head合并621178073ea047d6e274d05060d9d91a4316fa59，
同treeaddd898b4caafd93876d33dd42154ade81d284aa；自身17/17通过，19SUCCESS＋1披露legacyREFUSED。
#40/41/42 CLOSED，S14原32h全部接受，不能借用其容量。原旧失败与CLOSED证据不回写。

选择原S15-01/#43允许的CLI报告／证据交接fallback首8h，基于既有安装consumer实际阅读任务：
维护者收到relocated fourteen-role finding，需要从23,678-byte标准JSON回执定位声明、
两见证、模型内结论与未知范围。这是维护者任务，不是外部真人需求或viewer采用证据。
父项原14h余6h未承诺；S15原34h为8selected＋26UNCOMMITTED（6＋12＋8），稳定72父故事。
8h分配2合同＋3实现＋2远端验收＋1文档；都是预测，不冒充实际工时。

[合同](../contracts/finding-readout-v1.md)／[ADR0058](../adr/0058-verified-finding-readout.md)
先以aeaa510adaa04dbcd2e71ed8ad48f0f01ff5885f仅两文档commit/push并逐字节远端读回，之后才实现。

## 实施与自身验收范围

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
| 正例 | 原recorded F/F、T/F、T/T；精确facts、完整limitations与unknown；重复/迁移同字节；default/explicit JSON保持；freshverify once无副作用 | 自身远端PENDING |
| 反例 | F05缺件、wrong profile、真正rehash语义攻击、wrong/malformed pin与confirmation原路线；安全转义/64KiB整体拒绝无部分stdout | 自身远端PENDING |
| 安装交接 | 原2/4profile包和原receipt：N Markdown＋显式JSON＋缺leaf＋原rehashattack actualpin＋wrongpin，N+4≤8/shared90s/child15s；父独立12blockfactoracle/完整原件副本inventory | 自身远端PENDING |
| 完整回归 | 新head自己的完整17job、focused JUnit、旧diagnostic/Job与actual sdist/wheel；不得继承PR122绿色或接受例外 | 自身远端/owner PENDING |

安装只在原findingloop及F05后一次复用已有包；不增加freeze/issue/export/native/Job/protocol/research。
保留实际Markdown、child/stream/timeout与source/copy前后差异，guard/inventory沿用不改的纯工具。
这些是instrumentation，不是恶意代码隔离或事后独立远端文件系统审计。


本次发现的[quality companion #124](s15-journal-turnover-2026-11-29.md)先冻结0059/ecefcbc，
保留4979的Ubuntu原生真实失败与UNKNOWN stat起因，再取得旧adapter真实RED11FAIL/52PASS。
仅对严格限定的readonly optional-journal不稳定tuple拒绝观察为原conflict9；unsafe/写/mandatory/其他IO仍3。
原控制断言及5s/10s窗口不改；其4h预测归原15h持续质量，不增加feature8/34或父项余6。
新head63相同tests/完整17job与owner仍PENDING；详情及历史失败见上述记录。

## 容量与未承诺工作

| 原父项 | 原预测 | 本次状态 |
| --- | ---: | --- |
| S15-01/#43 | 14h | CLI交接首8h选择中；余6h UNCOMMITTED，父项OPEN |
| S15-02/#44 | 12h | UNCOMMITTED，不提前承诺viewer可访问性 |
| S15-03/#45 | 8h | UNCOMMITTED，未发生真人任务试验 |
| S15总计 | 34h | 8selected＋26UNCOMMITTED，实际工时未测量 |

剩余范围须按实际任务重新refine；不能自动消耗容量或把CLI读取当成独立真人可用性验证。

## 保留的门与原共同预算

M1DISABLED/notintegrated，M2不支持；安全reviewerUNASSIGNED/NOT_PERFORMED。
[#24](https://github.com/Darrenus/tickwitness/issues/24)外部真人0/0/PENDING，案例表空，
联系/回复/意向/协助UNKNOWN，无激活日期或30天复用窗口。CI、AI、owner不代填人类门。
原shared5/8/11、golden、PR94、reference24+21=45、600/10/2不变；无reset/refund/committed rerun。
全部项目import/test/lint/format/type/build/native只在远端；无AWSStart、新资格、原24重跑、
旧host export/ACK、外发联系、listener或release。历史CLOSED封存不修改。
