# R2-01b：合成现货预检的有界实现

日期：2026-12-26。执行 [#154](https://github.com/Darrenus/tickwitness/issues/154)。用户已验收 [PR153](https://github.com/Darrenus/tickwitness/pull/153)，本轮选择其后续候选中的 **4h synthetic-only preflight**。父[产品现货合同](../contracts/product-spot-adapter-v1.md)、[机器声明](../../research/contracts/product-spot-adapter-v1.json)和[ADR0074](../adr/0074-versioned-product-spot-boundary.md)保持原件，不在本轮修改或重新解释。

本轮实现一个独立、关闭字段的合成 probe 格式、native-free domain 检查、bytes-in application service 与 `inspect-spot-preflight` 命令。它以调用者声明的合成 atom／group／opaque-control 检验结构和精确单位，为后续真实适配指出拒绝与未知边界。它不是153完整 decoder、product observation manifest 或真实来源 crosswalk；合成标签也不能证明真实来源身份或许可。

具体关闭语言见[新probe规范](../contracts/spot-synthetic-preflight-v1.md)和[新probe机器合同](../../research/contracts/spot-synthetic-preflight-v1.json)。request身份为 `tickwitness.spot-synthetic-preflight.v1`，receipt身份为 `tickwitness.spot-synthetic-preflight-receipt.v1`，schema version均为整数1。request和receipt分别保留两个不同身份：`contract_sha256` 固定绑定父153 profile的精确原件SHA `00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61`；`preflight_contract_sha256` 绑定本次新probe机器合同的精确原件bytes，包括末尾LF。

新机器合同只描述hash字段的规则，不内嵌自身digest，因此不存在自引用。root发布并逐字节读回规范、机器合同及本计划，以核验后的新digest用于实现常量和合成请求。不得将两个hash互换、以重序列化JSON计算新身份或沿用未固定的新规则；实现pin双hash常量，不在运行时读取任何profile文件，也不建立处理真实数据的权限。

## 容量选择

| 容量项 | 本次状态 |
| --- | --- |
| R1 原32h | 已接受工程结果；live七天和业务门仍未完成 |
| R2-01 原16h | 01a合同4h accepted；01b合成预检4h selected；余8h UNCOMMITTED |
| R2-02 原10h | 10h UNCOMMITTED |
| R2-03 原8h | 8h UNCOMMITTED |
| R2 总34h | 4h accepted＋4h selected＋26h UNCOMMITTED |
| 原专项／日常质量 | 198h／90h不增；actual effort UNMEASURED |

本轮4h包含 prospective freeze、实现、必要回归、远端检查、审阅和证据返回，不从90h重复计价。预测不是已测工时或完成保证。原R2-01b候选里更广的真实来源可适配性、完整crosswalk和状态重建仍是未完成范围；本轮合成工具通过不把它们记为Done。

R2-01c／01d的拟4h／4h仍未选择；余8h不构成全部cash、worker、真实bridge或纵向研究可以完成的保证。需要扩大范围时先等量后移未来未选工作，不加198h／90h、不退款已消费的研究槽或R1容量、不削减验收。

## 本轮交付与保留边界

| 本轮交付 | 仍未实现／未选择 |
| --- | --- |
| 新独立synthetic-only request与canonical receipt | source-v2／raw decoder、真实来源身份与完整crosswalk |
| 合成atom、group和opaque-control的关闭字段及声明关系检查 | product observation_id、真实clock、UTC/cutoff查询、状态轨迹 |
| 每个priced atom固定五个精确单位谓词 | NativeInstrument、Money转换、funded CASH、下单、费用结算 |
| 结构合法但单位阻塞／证据未知的明确结果 | DatasetStore写入、worker、Job、protocol／ledger、研究准入 |
| pure domain → application → inspect CLI的薄链路 | stable SDK方法扩展、Agent执行工具、真实DTO新处理 |

父合同中的source6807、8处order-lot residual、99新trade＋1历史seed等是原限定来源的既有事实，不作为本合成probe的预期数据量，也不复制原样本来制造“合成”正例。新夹具必须独立构造、明确合成；不打开已封存DTO／raw来补fixture。

## 先冻结再实现

1. 先发布本计划与新probe的规范、机器合同；由root从已发布commit逐字节读回。新格式与父153的身份、字段、数值谓词、错误／报告状态和限制须一致，读回成功前不实现其语义。
2. 本轮非main分支可先push freeze commit而不开PR；现有push-main／pull_request触发保持不变。冻结读回后再实现并一次开draft PR，避免半成品PR的synchronize取消正在执行的CI。
3. 合同仅选择新synthetic probe，不建立实际来源处理或研究权限；后续真正处理已提交DTO须另冻具体输入、CPU／wall／RAM／FD／文件／清理／回传合同，不能复用已结束的v2准入。
4. 不修改153的四份原件、不变更旧normalized-v1、EUR/USD MARGIN、receive_order_v1、已有账户oracle或报告解释。父profile的34675B大小不能通过增大旧32KiB UnitDeclaration限额伪装兼容；新格式按自己的冻结限额处理。

## 输入、输出与资源界限

本轮表示和算法上限为：输入最多 **256KiB**；JSON嵌套深度最多 **16**；最多各 **256个atom、256个group、256个opaque-control**；findings只保留固定遍历次序的前 **32** 条，完整计数必须先完成；canonical receipt最多 **128KiB**。具体标量的十进制位数、标识符长度、关系约束与关闭字段以新probe合同为准，不借父产品格式的大上限自动扩大。

JSON拒绝重复键、未知顶层或nested字段、bool-as-int、float／非有限值、非法UTF8及越界结构。price／base_quantity／native_amount使用关闭的最简Rational，两个分量为规范ASCII整数字符串、各不超过256bits；JSON元数据整数和UTC的signed-int64字符串按各自规则验证，不将decimal string或float替代Rational。每步算术中间组件限1024bits，不能由Fraction构造器替非法输入静默约分。字段为null或缺失时，不以真假值或默认值补成zero、已知规则或有效时钟。拒绝不能在输入未完整验证前启动任何存储／运行组件。

本工具不构造engine、worker、Budget、ledger或隔离运行，也不打开任何数据商、网络或模型服务。上述表示上限不是未来真实DTO处理、进程资源资格或M1授权。既有远端CI继续使用原job、child和deadline上限；本轮不新增workflow、dispatch或独立测试资源钱包。

## 实现顺序与DDD约束

1. **Pure domain。** 新模块为 `tickwitness.domain.data_evidence.spot_preflight`，保持data-evidence bounded context，负责关闭格式、类型、输入关系、计数、精确整数／有理数运算及typed判断；只依赖stdlib和domain。合成atom→group声明关系通过，仅说明本probe内部声明自洽，不提升为真实来源crosswalk。
2. **五个单位谓词。** 每个priced atom，包括声明为rejected的atom，按固定次序评价 `native_multiplier_once`、`price_tick`、`market_quantity_quantum`、`order_quantity_lot_observation`、`quote_money_quantum`。第一项计算 `(native_amount×10^-8−base_quantity)/10^-8` 并要求差比为0，不使用可能产生0/0的相对误差。其余分别评价 `price/0.5`、`base_quantity/10^-8`、`base_quantity/10^-4`、`price×base_quantity/10^-8` 的精确整数性。评价总数为五乘以priced-atom数，不能因atom声明rejected或findings样本满32条而停止计数。

   `order_quantity_lot_observation` 仅记录下单lot的观察，不因其残差删除市场atom、改变数量或提升／降低来源状态门。半个USDT最小单位必须使 `quote_money_quantum` 阻塞，不能通过float、舍入、改币名或构造native Money让它成功。即使给定合成atom的candidate单位谓词均满足，也不解决父产品表示的普遍partial-fill闭包问题，更不授权实际执行。
3. **Application。** `tickwitness.application.spot_preflight` 中的 `SpotPreflightInspection` constructor只接受request bytes，调用domain一次完成验证并缓存完整canonical receipt，不接受任意report bytes作为可信结果。`.document` 返回缓存内容的深副本；canonical bytes保持不可变，`inspection_id` 为该完整字节的SHA；getter不重新执行domain、读取数据或构造运行组件。结果保留合同要求的精确身份／hash和作用域，不创建DatasetReader、DatasetStore、ProtocolRegistry、Budget或运行器。application只依赖application／domain。
4. **CLI。** `inspect-spot-preflight` 用既有safe_input读取 `--input-root` 下的一个有界 `.json` regular file，保持路径、symlink、FIFO、扩展名和超长读取拒绝；不增store／registry／run／Job选项。仅新command分支在既有try内提前 `sys.stdout.write(canonical_bytes.decode("utf8"))` 并返回0，**不追加LF**、不经通用pretty-printer重编码；`SpotPreflightValidationError` 映射 `invalid_spot_preflight`／exit2。既有其他命令的通用输出和错误约定保持不变。CLI不另写一套语义，不扩 stable SDK五方法。
5. **结果含义。** malformed、类型／来源声明／partition／limit等输入语义非法为整项typed拒绝，exit2且stdout为空；stderr最多2048个UTF8 bytes，只保留稳定code和有界结构字段指针，不转储原值或payload。负／非整数native_amount、非正price、非正trade数量等属于输入错误；book允许的零数量不能误作trade非法零值。格式合法但有单位findings、rejected声明或opaque controls仍为exit0加 `COMPLETED` canonical receipt，所有资格门照旧关闭。数值谓词失败是findings，不改成输入错误；检查完成不等于可运行，CLI成功返回也不授予执行资格。错误码和其余状态字符串仍以新probe合同的精确约定为准。

状态重建、历史真实性、真实source、native conversion、CASH执行、研究准入、M1和发布门始终保持新probe合同中的未知／未实现／关闭值。没有observation_id、clock或cutoff的实现，不能凭最终book有效、合成计数、报告hash或一个整数单位正例推导这些能力。

## 针对语义的远端验收

| 验收层 | 必须证明的行为 |
| --- | --- |
| 关闭格式与上限 | 重复／未知nested键、bool／float／NaN、非法编码、depth16边界、字节／数组／标识／decimal边界明确拒绝 |
| 合成声明关系 | ordinal／partition／control-parent-index的重复、缺项、外来引用或carrier冲突拒绝；重复content hash和合法instrument同row occurrences不去重，row gap不重编号；正例内部计账完整但不冒称真实crosswalk |
| 精确谓词 | priced atom恰五项评价，非priced atom不伪造价格；可表示正例、半USDTunit反例、multiplier只一次、order-lot残差不删除、过长／溢出值有界拒绝 |
| 完整计数与采样 | 先完整遍历再保留前32findings；总数、截断标志、固定次序和canonical bytes可重算，priced_atoms=0时为NO_APPLICABLE_PRICED_ATOMS而不冒称已检验单位，空样本不掩盖未知或阻塞 |
| 不提升能力 | 合法和非法输入均不import native、不创建store／ledger／worker／protocol；状态／历史／真实来源／native／研究门一直未知或关闭 |
| 应用／CLI一致性 | stdout bytes与application canonical bytes逐字节一致且无追加LF；合法但blocked／UNKNOWN仍exit0+COMPLETED，整项输入拒绝exit2且无partial receipt；unsafe input在既有safe_input边界拒绝；不扩SDK |
| 兼容性 | 旧normalized-v1／FX／SDK／worker／预算保持原解释，领域与应用的向内依赖仍通过现有architecture检查 |

测试验证语义反例、边界与副作用，避免镜像实现的断言。所有项目的import、测试、lint、format、build和native检查均在远端执行；本机只作编辑、Git、静态读取与惰性证据hash／归档。

沿用原 **17个Engineering jobs** 和runner／timeout，含六个core、两个native的完整runtime，四个controls、quality、inspection、distribution、preview和汇总。Core30min、native40min、controls15min、preview900s等原上限不变；不把AWS24／45混为CI timeout。模型与数据实际workflow不dispatch，AWS不启动。

合并153后的main自然CI须独立绑定本次三条run的19角色，并排除同SHA旧PR153 A1／A2的38项检查。候选PR自身为21角色，source、actual checkout、tree、job/check suite/app/details URL、日志和产物分别绑定，不能继承main或旧PR绿色。

新代码增加测试后，八个runtime的实际collection为新 **N**，不能沿用7506常量；核对新增测试矩阵和每个完整环境，保留平台skip及真实warning计数。未修改的reference405、focused JUnit221／116、SDK31／32共用180s、受保护源与ACK/no-new-worker仍沿用原约束。必要日志与产物须完成平台SHA／ZIP CRC、四份source／preview payload比对及三份SUMS等既有取证。

如遇hosted容量取消，先等原run全终态并封存真实负结果，再前瞻冻结有范围的恢复；不取消活动run、不全量重跑成功任务、不换架构／加timeout或复制旧绿色。新metadata ID不能代替执行证据，保留的成功项须证明原时间、ALLsteps与runner一致。取证工具错误应修复并读回已有证据，不能为补证重新执行已提交结果。

## 交付完成与后续选择

本轮完成条件是：新probe合同和计划先发布／精确读回；选定的domain、application和CLI实现符合新synthetic格式；语义／边界／副作用回归与全部required CI在远端通过；证据完整返回且可绑定源码；形成draft PR供owner验收。它只完成本轮selected synthetic scope，不完成153的完整产品格式、真实数据案例或R2-01全部工作。

后续真实DTO适配、完整observation_id／crosswalk、clock／cutoff／状态重建、funded CASH、native worker和纵向协议仍需先选择范围和有界资格。额外补证另冻来源版本、输入和容量，不重解释原raw、不重跑旧v2或把旧FAIL改写为PASS，不把已暴露样本制造成confirmation。

AWS idle保持STOPPED；只有未来具体实机资格选定后才按需启动，成功、失败、取消、超时均应完整返回收尾／ACK并自动停止。旧AWS24／45及原研究5／8／11、SDK32/shared180、17jobs与结束模型时钟不重置、不退款。

模型PAUSED，M1DISABLED，M2unsupported，外部真人0／0PENDING，独立安全NOT_PERFORMED，ALPHA/HOLD与CURRENT132保持不变。原生测试的313条Pandas4Warning按实数保留，依赖维护另选范围；本轮不静默过滤或改pin。新probe通过不能开启任何这些门，也不能当作Beta或稳定版发布资格。
