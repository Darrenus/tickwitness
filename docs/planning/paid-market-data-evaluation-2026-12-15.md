# 付费行情：先确认许可与数据形态，再订阅

核查日期：2026-12-15，Asia/Singapore。用户已选择“愿意评估许可明确的付费数据”。当前状态 EVALUATION_ONLY：未注册／购买／联系供应商、未取得新许可、未调用行情接口或下载样本。本评估属于原R1-01的来源调查，不增加6h／32h／198h预算，也不改变[冻结探针](../contracts/r1-01-spot-feasibility-v1.md)的零行情访问限制。

建议优先核实 **Tardis Professional／Spot 的单月授权与数据形态**。理由是本案例需要原始更新、采集者时间与instrument metadata来解释转换，CSV入门套餐不直接解决这几项来源证据。公开软件可采用“用户自带各自授权数据”的交付方式；对外开放原始复验包需要另行确认许可。数据访问费、AI处理范围和公开分发权分别记录，不能把付款回执当成全部权利。

## 三个候选与已核对费用

下表是公开标价／许可核查，不是供应商给本项目的报价或已取得的授权。美元标价、税费、汇率、优惠、用量及最终订单以结账／签约为准，不替用户订阅。

| 候选 | 官网可核对的费用 | 本项目适配与仍待确认 |
| --- | --- | --- |
| Tardis Spot | Solo $900/月；Professional $1,350/月；Business $3,500/月。Academic $450/月且仅季度／年度计费，需学术资格；不能当成普通月付。见[现货价格表](https://tardis.dev/#pricing) | 优先核实Professional单月：当前方案区分CSV与raw replay／instrument metadata，需锁定BTC-USDT现货及对应venue的实际权限和原始记录。保留完整公共样本不是默认权利。 |
| CoinAPI | Market Data API Startup $79/月，Streamer $249/月，Pro $599/月；原始Flat Files用量／具体数据另核。见[价格](https://www.coinapi.io/products/market-data-api/pricing) | 可以评估低成本内部研究入口，但$79不是完整历史原始L2总价。历史REST仅最多50档快照，不当完整增量源；完整重建应核实Full Limit Order Book／Flat Files的覆盖、计价、bootstrap与交易数据。 |
| Kaiko | 无可核对的通用固定报价，按品种、数据、粒度、历史／实时及用途定制。见[价格与许可](https://www.kaiko.com/about-kaiko/pricing-and-contracts) | 若需要公开一个合法可复制的小型真实复验包，值得就这一明确授权范围单独询价；当前价格／AI／公开数据权均UNKNOWN，不能先称允许。 |

若按当前月付标价、无优惠连续订阅，Tardis Professional Spot预算情景为1个月$1,350、3个月$4,050；Solo为$900／$2,700。季度／年度实际订单可能不同，未获得报价，不先买年付。Academic至少季度付款的简单挂牌情景是$1,350且还须先通过资格；不用未经核实的学生身份降低预算。[价格](https://tardis.dev/#pricing)。当前账单说明列明Solo／Academic为CSV，Pro／Business另含raw replay和instrument metadata；月付初始历史范围为4个月，不能以月付推定取得全部历史。[订阅范围](https://docs.tardis.dev/faq/billing-and-subscriptions)。

## 许可核查

Tardis现行9.1／9.5／9.6列有Customer Users内部研究、AI助手和受约束云处理路径；9.2／9.3限制向外部提供数据／相关平台功能，23对Coinbase另有限制。samples也在该协议内。需要供应商确认本项目具体venue、owner／外部复验者及模型提供商范围；不把一般套餐当成可公开原始数据或可发布数据训练模型的许可。[现行条款](https://docs.tardis.dev/legal/terms-of-service)。

CoinAPI正式Customer Agreement1.2为内部用途授权，2.3仍要求注意第三方源限制。[协议](https://www.coinapi.io/legal)。其[使用政策](https://www.coinapi.io/usage-policy)与[商业使用说明](https://www.coinapi.io/blog/coinapi-data-commercial-use-policy)对对外显示／分发的表述不完全一致；内部AI研究路径与可下载原始订单簿分发不是同一权限。因此本项目的公开报告、证据包及外部复验应取得可引用的具体书面答复，不以营销页补足合同。

Kaiko公开列出[上游交易所协议](https://www.kaiko.com/exchange-agreements)，但本项目仍需在实际订单／许可中写清允许用途，不因其机构数据定位就默认取得任何扩展权。

## 技术采购验收条件

| 必须核实的项目 | 接受条件与拒绝误用 |
| --- | --- |
| 数据种类 | 明确单一venue的BTC-USDT spot、完整L2更新及逐笔／聚合成交身份；不要以perpetual、50档定时快照、K线或聚合指标替代 |
| 原始与规范化 | 给出原始消息、序列／reset规则、snapshot与转换规则；数据商已变换内容需披露，不能称原封不动的交易所原帧 |
| 时钟 | 分开exchange timestamp、vendor接收时间、我方下载／接收时间、分辨率、回填与fallback；vendor接收时间不改名为我方实测网络延迟 |
| 元数据 | 需要数据窗口当时的tick／数量单位／lot／最小名义额及变更来源；latest metadata不能解释旧raw |
| 复验边界 | 原始数据默认私有。公开小包必须有明确grant；否则提供vendor直接获取步骤／版本与hash，由各自有权限者获取，不通过本仓库重分发 |
| AI／云处理 | 明确仅内部研究Agent、外部模型的最少摘要、无训练／无公开权重、远端处理保密要求；供应商与上游限制逐项对应 |
| 持有与费用 | 订阅结束后允许保留／重放哪些文件、访问期限、超量计价／硬止损、取消续费、内部及外部人数分别明确 |

Tardis CSV文档描述message-arrival local_timestamp、绝对档位amount、初始／重连snapshot；部分exchange timestamp可能以local_timestamp回填，预构建快照还可能去掉交叉档位。这些处理必须保留来源说明，不能直接塞进旧严格连续序列v1或当成真实微观路径。[字段与转换](https://docs.tardis.dev/downloadable-csv-files/data-types)。CoinAPI历史REST为有限深度快照；完整重建与时间字段应按对应产品核实。[REST限制](https://www.coinapi.io/products/market-data-api/docs/rest-api/order-book/orderbooks/symbol_id/history/get)、[L2数据形态](https://www.coinapi.io/datasets/crypto-order-book-l2-data)。

## 下一项具体动作

先用[准备好的询价／授权需求说明](data-license-request-2026-12-15.md)确认两种范围：A单owner内部真实案例＋受控Agent；B可公开下载的固定小复验包。优先Tardis Professional Spot单月范围，同时让CoinAPI核实低成本raw-L2覆盖；若B不能授予，再评Kaiko定制小样或采用各用户自带授权数据。

未实际发送询价，没有供应商答复／报价或使用许可。真实数据准入保持NO_GO／UNKNOWN，不因本报告或预算充足而开启采集；合成探针结果单列，M1／模型暂停／真人PENDING及原协议预算不变。
