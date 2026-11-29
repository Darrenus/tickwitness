# Sprint 14 核心诊断补强状态

更新：2026-11-29 Asia/Singapore。核心 fallback；MCP／HTTP DEFER，核实需求 UNKNOWN。

## 已接受的五个切片

| 切片 | Owner 接受与合并 | 接受源码自己的远端验证 |
| --- | --- | --- |
| S14-01a／#40，8h预测 | PR117/source09dc19e→merge484fab84f78c55ed7ac1bdfd3cb14af93cf8d1b6；Darrenus于11:52:43接受合并 | Engineering16/16、focused128、Transport91、Docs162/984；legacy REFUSED另记 |
| S14-02a／#41，8h预测 | PR118/source3e665465b7b764cfc48c94964433939c4477e13a→mergefcbb0fb1bcbe97e312e4955ad71f1b58c7d027df；Darrenus于16:16:54接受合并 | Engineering17/17、journal34／inspection155／baseline128、Transport91、Docs167/1005；legacy REFUSED另记 |
| S14-02b／F03／#41，4h预测 | PR120/sourcec218754959aedb5759eb6ba96b6b1dc89477a943→merge06fe2ef1267728c849f71bbdee54c90409015bd3；Darrenus于17:33:49接受合并 | Engineering17/17、Job focused253（含34新项）、journal34／inspection155／baseline128；legacy REFUSED另记 |
| S14-03／F04／#42，8h预测 | PR121/source144db8d→mergee34a1cdbb27f927c7d354604a4cc298071277d38；Darrenus于2026-11-29 15:44:50接受合并 | Engineering17/17、focused402含126新项、installed117；legacy REFUSED另记 |
| S14-01b／F05／#40，4h预测 | PR122/sourceab16→merge621178073ea047d6e274d05060d9d91a4316fa59；Darrenus于2026-11-29 17:02:12接受合并 | Engineering17/17、finding231／pair402／Job253／journal34／inspection155／baseline128；新finding77，legacy REFUSED另记 |

[PR118](https://github.com/Darrenus/tickwitness/pull/118)在2026-11-28T08:16:54Z正常matching-head合并。
Merge与source同tree64e1806b53c7c342f32f368080628eefb0cd11b2；实际CI checkout5d6e292a531573506551959265a68c44059792bc。
当时20checks为19SUCCESS＋1已披露legacyFAILURE／0pending，required documentation／engineering满足，
分支保护未修改或绕过。接受例外只适用于该PR，不构成下一候选的全局豁免，也不把失败改为通过。

01a按[baseline合同](../contracts/baseline-evidence-diagnostics-v1.md)／ADR0052先冻结55d4ec6，
仅对有效manifest声明的CAS leaf真实ENOENT提供role(s)/SHA，保留原code/exit3与成功回执。
02a按[检查合同](../contracts/inspection-absence-context-v1.md)／ADR0053先冻结64cca6f，
在六个真实lookup提供request/dependency上下文，保留原读取顺序、各code/exit4、回执及预算消耗语义。
有效未完成reservation仍成功reserved_unfinalized、budget_consumed=true；缺件不证明预算可用。
这些是CLI适配层能力，没有扩展SDK五方法／七导出或研究执行权限。

PR118另有持续质量companion[#119](https://github.com/Darrenus/tickwitness/issues/119)，现已接受并CLOSED。
先冻结6239889的[Journal合同](../contracts/job-journal-unlinked-read-conflict-v1.md)／ADR0054，
在未改adapter时取得真实31PASS/3FAIL，再取得相同34项全通过及完整原取消矩阵。
仅固定optional journal只读REG/nlink0＋实际named no-follow ENOENT进入已有conflict9；
writer、mandatory、替换/relink、alias/type和其他IO仍strict3，不重试或扩大期限。

[失败历史](s14-02a-job-journal-2026-11-28.md)保留原4ce取消测试失败、2fd确定性RED、
5a安装checker失败与25f格式失败及后续取消。4ce原inner文件、5a原差异字段和child回执仍UNKNOWN。
当前3e的macOS目录nlink观察不追认旧起因。原16-call/90s/15s检查已在六安装消费路径产生96条通过观察；
副本持久names/type/bytes及原源树strict保持，实际日志、全部110制品metadata及四份选定payload已收齐，
其余payload是metadata-only。没有声称所有110份正文均下载。

## 已接受的S14-02b／F03

[PR120](https://github.com/Darrenus/tickwitness/pull/120)于2026-11-28T09:33:49Z正常matching-head合并；
sourcec218与merge06fe同tree20c19817f28247a4e638dea10dca8ba953df56dc。
当时20checks为19SUCCESS＋1披露legacy REFUSED／0pending，required Docs／Engineering满足。
原非必需失败没有改成成功，接受只限该PR；父项#41按已接受12h实际CLOSED。

[Job结果合同](../contracts/job-result-refusal-context-v1.md)／ADR0055先以3b0eccf仅文档实际推送并读回。
实现只在原完整get成功后的non-SUCCEEDED分支补充四种已知持久状态；原job_conflict/9、
原message与SUCCEEDED结果字节保留。第二result读及缺件、损坏、BUSY等未知路线不重分类，
不承诺两个read transactions原子性，也不授予研究retry、退款或有效状态推断。

接受源码自身Engineering46126967098完整17/17：focused253含34新项，journal34、
inspection155、baseline128均无fail/error/skip；six core、two whole native、four controls、
distribution与preview均实际终态成功。安装Job观察为14条（distribution2、native Ubuntu4、
native macOS4、一个preview core-only4），不是16条：5次已知状态拒绝与9次原字节成功，
source/copy保持。既有inspection96条仍通过。Docs169/1011、Transport91通过。
Legacy46126967107仍因未知attachment拒绝，commands=[]、load=false；
反例未执行，研究计数NOT_RECORDED，不能填0。原格式失败与取消历史及metadata-only边界保留。

## 已接受的S14-03／F04

[PR121](https://github.com/Darrenus/tickwitness/pull/121)已正常matching-head合并为
e34a1cdbb27f927c7d354604a4cc298071277d38，账号Darrenus，2026-11-29T07:44:50Z；
source144db8db1e60ec94cc22f13822d4ef4f1aaa9f5b与merge同tree46e6dd74c5f330b2aa0a4784f72d9fcd057f1ee8。
原Docs/Engineering required通过，20checks19SUCCESS＋1disclosedlegacyREFUSED／0pending；
保护未改、无admin/bypass，接受仅限该PR。#42按原8h范围CLOSED。

[十二角色合同](../contracts/tagged-pair-missing-object-diagnostics-v1.md)／ADR0056先冻结3b668204。
接受源码自己的Engineering46132642722完整17/17，402focused含79infra＋47CLI新项，
旧Job253／journal34／inspection155／baseline128均无fail/error/skip。
六core、两完整native、四Job控制与实际archive/wheelpreview通过；native Ubuntu6003PASS/3skip、
macOS5965/41，均313warnings；原40/15min上限未改。
五安装路径实际117次=24/23/23/24/23；native11uniqueSHA通过normalized/raw alias覆盖12role，
5success＋67typed＋45generic，原件/副本状态与退出码符合harness观察。
旧Job14／inspection96保持；source/copy未独立重扫远端已收尾文件系统。
原标准回执字节及sourcebundleid与core2/native4实际报告绑定正确。

完整17job rawtext2496037B／13481lines、rawZIP738321B／349members、112制品metadata
及7选定payloadZIP取回并核对APISHA/size/CRC，其余105body是metadata-only。
旧审计CLOSED311／index61f54372e2d81ff948d48dd60aff841340f8d3566bd7a8e586ce6e8ece42a675不改；
新接受封存CLOSED14另存。Docs171/1013与Transport91通过。
Legacy46132642725仍startupREFUSEDunknownattachment／qualificationSKIPPED／hostUNKNOWN，
commands=[]、load=false、retry=false、counterNOT_RECORDED，不推断0或资格通过。

## 已接受的S14-01b／F05／#40

不是为填容量自动消耗余4h：现有十四角色reader、manifest/object同归BundleError的删除回归，
以及verify-tagged-findings和安装relocated-finding消费者证明可定位性缺口。
按原核心fallback明确选择父项01余4h；S15 viewer/transport需求UNKNOWN，不选其实现。
[合同](../contracts/tagged-finding-missing-object-diagnostics-v1.md)／
[ADR0057](../adr/0057-tagged-finding-missing-object-diagnostics.md)已以
75e1772df764c8cdd81d05649b9d5b7bb0f53ec2仅两文档commit/push并真实读回后才实施。
[PR122](https://github.com/Darrenus/tickwitness/pull/122)已由Darrenus于2026-11-29T09:02:12Z正常matching-head合并；
sourceab16dfed5c5c3e6a3a28b43b2ee4bb0fd96122a3与merge621178073ea047d6e274d05060d9d91a4316fa59同treeaddd898b4caafd93876d33dd42154ade81d284aa。
自身Engineering46240978013完整17/17，20checks19SUCCESS＋1legacyREFUSED／0pending；
保护未改、无admin/bypass，接受仅限此PR。父项#40按8＋4=12h CLOSED。
六focused231/402/253/34/155/128无fail/error/skip；native Ubuntu6123PASS/3skip、macOS6085/41，
均313warnings；原40/15min限制不改，preview13m06实际成功。
新finding五路径77次=16/15/15/16/15，5success/67typed/5generic；全部14roles及完整aliases覆盖。
旧pair117／Job14／inspection96仍通过，source/copy保持为harness观察，不是独立远端FS重扫。
完整17job文本2577540B、rawZIP754656B、113制品metadata及8选定payload已取回核对API SHA/size/CRC；
其余105正文metadata-only。旧首次e47格式FAIL／后续CANCELLED且actorUNKNOWN保留；
远端精确QC只压缩一处CLI测试排版，不改语义。旧CLOSED530及新接受CLOSED14分别封存。
Legacy46240978171因unknownattachment startupREFUSED、qualifierSKIPPED、hostUNKNOWN，
commands=[]/load=false/retry=false/countersNOT_RECORDED，不能推断0或M1资格。

独立TaggedFindingMissingObjectError只依据有效14manifest和安全containers，使用不改的共享
completedscan/openENOENT primitive。先结构后最小缺失SHA，aliases完整排序；
missing root4，其他IO/unsafe/hash/read/post-open ENOENT仍generic3。
仅verify-tagged-findings投影固定reason、role、roles、sha256及原code3。
真实issuer的publish→reread仍generic {code,message}/3；已发布目录保留，无cleanup/retry或虚假成功。
只显式取代F04一个finding-leaf CLI泛型预期，旧冻结合同/封存不改，baseline8／pair12／search独立。
SDK/domain/application/schema及研究权限不扩。

| 类别 | 必须实际验证 | 当前状态 |
| --- | --- | --- |
| 正例 | recorded-real finding原成功回执逐字节保持，FINAL内容范围及未认证人类/来源字段不变 | 自身远端已验证 |
| 反例 | 全14role/unique/aliases/multiple、真实stat/open unlink、结构优先；原件及副本保持 | 自身远端已验证 |
| 未知／其他拒绝 | root/container/IO/unsafe/hash/limits/post-open及pin/confirmation原路线；真实发布后重读失败generic3且保留output | 自身远端已验证 |

安装helper在原2/4-profile findingloop后一次复用standard-gt/relocated-finding及原verification；
Nunique＋2≤16 reads/shared90s/child15s=1valid＋Ndeletion＋1missing/unsafe优先拒绝。
只copy/verify，不增加authority/freeze/issue/native/Job/protocol/research调用。
复用不改的pair纯guard/inventory/diff/stream工具；CLIimport前class-compatible禁双SQLite/native/
socket/worker/researchrepo及publication，并捕获吞掉尝试。
无sidecar排除，先child/stream/timeout与source/copy前后再统一判；不承诺atime/目录clock或hostile隔离。

## 原容量与未承诺工作

| 容量部分 | 预测 | 接受／承诺状态 |
| --- | ---: | --- |
| 父项01／#40首切片01a | 8h | 已接受 |
| 父项01剩余01b／F05 | 4h | 随PR122已接受，父项#40 CLOSED；合同1＋实现1＋远端验收1＋文档1 |
| 父项02／#41首切片02a | 8h | 已接受 |
| 父项02剩余02b／F03 | 4h | 随PR120已接受，父项#41 CLOSED |
| 父项03／F04／#42 | 8h | 随PR121已接受，父项#42 CLOSED |
| 原S14总容量 | 32h | 已接受32＋已选择0＋未承诺0 |

全部为预测，不冒充实际工时。稳定72父故事、原12/12/8h上限不变，#40／#41／#42及#119均CLOSED。
下一独立切片见[S15状态](sprint-15-status.md)，不借用已接受S14容量。
原条件transport forecast保留为历史，需求UNKNOWN／DEFER，不与当前tagged诊断叠加。

## 保留的人类门、原研究预算与运行边界

M0只支持可信owner及既有资格profile；M1未集成／DISABLED，M2不支持。
ReviewerUNASSIGNED／独立安全NOT_PERFORMED；[#24](https://github.com/Darrenus/tickwitness/issues/24)
外部真人0attempts／0successes／PENDING。实际案例表空，联系／回复／意向／协助／决定UNKNOWN，
没有激活日期、30天窗口或可计算复用率。CI、AI审阅和owner合并不代填人类证据或宣称beta。

所有项目import/test/lint/format/type/build/native回放远端执行；桌面仅静态编辑、nativeGit/gh与惰性字节检查。
原5/8/11槽、golden、PR94、实际参考24＋历史21=45和600/10/2窗口不变。
失败／中断／未知不退款，真实新执行须同一原协议新槽，已提交结果不重复执行。
不启动AWS／新资格／原host export或旧ACK，不开放listener、外发联系或release，所有CLOSED封存不改。
