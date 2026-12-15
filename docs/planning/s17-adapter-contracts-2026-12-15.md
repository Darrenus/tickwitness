# S17-01：插件能力协商与适配器契约

选择日期：2026-12-15，Asia/Singapore。Owner在接受PR138后明确选择“S17-01：插件能力协商与适配器契约，先冻结范围，再实现和远端验证”。以既有[#49](https://github.com/Darrenus/tickwitness/issues/49)原12h跟踪，不新建稳定父故事。S17原32h为12selected＋20UNCOMMITTED，#50／#51未选择；预测不代表实际工时，actual effort UNMEASURED。

接受基线PR138：source9d9e1c0bdfca9232323fdf90ffeda84070e669b5、实际CI32f84e90d6a286bfec39f2b08ddd7eb272a181eb、owner merge ecacfab9cfeafc91b5c396f35a28182368e59346，同tree898ff169a22d4e3bd7c5a64e126f3fd1269c0c50；自身21检查通过，旧证据保留。本次明确技术选择覆盖此前“不自动S17／不另选适配器”的前瞻停止安排，不改写原停止决定或假定S16全部Done。S16仍15accepted＋5selected＋12UNCOMMITTED，原#134／#48 OPEN；其动态技术FAIL、真人／beta／安全依赖保持。

## 价值与实际缺口

现有ReplayPort只有run；Nautilus原生、Subprocess及Bounded声明capabilities，但运行路径没有调用require。application replay_dataset目前只核dataset/data/spec绑定，没有统一pin返回engine三元组。泛型EngineCapabilities对非枚举字符串没有新的插件边界保护。扩展者因此缺乏可复用、明确拒绝能力／版本不匹配的接口。

本故事只将一个现有、明确受信任的NautilusTrader1.231.0适配器接入[插件合同v1](../contracts/replay-adapter-plugin-v1.md)，不引入第二引擎或动态发现。Domain负责不可变描述符、请求与纯协商；application负责惰性factory、输入预检及结果契约；基础设施声明既有pin；CLI作为composition root选择明确provider。

## 交付与预算分配

| 原12h内工作 | 预测 | 交付 |
| --- | ---: | --- |
| 冻结／ADR | 2h | 本范围、合同及ADR0066先实际push并精确读回；此前不写实现 |
| 实现 | 4h | 严格协商、惰性wrapper、固定provider descriptor及资格CLI集成 |
| 远端验证 | 4h | 可复用公开契约断言、正负例、原native业务oracle及原CI |
| 文档／证据 | 2h | 支持边界、实际source/CI/包/日志；不把绿色直接记为owner接受 |

原17 Engineering jobs、600/1800/2400/900等原job/操作上限、SDK32／同一180s保持。公开suite无隐藏replay，只验证传入结果；原Nautilus integration现有调用经wrapper保留次数和业务断言。测试fixture replay不消耗或创建FrozenProtocol研究尝试；既有研究路径不接入新插件收费或发现机制。所有project import/test/lint/type/build/install/native仅远端GitHub Actions CPU，本机仅静态编辑、Git/gh及惰性字节审计。

## 验收与非目标

- 未知／类型错误能力、未知合同版本、任一pin不匹配在factory前拒绝；已知CHECKPOINT／explicit_queue不因插件自报而取得本版资格。
- 接受的调用先预检，再factory一次、provider descriptor核验、run一次，最后重载canonical bytes并核dataset/data/spec、engine id/version/semantic及实际input前缀；失败不返回伪成功。
- 公开suite可由core安装导入，无pytest/native隐式依赖，无自动执行。第一个Nautilus真实native资格沿原测试调用给证；fixture控制与实际native分别标明。
- 旧ReplayPort、SDK、ReplaySpec／ReplayResult exact schema、worker IPC、比较器／评价器不改解释；旧fixture canonical bytes不变，不把plugin版本加进旧environment。
- CLI保留原无效timeout先于dataset IO的检查与exit语义；不增加plugin/module/path参数或自动发现。
- #49在自身远端验证、证据核验和owner接受前OPEN。#50开发指南／参考实现、#51第二适配器选择、S18迁移未选择。

原47166999241 A1仍FAIL／1of16／0有效action/actor命令/grade，wire819B丢失、model/usage UNKNOWN。workflow disabled_manually；无模型调用、probe、dispatch、refund、reset或15未用再准入。原5/8/11、golden、PR94、reference24+21=45与600/10/2保持；不启动AWS、不重跑原24或后置ACK。M1 DISABLED、M2unsupported、真人0/0 PENDING、安全NOT_PERFORMED、ALPHA-HOLD；不发布beta/release，不晋升CURRENT132，也不自动选择S17其他故事或S18。
