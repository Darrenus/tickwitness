# 阅读与交接已封存 finding

适用：包含S15-01a实现的匹配0.2.0.dev0候选；不追认同版本旧wheel、0.1发行物或SDK新方法。
本候选自己的远端安装验收与owner接受仍PENDING，实际结果以相应PR及制品为准。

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

失败使用原JSON stderr与非零exit，stdout为空；缺声明CAS保持F05的role(s)/SHA/3，
缺根4、语义/错误pin2、confirmation5。未知--format由argparse拒绝，不保证JSON parser stderr。
保留错误与完整目录，按[支持矩阵](support.md)处理；不要把失败报告当成未发现反例或可执行重试许可。

完整语义见[合同](contracts/finding-readout-v1.md)；状态见[S15](planning/sprint-15-status.md)。
原共同预算、M1关闭、安全NOT_PERFORMED、外部真人0/0/PENDING均保持，无新release。
