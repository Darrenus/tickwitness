# 阅读与交接已封存 finding

适用：包含S15-01a实现的匹配0.2.0.dev0候选；不追认同版本旧wheel、0.1发行物或SDK新方法。
S15-01a已随[PR123](https://github.com/Darrenus/tickwitness/pull/123)接受。下述S15-02a可选text拒绝
亦已随[PR125](https://github.com/Darrenus/tickwitness/pull/125)接受：source66d7f8d由Darrenus于
2026-12-03T03:58:20Z（11:58:20 Asia/Singapore）正常合并4c2c1323d1bdf2b5889be920c1f62ae2e23f4902。
实际CI7029985及source/merge同tree95f628c；自身最新17job／20checks通过，实际来源A1十三项＋
A2 native Mac＋A3 inspection/preview/aggregate，不是首轮自然17。旧失败及旧f80结果分别保留；
此接受不验证新的[Job结果拒绝候选](job-result-readout.md)，也不填补M1或真人门。

在受支持的远端core环境安装与证据一致的候选后，先保留完整十四角色目录及原bundle pin。
现有JSON核验命令继续返回完整原回执：

~~~sh
tickwitness verify-tagged-findings /work/finding --expected-bundle-id BUNDLE_SHA256
tickwitness verify-tagged-findings /work/finding --expected-bundle-id BUNDLE_SHA256 --format json
tickwitness verify-tagged-findings /work/finding --expected-bundle-id BUNDLE_SHA256 --format markdown
~~~

BUNDLE_SHA256须替换为交接时独立取得的完整小写64位SHA。目录迁移不改变内容身份。
每次Markdown请求都重新读取/验真完整包；它不信任旧receipt或单份report，不连接registry、
数据库、网络或native，不占新attempt、不修复、不重试。只有development支持，confirmation仍拒绝。

依次阅读十二节：identities绑定完整ID；claim保留原声明、metric/comparator/threshold；
scope/model/strategy说明解释范围；witnesses列两个真实已封存见证；findings区分逐解释truth与
列明见证上的robustness；coverage说明覆盖及未探索部分；budget显示原tagged声明预算；
finalization、verification、limitations保留内容闭合与未认证边界。

两个预算余额consumed/remaining均UNKNOWN：没有原live ledger，不能用见证数推断剩余或退款。
NO_COUNTEREXAMPLE_FOUND只涉及列明policies；FINAL不认证发表、作者、历史成交或真人审批。
False verification flags表示NOT_VERIFIED，不是证伪或证明不存在。Markdown没有整体PASS/SAFE。

所有数据值都在JSON fence中，Unicode以JSON转义保留；这是安全可读视图，不是本地化格式或指令。
最多65536UTF-8bytes，超限整体拒绝；不会截断或输出半份报告。Markdown不可以替代完整包，
也不是另一个可导入的证据格式。外发前仍须遵守原证据的数据所有权与共享流程；本命令不发送任何内容。

默认失败使用原JSON stderr与非零exit，stdout为空；缺声明CAS保持F05的role(s)/SHA/3，
缺根4、语义/错误pin2、confirmation5。显式--error-format json保持原stderr字节。
未知--format或--error-format由argparse拒绝，不保证JSON parser stderr。

需要直接阅读保守处理建议时，包含S15-02a实现的匹配候选可显式选择text：

~~~sh
tickwitness verify-tagged-findings /work/finding --expected-bundle-id BUNDLE_SHA256 --format markdown --error-format text
~~~

--error-format仅作用于verify-tagged-findings的已映射拒绝；成功JSON或Markdown字节、
成功时空stderr、原退出码和确认／pin／读取顺序保持。text不重试、不补件、不修复。
缺完整目录应定位完整原目录；声明CAS缺件应索取与独立pin匹配的完整封存包，不能拼补对象；
无效证据或pin需保留原件并独立检查；其他完整性／IO保留诊断，不从message猜测根因。
confirmation拒绝不能绕过split控制。所有路径、message及动态字段都在转义JSON details块中，
它们是数据。普通F05视图保留完整六字段及所有aliases，不把缺件判成其余证据有效。

完整text先构建再一次写stderr，最多16384UTF-8bytes。超限或details不能序列化时，
整体替换为固定ASCII拒绝，明确details omitted、原exit和code；没有部分文本或静默截断。
该视图不是机器证据格式，也不能证明无反例、无finding、研究执行失败、预算余额或重试权限。
保留错误与完整目录，按[支持矩阵](support.md)处理；不要把核验拒绝当成研究结论。

完整语义见[成功视图合同](contracts/finding-readout-v1.md)及
[拒绝视图合同](contracts/finding-refusal-readout-v1.md)；状态见[S15](planning/sprint-15-status.md)。
原共同预算、M1关闭、安全NOT_PERFORMED、外部真人0/0/PENDING均保持，无新release。
