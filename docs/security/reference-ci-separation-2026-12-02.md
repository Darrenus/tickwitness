# 参考CI职责修复与资格状态

2026-12-03接受更新：owner接受[PR125](https://github.com/Darrenus/tickwitness/pull/125)，
source66d7f8d377ee212f4bc68a96541562350d0986e6由Darrenus于2026-12-03T03:58:20Z
（11:58:20 Asia/Singapore）正常合并4c2c1323d1bdf2b5889be920c1f62ae2e23f4902。
source、实际CI702998538e278643ce036fa2a41f6406ea5b8339及merge同tree95f628cf0ae5289895dcc4fca35b0461ed86c4f4。
该源码自己的最新Engineering17/17和总20/20检查通过：实际执行A1十三项＋A2 native Mac＋
A3 inspection/preview/aggregate，不称首轮自然17或A3全部重跑，旧失败与取消均保留。
405项reference-contracts通过仍只表示源码合同回归，host_qualification=NOT_RUN、
旧GHA NOT_QUALIFIED、M1DISABLED／not integrated不变；独立安全UNASSIGNED／NOT_PERFORMED、
外部真人0/0/PENDING/#24OPEN及原共同预算均保持。#126维护随PR125接受，4h预测归原15h质量reserve。

以下为2026-12-02修复时的历史快照；其中本维护head远端／owner PENDING由上述接受更新取代。
原始f80结果、严格REFUSED和其证据限制保持，不以新source绿色回写历史。

2026-12-02 Asia/Singapore。维护缺陷[#126](https://github.com/Darrenus/tickwitness/issues/126)，
随尚未接受的[PR125](https://github.com/Darrenus/tickwitness/pull/125)继续修复。
本维护head自身远端验收及owner接受PENDING；M1DISABLED/notintegrated，M2unsupported。
独立安全reviewerUNASSIGNED／NOT_PERFORMED，外部真人0/0/PENDING/#24OPEN。

## 实际原因

已封存的[legacy46813720188](https://github.com/Darrenus/tickwitness/actions/runs/46813720188)
对应sourcef80ffc2866c88a363b38b26a172e5b95d9fe97a3。实际读取123条loaded profile／123条attachment，
其中100条内核导出值为`<unknown>`：91unconfined、5enforce、4complain。
原安全门无法证明这些opaque规则与固定bwrap路径完整无冲突，按冻结合同主动拒绝。
这不是将未知字符串解析成安全规则的兼容性缺陷。

实际为preflight REFUSED、commands=[]、load_submitted=false、retry_performed=false，
qualifier步骤SKIPPED。Host诊断UNKNOWN，admission／charge计数NOT_RECORDED；
不能从空命令或未执行qualifier推导出新的零计数证明。完整失败及原始文件保留，不回写CLOSED924。
[旧GHA证据](restricted-reference-evidence-2026-11-19.md)中的124/100是当时另一VM的记录，
不是本次123/100的替代来源。上游源码可解释opaque导出，但不是该VM运行内核的二进制绑定。

## 影响范围

| 对象 | 保留的实际结论 |
| --- | --- |
| f80源码的M0回归与安装结果 | 自身Engineering46813720106自然17/17、68新测试／35安装调用及16回执绑定仍有效；owner未接受，PR仍Draft |
| 旧GHA attached-policy参考 | REFUSED／NOT_QUALIFIED；未完成加载、transition或完整攻击资格 |
| 已接受的独立EC2v3参考 | [历史24PASS／累计45及只读收证](ec2-reference-recovery-v3-evidence-2026-11-27.md)保持原范围，不重跑或扩大 |
| 产品M1与人类门 | 产品M1未集成／关闭；真实参考成功、源码CI或owner接受均不代替独立安全与外部采用 |
| 本维护head | 需要自己的完整远端回归、安装证据与owner接受，不能继承f80结果 |

## 修复的是自动CI职责

[ADR0047](../adr/0047-dedicated-ec2-reference-admission.md)早已选择无exec attachment的独立EC2参考，
旧GHA真实资格工作流却仍在每次PR／main push重复运行。保留严格拒绝，修复这一过时调度。
[合同](../contracts/reference-ci-separation-v1.md)／[ADR0061](../adr/0061-reference-ci-purpose-separation.md)
先以4cd86119b937d714b2482fce0e4dd9a1bb7b9f3d仅两文档实际commit/push／精确读回，之后才实现。

新的Reference contract regressions／reference-contracts工作流在PR、main push和workflow_dispatch中
只运行非特权合成合同回归。它覆盖原unknown拒绝、预算入场／资格判定与EC2v3夹具边界；
不调用真实qualifier、不加载政策、不操作AWS／SSH／IMDS、不新增探针或研究入场。
原政策、parser、bootstrap、qualifier、provider与旧负例保持原字节。

原f80工作流完整归档在[research/security](../../research/security/legacy-restricted-reference-workflow.yml)，
位于active Actions之外。归档不是允许执行的手动捷径；重新启用旧GHA资格需要另行冻结可观测环境和
同一原预算下的入场合同。本修复不提供新的资格按钮、窗口或策略权限，也不使用continue-on-error把REFUSED改为通过。
新`.yml`配置使用JSON语法这一有效YAML子集，便于以stdlib解析实际配置并回归权限／调度边界，不增加YAML依赖。

## 如何解释新的绿色检查

真实pytest JUnit由单独的有界只读评估器核验，原始JUnit与报告一起保留。
只有非空实际testcase、声明与实际计数一致、无failure/error/skipped时才可PASS。
真实失败为FAILURE；缺失、损坏、零测试、未知结构、计数不符、跳过或不完整证据为UNKNOWN；
FAILURE与UNKNOWN均为非零，不能靠声明header或缺失报告得到绿色。
报告独占写入，不覆盖旧报告；输入、元数据和输出上限见冻结合同。

报告明确scope=SYNTHETIC_CONTRACT_REGRESSION_ONLY、host_qualification=NOT_RUN、
legacy_GHA_reference=NOT_QUALIFIED、product_m1=DISABLED、independent_human_security=NOT_PERFORMED。
源码／run／attempt只是CI关联元数据，不是签名、宿主manifest、导入证据或预算凭证。
报告不补造host／probe／admission／charge计数。新检查通过只表示源码合同回归通过，旧GHA资格仍未通过。

## 验收与原预算

本维护4h预测＝合同1＋实现1＋远端验收1.5＋文档0.5，使用原15h持续质量reserve。
先前journal companion4h＋本次4h均为该原reserve内预测，不是测得工时或新增容量。
S15功能仍8accepted＋6selected＋20UNCOMMITTED，#43／#44各余6h未承诺、72父故事不变。

新head须取得自身完整17job Engineering、Docs／transport／reference-contracts及实际source archive／wheel证据。
结果、缺口与owner接受在PR内据实更新，不能借用f80或已接受PR123的绿色或legacy例外。
项目import/test/lint/format/type/build/native执行继续全部在远端；本次不执行真实主机资格。

原共同5/8/11、golden、PR94、reference24+21=45、600/10/2窗口保持。
无reset/refund/已提交结果重跑、AWSStart、新资格／原24重跑、旧host export/ACK、外发联系、listener或release。
外部案例表EMPTY，contact/reply/intent/assistanceUNKNOWN，无激活／30天复用窗口；
CI、AI和owner接受不代填人类门，M1继续关闭。
