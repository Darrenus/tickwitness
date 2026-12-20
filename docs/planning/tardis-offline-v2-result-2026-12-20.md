# R1-H2：已封存原件的离线 v2 转换结果

2026-12-20 UTC，[#150](https://github.com/Darrenus/tickwitness/issues/150)。**固定样本的 v2 来源检查与两遍确定性检查通过，完整私有证据已取回。** 这不是产品现货执行、回放、M1 或公开 Beta 资格。本文只发布安全计数、枚举和哈希，不发布许可数据、逐行内容或密钥。完整公共项目 CI 在对应 PR 上按精确源码独立验收，不能用本次私有资格替代。

## 先冻结，再解释同一原件

[合同](../contracts/tardis-bitmex-offline-v2.md)、[ADR0073](../adr/0073-private-offline-source-conversion.md)、[计划](tardis-offline-v2-2026-12-20.md)、精确配置、公开传输证书及合成密文，在 **62cae803886ecbb133f1de760b6c57ecf7546c6d** 独立发布并逐字节读回后，才实现和执行。实际解释代码的公共源为 **4ea547ac876cab369a95d28d4dfc30758329de1e**，私有最小执行树为 **f457196caf34e055762397710f9243007a2e11dc**；逐文件清单绑定两者，未混用不同仓库的 Git SHA。

输入仅为原 source064f2d6 / run50634248242 已封存的十个 decoded 文件及604B metadata，身份是 bitmex / **XBT_USDT，BTC/USDT spot**，供应商接收窗口 `[2026-07-01T00:00:00Z,00:10:00Z)`，development/exposed。没有重新取数、更新 metadata、购买、开试用、扩大窗口或替换为 XBTUSDT perpetual。

原 v1 在1MiB限额拒绝1,377,637B instrument 初始化消息的 **inspection FAIL / line_bytes_limit、parent PARTIAL** 完整保留。其源代码、配置、部分输出和已消费11/11请求不改写。v2 使用新冻结的64KiB读取块和2MiB完整物理行上限；原8MiB单分钟、32MiB累计输入、8MiB/10,000事件及16MiB dispositions上限未放宽。这是新的有界离线工程准入，不是恢复旧180s或退款。

## 实际远端资格

同一公共源、同一私有执行树的先行 [controls50644721316](https://github.com/Darrenus/tickwitness-private-validation/actions/runs/50644721316) 为 natural attempt1 SUCCESS：170个合成测试通过，其中91个为新增 v2 控制，原79个控制保留；实际合成传输解密、输出加密回传和本地惰性解密/清单核验完成后才准入真实离线执行。更早 controls50644520598 因格式/lint失败的历史保留，未解释真实输入、未运行合成传输探针，不计入通过证据。

唯一 [真实离线运行50644958174](https://github.com/Darrenus/tickwitness-private-validation/actions/runs/50644958174) 也为 natural attempt1 SUCCESS；其工作流再次完成170个合成测试，再在**同一 worker、同一 CPU/墙钟预算**内执行预登记的两遍解释。第一遍写出事件/处置，第二遍使用同限额的 digest-only sinks；输入前后哈希一致，事件与处置的字节数、记录数、SHA256及报告语义投影均相同。两份报告的序列化格式不要求逐字节相同。

新父时钟180s包含准入、认证解密、两遍解释、报告和封存；worker最多150s、CPU60s、AS512MiB，封存预留25s、进程组终止最多2s，原外层5min作业不增加。实际封存前耗时 **18.793457827s**，不是完整作业或包含封存的总耗时。worker exit0、process_reaped=true、group_absent=true；传输暂存及密钥清理确认成功。新行情请求0、研究/策略执行0，未启动 AWS 或调用模型。

两次170测试的原始日志保留了合成控制中的 `ResourceWarning`（未关闭 FileIO），不按出现警告时的用例名推定其来源。后续静态定位为fixture预先创建、但在准入前拒绝时没有交给Popen的假管道；仅修测试fixture的统一关闭，并在实际调用模拟Popen时先断言生产代码已关闭管道。五个运行脚本保持原源字节，不重跑真实解释；这项fixture修正的验证归属公共CI，不能由本次原件结果代替。历史警告不隐去，也不据本次绿色宣称所有测试和环境资格已完成。

## 固定窗口的有界观测

| 检查项 | 本次 v2 结果 |
| --- | --- |
| 输入 | 十个 decoded 文件共7,190,827B，加 metadata604B；全部匹配原封存 SHA |
| 物理行 | 5,232行／5,232条 line dispositions，十文件全部解析 |
| 消息行内数据 | 31,454 rows／31,454条 row dispositions；24,647条明确非目标滤出，没有丢弃大初始化容器 |
| 来源事件 | 6,807条，7,199,395B，在8MiB/10,000条上限内 |
| 全部处置 | 36,686条，15,178,575B，在16MiB上限内 |
| 订单簿 | 实际目标 partial1个；末态有效，未观测到无效段、重叠书或语义错误 |
| 逐笔成交 | insert99条、partial历史种子1条；两者分别记录，source DTO 的 trade mapping PASS；无重复/冲突 trade ID |
| instrument | 目标 partial1个、updates130个；当前段有效，tick/lot/multiplier与冻结 metadata 的记录相容 |
| 精确数量 | 8个 order-lot 非整数比例保留；未舍入、补齐或滤除残余流动性 |
| 原生时钟 | 6,807个已转换目标事件中，timestamp 缺失0、transactTime缺失231、选定原生主时钟缺失0；这不证明时钟校准或交易所连续流完整 |

`all_ten_files_parsed`、`all_raw_lines_accounted`、`all_message_rows_accounted` 均为true，semantic_errors=0。未知字段89,184处保留原件和明确处置，不当作已理解语义。以上是这一已暴露十分钟窗口的来源检查，不推广为其他日期、资产、数据商或真实市场完整性结论。

历史 monotonic、时钟偏差/准确性、原生连续 sequence、capture completeness、minNotional、metadata changes完整性和实际账户手续费仍 **UNKNOWN**。tick/lot/multiplier 的来源相容不等于完整历史下单合法性认证。供应商接收顺序也不等于交易所精确因果顺序、真实延迟或订单队列位置。

## 私有回传与保管闭环

自动审批曾拒绝将加密真实输入推到公开仓库；该路径已放弃，改用 owner-only 私有 `Darrenus/tickwitness-private-validation`，无公开数据发布。代码、公开证书、合成夹具及安全摘要才进入公共项目。传输采用独立临时密钥；原输出保管私钥始终留在本地，没有交给 runner、Actions secret或日志。实际运行结束后，临时 Actions secret已删除并重新读取确认列表为 `[]`。

真实运行的原 artifact **17373483374** 已完整下载，ZIP平台哈希、加密封存、解密 TAR、inventory和25个实际成员均完成字节/哈希回读。私有成员共 **29,634,427B**，包含输入、两遍报告、来源事件、完整处置、准入/传输/确定性记录及worker输出；worker stdout/stderr均0B。公开本文不附私有载荷或密钥。

| 保管对象 | 字节数／SHA256 |
| --- | --- |
| 原 ZIP artifact | 29,711,201B；`87fb185fe67b31f68c279e2380452f0817c21bd3705b354bbdb7b748bac3e094` |
| CMS密文 | 29,694,876B；`22ffc92da9f37a7e18cb7da9b9ed8655dd03696b472adf3a14260facf5e486d6` |
| 解密 TAR | 29,665,280B；`fe742aa8f1470048169fba19f62ec62ce1b71d38b3d39d0309d5733e5fef200e` |
| inventory | `b5f3e00b4ccf766df6f9cb5a8a547f8de6faec483176665d24710065295dce8d` |
| 来源事件输出 | `6bd2ffb03e7c7efde8a7631ee3d6e9960d389a4d0ed5a912f248764857f84cd5` |
| dispositions输出 | `a8b9992fc4377125fa16c9ff2089c2e1825bb6e578370b01dcd343ab3aab8c15` |

独立字节审计还核验了43,493个行／row／事件来源指针：完整物理行范围、原件SHA、行SHA及row下标均一致；两份完整inspection的47字段深比较也完全相等。最大行仍为原来的1,377,637B instrument容器。原v1的214文件／87,584,518B交付集和其中44文件／66,311,879B市场证据集均重新逐项核验，保持原哈希。

证据取回使用本地惰性字节操作，没有在本机运行项目、转换器或回放。runner 的清理与进程回收证据不构成宿主安全擦除或M1隔离认证；加密也不构成供应商来源签名、公开再分发权或独立真人复验。

## 保持的验收门与容量

**DataReady=false**；product_spot_profile_ready、replay_qualified、protocol_admitted、model_access、M1_enabled、external_human_complete全部false。M1关闭、M2不支持、模型PAUSED/原工作流禁用、外部真人0/0 PENDING、独立安全NOT_PERFORMED、ALPHA/HOLD、CURRENT132均不变。七天live采集、未来未暴露confirmation、真实业务研究案例和产品现货适配没有被本来源检查标记Done。

R1原32h仍为PR149后的26h accepted＋本次6h selected，原198h/90h预测不增加，实际工时UNMEASURED；本切片需完成公共CI及owner接受。原研究5/8/11、SDK32/shared180s、17 Engineering jobs及其上限、AWS24/45、已结束模型时钟和已消费原生诊断均不重置、不退款。本次 PASS 与 v1 FAIL 是独立记录，后续文档/公共CI不重跑本次已提交的实际解释。
