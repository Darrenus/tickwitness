# R2-01a：产品现货适配合同准备

日期：2026-12-24。执行 [#152](https://github.com/Darrenus/tickwitness/issues/152)。用户接受 [PR151](https://github.com/Darrenus/tickwitness/pull/151) 后，已接受 main 为 `2fc007291d5b850a712c4d4fb1ce585dfd6a2f11`；普通受保护的 fast-forward 合并保留该源码及 Darrenus 作者／提交者身份。PR 自身检查、合并后 main 自身检查及本合同候选检查分别留证，不互相继承绿色。

本轮仅冻结[产品现货适配合同](../contracts/product-spot-adapter-v1.md)、[机器可读合同](../../research/contracts/product-spot-adapter-v1.json)、[ADR0074](../adr/0074-versioned-product-spot-boundary.md)与本容量／验收计划。合同独立发布并精确读回先于任何后续实现；新版本名称、issue 或配置文件均不构成执行权限。

## 容量与顺序调整

R1 原 32h 已由已接受工程切片用满：可行性 6h、单位检查 4h、declared-grid 检查 4h、原件获取与 v1 转换诊断 12h、离线 v2 6h。接受这些工程结果不表示原七天 live 采集、产品 normalized／spot profile、未来 confirmation 或真实业务门 A 已完成。原负结果和未完成业务范围继续单列，不重写为 Done。

本次从原 R2-01 的 16h 内前移选择 **R2-01a 合同准备 4h**，不是新增 4h，也不从旧 S15／S16／S17 或日常质量钱包借款。

| 原预测 | 本次选择后的容量账 |
| --- | --- |
| R1 32h | 32h accepted；业务未完成项保留 |
| R2-01 16h | 4h selected，仅合同准备；12h UNCOMMITTED |
| R2-02 10h | 10h UNCOMMITTED；前向窗口和实际研究执行仍 NOT_READY |
| R2-03 8h | 8h UNCOMMITTED；固定业务案例尚未选择 |
| R2 34h | 4h selected + 30h UNCOMMITTED |
| R3／R4／R5／R6 | 原 32／34／32／34h 预测，本轮未选择 |
| 全部专项／日常质量 | 原 198h／90h 不增；actual effort UNMEASURED |

4h 包含合同、现有接口与阻塞分析、审阅、远端所需检查和取证，不另在 90h 中重复计价。预测不是已测工时或完成保证。

原七天 live 等未完成 R1 范围不隐含在已接受的 32h 中，也不当作免费完成。若未来仍保留这些交付，须先从尚未选择的未来范围中等量重排；本轮不回补旧小时，不并列承诺全部旧范围再追加新工作。

这是对原 R2-01 需 R1 来源闭环之依赖的显式准备顺序调整：仅允许先做不可执行的语义设计、接口与准入条件，不宣布 R2 实际执行 Ready。余 12h 仍未承诺能完成全部跨层实现；若估算不足，应在实施前等量后移尚未选择的 R2-03 或后轮范围，不能加码 198h、恢复已用容量或削减验收。

## 本轮范围与业务边界

限定单交易所 BitMEX `XBT_USDT`、BTC／USDT 现货；不得混为 `XBTUSDT` perpetual。拟议产品 spot／clock／units／cash 版本与旧 normalized-events-v1、EUR／USD margin、旧账户 oracle、协议和发行件严格隔离。不能只换资产标签或 semantic_id，仍复用硬编码的旧 worker／evaluator 后宣称已接入。

| 本轮交付 | 本轮不执行 |
| --- | --- |
| 关闭字段的语义合同、能力与拒绝顺序 | 产品 bridge、normalizer、NativeInstrument、ReplayInput 或账本实现 |
| 来源 DTO 到产品 observation／cash／clock 的拟议边界 | 读取或处理真实 source DTO、重新解释 raw、写 DatasetStore |
| 精确数值阻塞、未知项和跨层验收矩阵 | 新取数、latest metadata、采购、试用、供应商联系 |
| 后续实现的阶段依赖和一次容量选择 | 新 native／策略／研究／模型运行，或新实际准入、secret、dispatch |
| 精确发布／读回与远端文档、既有必需 CI 证据 | AWS 启动、M1 开放、真人计数、CURRENT132 或发行提升 |

已有 source-v2 来源检查在固定 development／exposed 窗口通过；它不是产品 normalized schema、DataReady、spot profile、回放或实际下单合法性认证。保留 6,807 个已提交 source events 的身份和处置边界：book partial 的多个 level 行、instrument 控制更新等可能形成聚合或控制映射，不能未经合同就要求 native／normalized 记录同数，也不能丢弃没有一对一映射的来源项。每个采用、聚合、控制或拒绝均须能够追到原 source origin。

结构 crosswalk 完整性与状态时间线／查询就绪必须分别返回。已提交的 parent dispositions 不是完整 control 值日志；仅凭现有字段名或分类，不能保证恢复全部 table／action／filter／reset 的值与作用域。因此，即使 6,807 个 source atoms 均计账，也不保证该 DTO 足以直接重建完整产品状态。opaque control 的时间或影响范围无法恢复时，必须保留 UNKNOWN／NOT_EVALUABLE；不得复制相邻事件时间、沿用共同 bootstrap、跳过控制或根据计数完整推断查询就绪。

查询权限还须同时约束 UTC ceiling 与 carrier prefix；相同 UTC 时间也不能越过已声明 prefix 连接后来的 instrument／metadata。不能确认失效控制相对 cutoff 的位置或作用域时，返回保守未知，而非使用后续 bootstrap 或规则。

当前只登记该映射与拒绝的设计。未来读取已提交 DTO 也要先选定其有界工程范围；不得以其已经封存为由复用已结束的 v2 准入。若证据不足，后续补证须另冻来源版本与新工程范围，在 R2-01 余 12h 内单独选择，或先等量后移未来未选项；不当作免费补做已接受 R1，不更改或重跑旧 v1／v2。

## 必须明确的数值闭包与未知项

市场数量量子为 `10^-8 BTC`，来源记录的下单 step／min 为 `10000` native amount units，即 `0.0001 BTC`；它们是不同规则。已记录的 8 处 order-lot 非整数比例保留为来源观察，不能舍入、补齐或过滤市场流动性以满足下单网格。

现有记录价格量子与市场数量量子的乘积为：

`0.5 USDT/BTC × 0.00000001 BTC = 0.000000005 USDT = 5×10^-9 USDT`。

它低于已声明 native USDT8 的 `10^-8 USDT` monetary quantum。订单数量符合 step 不保证每次部分成交及其费用能在 native Money 中精确表示；不能把构造器的自动舍入、截断或零值当成产品政策。合同应明确该闭包阻塞、精确算式和拒绝条件；未经新政策与资格，不以“native 调用完成”替代逐资产账本守恒。这里是潜在数值域阻塞，不宣称已在真实成交中观测到结算损失。

| 字段／能力 | 当前口径 | 后续执行门 |
| --- | --- | --- |
| BTC／USDT、spot 身份、所记 tick／lot／multiplier | 来源限定范围的既有证据 | 不能外推至 perpetual、其他日期或 latest 规则 |
| 市场数据精确数量／origin | 保留原件与全部 residual | 下单过滤器不参与静默删改市场数据 |
| monetary quantum／费用余位／partial-fill notional | 新 cash 合同显式声明；上述 USDT8 闭包尚不成立 | 不可表示即明确拒绝；不得隐式舍入 |
| 实际账户费率、VIP、费用资产政策 | UNKNOWN，旧合成 CASH 结果不选择产品历史费率 | 不默认零费；未知历史费用阻断相应历史执行资格 |
| 历史 minNotional／完整过滤器与 metadata changes | UNKNOWN | 不把 absent 当无过滤器、默认零或历史合法 |
| native continuous sequence、历史 monotonic／offset／校准 | UNKNOWN | 不补零、ordinal、receive time 或当前时间冒充原生证据 |
| timestamp／transactTime／vendor receive order | 独立保留原字段与选择来源；UTC ceiling 与 carrier prefix 同时生效 | 旧时钟合同不容纳时须版本化或拒绝，不能假兼容；未知 control 不补邻时刻，同 UTC 不跨 prefix 取后续规则 |
| July1 已暴露样本 | development／exposed | 不能拆旧样本制造未暴露 confirmation |
| 显式 hypothetical 费用／过滤器 | 如未来支持，须独立模式、身份、权限和结论 | 不能转成 historical-qualified、实际费率已知或本轮执行权 |

未来条件研究与历史有效性须分别评价。显式 hypothetical 不等于已取得实际研究权限，也不允许借旧协议剩余槽、构造空 ledger、重置 Budget 或恢复结束的总时钟。

## 后续实现候选，尚未选择

下面仅用于解释原 R2-01 余 12h 的下一次拆分方向，不是已选择任务或完整交付保证：

1. **R2-01b，拟 4h：来源可适配性、关闭格式和不可执行 preflight。** 先判断已提交 source DTO／parent dispositions 能否支持拟议 schema、结构 crosswalk、状态／查询语义；实现采用／聚合／控制／拒绝对账与 UNKNOWN 拒绝路径、纯精确单位检查。bridge／normalization 只在证据和后续资格支持时推进，不保证 committed DTO 的完整计数足以直接还原状态。先合成；真实已提交 DTO 的新处理另冻具体准入和资源合同。证据缺口需要的新来源版本或补证也须另选范围与容量，不重解释原 raw 或重跑旧 v2 来免费补齐。
2. **R2-01c，拟 4h：funded CASH 与 worker 接口。** 本金、可用／冻结余额、部分成交、费用资产／精度／预留和逐资产守恒；新的 NativeInstrument 与版本化 worker envelope。新 native 资格先冻结具体数值上限和合法执行授权，不重跑已消费的 R1-01 原生诊断。
3. **R2-01d，拟 4h：最窄纵向链路。** CLI → 共用应用服务 → 唯一 coordinator → worker → protocol／evaluator／scenario／pair → 独立 verifier。拒绝、未知、失败、EOF 在途和已提交结果 ACK／恢复均可核验，真实运行消耗其原协议合法新槽，已提交结果只读恢复。

旧 stable SDK 的五个声明／数据方法不因此扩成公开 run／Job 桥，Agent 也不获得内部执行入口。SDK 扩展或 R3 工具权限以后分别冻结。若跨层改造、时钟版本或资金精度超过余 12h，先重估并等量移出未来未选工作；不能以 bridge 半接入或旧 FX executor 改名完成 R2-01。

R2-02／03、R3–R6 继续按原依赖选择。缺乏可解释账本就不推进实际研究 Agent；M1 或独立复核不足就保持关闭，不自动退回 M0 接受越界执行。

## 本轮与后续验收矩阵

| 验收层 | 本轮合同／读回要求 | 后续实现正例 | 后续负例／未知例 |
| --- | --- | --- | --- |
| 冻结身份 | 合同／JSON／ADR／计划独立发布并精确读回，引用唯一 issue 与源码 | 只接受已选择版本和匹配身份 | 漂移、未知／重复字段、bool／float 伪版本、缺必填项先拒绝 |
| 资产与能力 | 列明 source、product、旧 FX 的边界 | BTC／USDT 新 spot 版本与旧 margin 原行为分别验证 | perpetual、wrong symbol／schema／adapter、旧 pin 不匹配 |
| 来源与映射 | 每个 source 项有采用／聚合／控制／拒绝语义，结构完整与状态／查询就绪分开 | 有足够控制值与时序证据时，核对 snapshot／delta／trade／instrument 的 origin 与状态作用域 | 缺项、重复映射、损坏、opaque control／reset／作用域未知、伪 bootstrap；完整计数不替代状态证据 |
| 单位与资金 | 给出 USDT8 数值闭包阻塞与精确政策 | 本金／reserve／fee／partial／cancel 逐资产守恒 | subunit notional／fee、溢出、资金不足、非法订单量、第三资产费用不支持 |
| 时间与 metadata | 原生和 receive 来源分开，未知保留；UTC ceiling 与 carrier prefix 同时约束 | 合同支持范围内的精确转换，同 UTC 仅限已声明 prefix | null／非法时间、倒序、缺 seq／monotonic／offset、untimed control 无法定位、跨 prefix 的后续 metadata、未知历史 fee／filter |
| 准入与持久化 | 明确当前 executable=false，不建立运行权限 | 前置拒绝、唯一预留、原预算和发布 fencing | 在拒绝前构造 ledger／worker／engine、借旧槽、换 ID 续命 |
| 恢复与终态 | 冻结 read-only ACK 与失败／不可评价界限 | 已提交结果恢复不再执行 | 启动不确定、超时、部分发布、未知不能变 PASS |
| 兼容与公开面 | 旧 schema／FX／SDK／CLOSED 原件不重解释 | 新路径和独立 verifier 纵向资格 | 新版本名存在不等于接入，私有数据不公开 |
| 远端证据 | 当前仅远端文档与既有 required CI，精确 head／checkout／产物绑定 | 后续按各自范围选择合成与实际资格 | 不借旧绿色、不补跑已通过任务、不把 CI 当人类或 M1 验收 |

本轮不为文档改动增加镜像实现的测试或任何实际执行 harness；沿用原远端文档／质量／完整 required CI 及 17 Engineering jobs 数值限额。候选源码、实际 CI checkout、日志、必要产物和 owner 接受分别登记。普通 CI 原有合成资格不是本轮新真实研究，不能重跑已提交实际来源结果来补日志。

## AWS、许可与保持的验收门

运行政策为 AWS 闲置时保持 STOPPED；当前合同准备不需要实机，不启动 AWS。未来只有选定具体实机资格后才按需开机，先确认自动停机的正常与异常分支闭环；成功、失败、取消、超时均需取回收尾／ACK 记录并停止。不能重跑旧 AWS24 或已通过 ACK 来补证，也不增加原 AWS24／45。

真实原件、source DTO 及未来 normalized 数据保持 owner-private。公共项目只发布代码、合成夹具、安全计数／哈希和合法获取说明；软件 Apache-2.0 或加密不构成数据再分发授权。本轮不作新条款／费率事实调查，不访问行情或 metadata，不采购、试用、联系供应商或上传新数据。

原研究 5／8／11、SDK32／shared180s、17 jobs 与各自上限、AWS24／45、已结束模型时钟及其失败记录不重置、不退款。旧 v1 FAIL、source-v2 PASS 及所有 CLOSED 证据分别保留。

模型继续 PAUSED／原工作流禁用，M1 DISABLED、M2 unsupported、外部真人0／0 PENDING、独立安全 NOT_PERFORMED、DataReady／产品现货／回放／协议准入 false、ALPHA／HOLD、CURRENT132 不变。本合同通过也不完成 A／B／C，不选择新公开候选、Beta、稳定版或发布产物。
