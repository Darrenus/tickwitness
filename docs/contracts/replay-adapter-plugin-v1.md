# Replay adapter plugin contract v1

冻结日期：2026-12-15，Asia/Singapore。属于[S17-01原12h范围](../planning/s17-adapter-contracts-2026-12-15.md)／[#49](https://github.com/Darrenus/tickwitness/issues/49)。本合同先发布并精确读回，再实现。它是可信本地插件的Python契约，不是代码签名、安全隔离、自动发现或引擎行为认证。

## 1. 边界与固定提供者

保留[ReplayPort／ReplayInput／ReplayResult v1](replay-v1.md)。新增domain模块replay/adapter_contracts.py，application模块replay_plugins.py，公开core模块tickwitness.adapter_contracts。新公开接口不要求pytest、Nautilus或安装元数据查询，不创建文件、网络、进程或预算。

第一个provider为现有NautilusTrader1.231.0，engine_id=nautilus-trader，semantic_id=nautilus_v1_receive_order_single_limit_buy_v1。其descriptor adapter_id=tickwitness.nautilus-replay，adapter_version=1.0.0；contract_version为真int1。Native与Subprocess是同一适配器语义的不同传输，不算两个引擎。descriptor是声明，资格由contract tests与实际native业务oracle另证。

v1只支持五个ReplayCapability枚举：INPUT_EVENT_TRACE、DECISION_TRACE、ORDER_LIFECYCLE、FILL_TRACE、ACCOUNT_LEDGER。CHECKPOINT与EXPLICIT_QUEUE_ALLOCATION是已知但不在本合同范围；不得通过provider自报支持绕过。本次不改变旧EngineCapabilities或queue/tagged的独立契约。

## 2. 不可变描述符、要求与纯协商

公开类型：

- ReplayAdapterDescriptor：adapter_id、adapter_version、engine_id、engine_version、semantic_id五个pin；supported为能力frozenset；contract_version=1。
- ReplayAdapterRequirements：相同五个明确pin；required为能力frozenset；contract_version=1。
- NegotiatedReplayContract：保存通过协商的descriptor与requirements，不接受可变替身或未经核验的构造。
- negotiate_replay_adapter(descriptor, requirements)：只做纯校验并返回不可变NegotiatedReplayContract，无factory、IO或执行。

类型使用frozen/slots；五个pin为有界非空str，最大256字符，拒绝空白边缘、控制字符与非法Unicode，不trim或做大小写／版本范围推断。adapter_version与engine_version分开精确匹配；不做SemVer“兼容”猜测，也不从latest或当前安装包重解释旧运行。contract_version只接受exact int1，bool不能冒充1。

supported／required只接受exact frozenset，成员只接受exact ReplayCapability；raw字符串即便等于StrEnum值也拒绝，未知／混合未知不会走item.value或被丢弃。已知但超出本版范围的能力明确拒绝。需求必须整体为支持子集，没有降级、部分成功或换引擎回退。缺失／未知Python构造参数明确报错，不静默保存新语义字段。

ReplayAdapterContractError继承ReplayValidationError并带稳定code：invalid_descriptor、invalid_requirements、unknown_capability、unsupported_contract、unsupported_capability、adapter_mismatch、engine_mismatch、provider_mismatch、invalid_result。标量／容器错误归对应invalid；raw或非本枚举成员归unknown_capability；已知不支持归unsupported_capability。版本/adapter两个pin不符归adapter_mismatch，engine三元组不符归engine_mismatch。CLI显式输出code、exit2，不把契约拒绝写成engine执行失败。

## 3. 受信任的惰性执行包装

application定义独立DescribedReplayPort（descriptor属性及旧run签名），不增加旧ReplayPort的必需成员。ContractReplayAdapter(contract, engine_factory)仍实现run(ReplayInput)->ReplayResult：

1. 构造时核验协商合同与factory可调用，不调用factory。无效协商不得触及metadata.version、native import、Popen、数据或输出。
2. run先preflight_replay，输入不合格不调用factory。
3. 调用显式受信任factory一次；实际provider descriptor须是已验证类型且与协商descriptor逐字段相同，不符在provider.run之前拒绝。
4. 调用provider.run一次。该边界不缓存结果、不隐藏重试、不补费用或执行预算；factory/run真实异常保持既有异常语义，不被改造成成功结果。
5. 只从返回值的不可变canonical_bytes重新load_replay_result，不信任自报.document或类型注解。核对原dataset_id、data_sha256、spec_id，完整engine id/version/semantic；completeness.input_records与实际输入数量一致，input_trace须为真实输入事件引用的已处理有序前缀。
6. 返回已核验的ReplayResult，其canonical bytes必须与provider给出的合法字节相同，不回填plugin版本、改environment、补trace或强制completed。原incomplete／failed若结构及身份合法仍保持其实际状态。

CLI只在replay-dataset资格composition接入固定五能力要求，保留既有Subprocess配置验证早于dataset IO的顺序。可先构造仅验证配置的supervisor，再将显式factory传给wrapper；这不授权native加载或执行。CLI不接受任意plugin/module/path或第三方代码。研究experiments/scenarios/search/reduction以及Bounded路径保持原行为和槽位／deadline收费语义，不将新的协商失败插入已reserve流程。

## 4. 公开契约套件与实际资格

公开verify_replay_adapter_result(contract, replay_input, result)执行上述纯结果核验，返回等字节的已加载ReplayResult；不自己运行provider、读fixture、导入pytest/native或声称完整支持。其Python API由tickwitness.adapter_contracts导出，结合公开sdist中的测试与既有examples复用；本故事不提前交付S17-02完整开发指南。

远端suite至少验证：

- known／unknown／混合能力、raw StrEnum等值字符串、mutable容器、bool版本、未知版本和每个pin错配；拒绝阶段清楚。factory、依赖查询、native及Popen的零执行trap证明准入拒绝，无额外真实replay。
- 接受后factory/run各一次，保留原不可变input；provider声明错配为factory1/run0。以结构合法但身份错误的结果逐一测试六个input／engine绑定，不能靠损坏JSON假装验证绑定。
- 旧11941B evidence-result fixture、其真实输入/spec、canonical bytes保持；不统一旧环境包名，不加新字段，不升级旧loader限制词表。有效EOF incomplete保留；真实输入前缀／数量错配拒绝。
- 第一适配器真实native tests保留两partial、同刻cancel、fee/account、pending回报与EOF等业务oracle；仅将既有调用接入wrapper，保留原native调用次数。core缺native时按原skip，不用fixture宣称native通过。

旧reader/comparator/evaluator解释由结果自身固定engine／semantic和环境决定，不通过当前plugin版本重解释旧报告。descriptor与suite是运行边界契约，不是盈利、真实成交或密码学执行证明。

## 5. 不变项

不改SDK、ReplaySpec／ReplayResult schema、worker IPC、冻结研究协议、确认集准入、数据资产和原历史；不自动发现／下载／安装插件，不新增listener、provider网络、registry、迁移、第二engine或托管隔离。原17 jobs/caps、SDK32／SAME180s及研究共同预算不重置或扩张，项目执行仅远端CPU。M1关闭、M2不支持；真实模型仍暂停且原FAIL不改，外部真人PENDING、安全NOT_PERFORMED、ALPHA-HOLD。通过本合同不开放beta/release或晋升CURRENT。
