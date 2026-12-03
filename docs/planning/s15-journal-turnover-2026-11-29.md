# S15 journal 观测冲突质量记录

2026-12-02接受更新：owner接受PR123，source55ce9cc正常合并3b47cf2、同tree8256239；
自身完整Engineering17/17通过，实际19SUCCESS＋1披露legacyREFUSED，接受仅限该PR。
相同63项journal测试GREEN，#124已关闭；下文保留候选阶段的真实失败、未知与当时PENDING，
不回写历史CLOSED证据，不将后来的重现追认为原失败的确定起因。

更新：2026-11-29 Asia/Singapore。Companion [#124](https://github.com/Darrenus/tickwitness/issues/124)，
归原15h持续质量容量中的4h预测，不增加S15原34h/首切片8h或稳定72父故事；不是实际工时。
M1DISABLED、安全UNASSIGNED/NOT_PERFORMED、外部真人0/0/PENDING及原协议共同预算保持。

## 两轮真实失败

PR123第一源码9f6 Engineering46247322696自然失败14raw jobs=2SUCCESS/10FAILURE/2SKIP，
没有取消。新应用测试过早跨目录导入导致8组core/native collection ERROR；专用PYTHONPATH
掩盖此错误，focused139含84新项仍通过。另有RUF043 regex raw marker和一处helper格式失败。
按真实远端QC15305175158的679B patch（SHA682a87e3a57337e1abe86ba3a8a9e4b67f4b34b7f52210d14c4241390c4f1285）
原样nativeGit应用，再延后两个测试辅助导入/补raw前缀，3个test/helper文件，无产品或断言语义变化。
历史日志与oldaux/CLOSED95/113分别保留；不能将专用通过追认为完整运行通过。

修正4979ba8/实际CIfcf50abdac367d9171e30a80135cb461b692156f的Engineering46247871439
自然终态17jobs=14SUCCESS/2FAILURE/1SKIP，无取消。六core、quality、distribution、四controls、
earlyMac及Macnative通过；Ubuntu native与aggregate失败，preview实际SKIP。
Ubuntu job141299035983：6206PASS/1FAIL/3SKIP/313warnings999.50s；
Macnative6169PASS/41SKIP/313warnings1002.60s。完整日志2190953B/11843lines、rawZIP648708B、
72制品metadata和10选定payload已取回核对；其余62正文metadata-only，未制造preview报告。
实际readout14=distribution6+Mac8；原完整receipt核对所有12blocks，非本轮完整feature资格。

唯一Ubuntu失败为未改的test_durable_cancel_from_another_controller_stops_live_owned_process[False-False]。
内部trace到SQLite optional catalog.sqlite3-journal preflight _connection399/_regular322最终namedstat。
Stat成功，但identity/type/nlink校验失败；原始具体tuple未记录，确切predicate与起因UNKNOWN。
真实COMMIT→BEGIN会出现一类可能tuple，不把后来的重现追认为当时的已确认原因。

## 先冻结明确的拒绝分类变更

[0059合同](../contracts/job-journal-turnover-conflict-v1.md)／
[ADR0059](../adr/0059-optional-journal-turnover-conflict.md)仅两文档以
 ecefcbc56f9641f14c2acfcef13542896be46e90发布到独立freeze ref并逐字节读回后才实施。
没有同步仍在运行的PR分支或取消Mac取证。0058和旧0040/0054及历史封存不修改。

只有固定readonly optional journal、当前held REG/nlink0、实际nofollow named REG/nlink1且
不同(dev,ino)，在观察SQLite连接前返回既有conflict9。普通COMMIT→BEGIN与任意unaliasedREG
替换可产生完全相同metadata，因此明确取代该特定旧3预期；不是验证替换安全或writer真实性。
危险类型/别名/observed linked-old/writer/mandatory/其他IO仍3；sameidentity无新9，原校验不变。
新held-fstat的ENOENT/EIO必须保留3，不能当成namedENOENT；descriptor保证关闭。
不打开替换内容、不返回观察、不修复或自动重试；下一次显式读取完整重新验证。
Strict optional-journal错误的人类文本附有限initial/named metadata，帮助未来定位；
没有新machine field或历史tuple补造。原控制测试四参数组合、全部断言、5s/10s窗口完全未改。

## 真实远端RED

独立codex/s15-journal-turnover-red ref的e6c7ed0a7964346ce17c33018d89061de2afbfc6，
通过既有Engineering workflow identity手动dispatch一个5min有界focused job；该专用workflow
不进入产品PR，其余full17job定义保持。旧adapter blob
f77b0b42d5cbbfe3c8cda0b2fb0a6f57b7e055fb不变；新测试blob
 e36ad8c754998dd3e422c7099d581c7bad20dccd用于之后相同GREEN。

实际run46250390845自然FAILURE：63tests=11FAIL/52PASS/0ERROR/0SKIP，7.911s。
6个真实COMMIT→BEGIN(2phases×get/events/result)、2个regular os.replace和原zero-link+regular
预期遇旧3失败；2个新held-fstat IO案例证明旧adapter未作要求的fresh recheck。
10条实际boundary records验证原REG1→同一held REG0/named新REG1/differentidentity。
所有目标为拒绝观察而非success；get/events/result后的显式rollback/fresh-read义务仍须GREEN验证。
JUnit artifact15305438343/3811B SHA5a6684728cbcf46f41036296e38ee1a3fb6e549a33e8e2b834b623865581d733
与API大小/digest及ZIP CRC核对；完整日志、元数据和45文件封存/独立native校验保留。
这里没有研究执行、native、资格、原协议槽消耗或原已提交结果重跑。

## 修复与自身资格门

实现只在原adapter固定readonly optional-journal gate中检查exacttuple，两个边界共用私有helper。
保留所有SQL/写路径/unsafe验证和schema，freshheld-fstat IO为3。拒绝后0observer连接、FDclosed、
post-boundary全部names/types/metadata/bytes不改；真实writer rollback后显式fresh-read须还原原Job/history。
所有63相同测试、旧Job/store/cancel矩阵、新head自己的完整17job与actual sdist/wheel仍PENDING。
不能继承4979的部分通过、RED失败或PR122的legacy接受例外。PR123 Draft/ownerPENDING；
#43与#124 OPEN。原shared5/8/11/golden/PR94/ref45/600/10/2不重置/退款/重跑。
无AWSStart、新资格、原24重跑、旧host export/ACK、外发联系、listener或release。
