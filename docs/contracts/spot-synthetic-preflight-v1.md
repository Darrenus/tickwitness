# 合成现货 preflight 合同 v1

日期：2026-12-26。执行 [issue154](https://github.com/Darrenus/tickwitness/issues/154)。父合同为已验收 [PR153](https://github.com/Darrenus/tickwitness/pull/153) 的[产品现货适配合同](product-spot-adapter-v1.md)。本轮机器声明：[spot-synthetic-preflight-v1.json](../../research/contracts/spot-synthetic-preflight-v1.json)，当前精确 UTF-8 bytes（含 final LF）SHA256 为 **25d950241ab0cf5129c2a457eb85ffa56ddadee3de97b0bc722fdfb8032605c1**。

先发布并逐字节读回本合同、机器声明和选定计划，再实现代码。父合同 bytes、SHA、原来源 v1 FAIL／v2 PASS 及全部 CLOSED 证据保持不变。此声明定义 R2-01b 的有限合成工程范围，授予零来源转换、真实行情／研究／native／模型准入，不启动 AWS 或新 worker。

## 1. 本轮对象与身份

本 probe 检查 owner 构造的合成 fixture 内部结构，以及五个精确单位谓词。它**不是** `tickwitness.spot-observations.v1` decoder，不生成该格式的 observation、manifest 或 crosswalk，不定义 `observation_id` 算法，也不认证 source event、raw carrier 或 parent disposition 的 hash。

请求 `format_id=tickwitness.spot-synthetic-preflight.v1`，收据 `format_id=tickwitness.spot-synthetic-preflight-receipt.v1`，两者 `schema_version` 均为整数1。每个请求与收据同时绑定：

- `contract_sha256`：父产品合同机器声明的固定 SHA `00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61`。
- `preflight_contract_sha256`：本机器声明的精确 UTF-8 bytes SHA，含 final LF，由本 Markdown、冻结读回和代码常量独立 pin；机器声明本身只写规则，不嵌入自身 digest。实现不读取任何 profile 文件，也不根据 JSON reserialization 计算所谓等价合同。

`source_role` 只能为 `synthetic`。这是调用者声明，不能证明数据真实来源、许可或合成真实性。项目本轮只使用已构造的合成夹具，未授权读取真实 DTO／raw；即使有人把真实字段重新填写进本 probe，它仍不会产生来源或执行资格。

请求 ID 为原始有限请求 bytes 的 SHA256，含其所有 whitespace 和可能的 final LF。收据按固定 canonical JSON 编码后不带 LF；`SpotPreflightInspection.inspection_id` 是这些收据 bytes 的 SHA256 getter，digest 不嵌入收据，避免自引用。

## 2. 有限、关闭的请求

请求只有下列九个字段，全部必填、无默认值、无额外键：`schema_version`、`format_id`、`contract_sha256`、`preflight_contract_sha256`、`source_role`、`case_id`、`atoms`、`groups`、`opaque_controls`。

| 字段 | 精确规则 |
| --- | --- |
| case_id | ASCII `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` |
| atoms | 1..256 个 Atom；ordinal 必须依原数组位置恰为1..N |
| groups | 1..256 个 Group，完整、有序地 partition 全部 atoms |
| opaque_controls | 0..256 个 OpaqueControl；只计未知控制，不恢复状态 |

所有 nested object 也完全关闭。缺失、unknown field、旧格式／版本、错误 hash、bool 冒充 int 或类型变换均拒绝。请求最多256KiB，strict UTF-8，无 BOM，无重复键；JSON float／exponent／NaN／Infinity 由拒绝型 parse_float／parse_constant callbacks 拒绝，不能转成所谓精确等价值。负 JSON integer token（包括 -0）拒绝，其余 token 至多19位，随后继续检查各字段范围。解码后字符串也必须是合法 UTF-8，不能保留 escaped unpaired surrogate。root depth=0，每个 object value／array element 增加1，超过16拒绝。

### Rational 与时间

Rational 只有 `numerator`、`denominator` 两个字符串字段。分子使用 canonical `0|-?[1-9][0-9]*`，分母使用 `[1-9][0-9]*`；拒绝 plus、-0、leading zero、空白和非最简分数。两组件的绝对整数 bit length 均不超过256；先界定 lexical 长度，再转 integer，要求 gcd=1，零必须为0/1。不能让 Fraction 构造器替输入静默约分。

`vendor_utc_ns` 是 canonical signed-int64 decimal string：范围 -9223372036854775808..9223372036854775807，无 plus／-0／leading zero／空白。Atom 必须有值；OpaqueControl 可为 null。此处只验证数值形状和同 carrier 的一致声明，不进行 UTC cutoff 查询、历史知识推算或 clock translation。

### CarrierOrigin

CarrierOrigin 只有六字段：`raw_sha256`、`raw_path`、`byte_offset`、`byte_length`、`line_number`、`line_sha256`。两个 hash 为64位 lowercase hex。`raw_path` 必须是固定逻辑名称 `synthetic-fixture.ndjson`，程序从不打开它。所有 atom／control 共有同一 `raw_sha256`。

offset 为0..signed-int64 max，length 为1..该 max，且 offset+length 不超过该 max；line_number 为1..该 max。字段值只是合成坐标声明，不证明这些 bytes、行或原文件存在。完整六元组为 carrier key；同 offset 的重复引用必须六字段完全相同，不能只凭 line_sha 或 row_index 合并。

Atom stream 中相同 carrier 只能出现一个连续 run，该 run 的 kind、action 和非空 vendor UTC 相同；离开 carrier 后不准再返回。新 carrier 的 offset／line_number 均严格增加。同 carrier 的 book／new_trade／historical_trade_seed row_index 严格增加且唯一；instrument_rule row_index 非递减，允许同 row 多个 occurrence，不能虚构 field identity 来解释它们。

Controls 的 parent_index 严格增加、唯一；相同 carrier 控制保持连续，新 carrier 的 offset／line_number 严格增加。把两个数组的 distinct carrier 合并做约束检查时，byte ranges 不重叠，physical offset 顺序下 line_number 严格增加；可有缺口。该检查不允许重排输入、修补历史或改变 source occurrence 顺序。一个 carrier 的所有非 null vendor UTC 声明相同；null control UTC 保留 UNKNOWN，即使同 carrier 的 atom 有时间也不能填入。不同 carrier 间不要求 UTC 单调，不 sort／clamp。

### Atom

Atom 恰有 `ordinal`、`event_sha256`、`carrier`、`row_index`、`kind`、`action`、`vendor_utc_ns`、`price`、`base_quantity`、`native_amount`。

| kind | action | 数值字段 |
| --- | --- | --- |
| book | partial／insert／update／delete | price>0，base_quantity>=0，native_amount 为>=0的 integral Rational |
| new_trade | insert | price>0，base_quantity>0，native_amount 为>=0的 integral Rational |
| historical_trade_seed | partial | 同上，但始终是 seed，不是新成交 |
| instrument_rule | partial／insert／update／delete | price、base_quantity、native_amount 全部 literal null；不产生单位谓词 |

event_sha256 只检查 lowercase hex 形状。相同 hash 可出现在不同 ordinal；ordinal 标识 occurrence，不能通过内容去重丢弃来源项。row_index 是原 fixture row coordinate，范围0..signed-int64 max，可有缺口；`[1,5]` 不得被改成 `[0,1]` 或因不连续而拒绝。这里没有真实 source-v2 ordinal、native sequence 或 authenticated source identity。

### Group 与 opaque control

Group 恰有 `class`、`source_ordinals`、`rejection_reason`。class 为 book_batch／new_trade／historical_trade_seed／instrument_rule／rejected；非 rejected 的 rejection_reason 必须 null，rejected 必须有 ASCII `[A-Z][A-Z0-9_]{0,63}` tag。它是 fixture mapping 的拒绝分类，不是金融执行反例。

逐组串联 source_ordinals 必须恰好等于 `[1,2,...,N]`。不允许缺项、重叠、重复、置换或未检查尾部。每组只能属于同 carrier、kind 和 action。一个 book carrier/action 的所有 atoms 必须作为一个 book_batch 或一个 rejected 组，不能拆成若干部分、逐 row clear 或把一半采用一半拒绝。每个非 book 组（包括 rejected 非 book occurrence）恰含一个 atom，采用的 class 等于该 kind。

OpaqueControl 恰有 `parent_index`、`carrier`、`vendor_utc_ns`。parent_index 是0..signed-int64 max 的合成父坐标，不是已认证的真实 dispositions ordinal。所有控制的 state effect 都是 UNKNOWN；它们不增加 atom／proposed record 数，不根据相邻时间、最终 book、kind 名或计数重建状态。

proposed_records 仅为非 rejected group 数，可能小于 source atom 数；不是已生成的产品记录数。显式 rejected atoms 仍完整计账，并继续接受全部适用单位检查。任意 malformed／provenance／partition／limit 错误拒绝整个请求，不能返回部分通过收据。

## 3. 五个精确谓词

对所有 book／new_trade／historical_trade_seed atoms 按 ordinal 顺序执行下面五项，含 explicit rejected atoms。instrument_rule 三数值字段全 null，无适用谓词。所有计算使用 exact signed integer rational；各乘法、cross-product、加减的中间分子／分母都限1024bits，超限整个请求拒绝。组件在每次 rational 运算后约分；不使用 float、四舍五入、dust drop、数据过滤或 native Money。

| predicate | exact ratio | 满足条件 | 不满足的 finding |
| --- | --- | --- | --- |
| native_multiplier_once | `(native_amount*10^-8-base_quantity)/10^-8` | 恰为0 | NATIVE_MULTIPLIER_MISMATCH |
| price_tick | `price/(1/2)` | denominator=1 | PRICE_TICK_REMAINDER |
| market_quantity_quantum | `base_quantity/10^-8` | denominator=1 | MARKET_QUANTUM_REMAINDER |
| order_quantity_lot_observation | `base_quantity/10^-4` | denominator=1 | ORDER_LOT_REMAINDER_OBSERVATION |
| quote_money_quantum | `price*base_quantity/10^-8` | denominator=1 | QUOTE_QUANTUM_REMAINDER |

第一项是 signed difference，以 market quantum 为单位，避免零数量时0/0；它验证 native multiplier 只作用一次，不把已经是 BTC 的 base_quantity 再缩放。第四项仅为订单 grid 观察；不能用它拒绝或删除市场流动性。第五项只是候选 USDT8 表示能力，不是历史结算精度事实。

前三项 classification 为 UNIT_CONFORMANCE，第四项为 ORDER_GRID_OBSERVATION_ONLY，第五项为 CANDIDATE_MONEY_REPRESENTATION。一个输入可以同时有多个 finding；顺序始终为 atom ordinal 后接表中固定顺序，不能后采样或重排。

合成见证 price=1/2、base_quantity=1/100000000、native_amount=1：前三谓词满足；order lot ratio=1/10000，quote money ratio=1/2，留下两个 finding。数据保持原样，检查完成，所有执行门仍关闭。native_amount=base_quantity=0 的 book atom 则让第一比值恰为0，不制造0/0；trade 的零数量属于非法 schema 输入。

## 4. 完整、不可执行的收据

收据精确字段与 nested shapes 以机器声明的 receipt_closed_fields、receipt_models 和 fixed_gates 为准，全部必填、无额外键、无 float。字段是 schema_version、format_id、status、两个 contract SHA、request_sha256、source_role、case_id、scope、counts、partition_status、unit_inspection、gates。

顶层 status=COMPLETED，只表示本次有限检查完成。partition_status 在 rejected_atoms=0 时为 COMPLETE_MAPPING，否则 COMPLETE_ACCOUNTING_WITH_REJECTIONS；两者都不是产品 import 资格。counts 分开报告 atoms、priced_atoms、groups、opaque_controls、unique_carriers、accounted_atoms、rejected_atoms、proposed_records，以及精确四种 atom／五种 group 分类计数。

unit_inspection 记录全部 `5*priced_atoms` 检查，五种 predicate_failure_counts 之和等于 findings_total。若 priced_atoms=0，status=NO_APPLICABLE_PRICED_ATOMS；否则依总数为 NO_FINDINGS 或 FINDINGS_PRESENT。保留原遍历顺序的首32个 Finding，sample length=min(total,32)，truncated 恰为 total>32；不能让 rejected tail、样本截断或空集合假装完整单位资格。Finding 的 ordinal、predicate、reason、classification 必须匹配；ratio numerator／denominator 以 canonical reduced signed rational 字符串返回，组件最多1024bits。

gates 是机器声明 fixed_gates 的精确键、值和类型，不能由调用者设置或因所有谓词满足而改变：来源完整性／许可 NOT_CHECKED，状态／UTC 与历史执行 NOT_EVALUABLE，native roundtrip NOT_PERFORMED，假设／研究 NOT_ADMITTED；executable、DataReady、product spot、store、worker、native、cutoff、clock translation、budget reset 均 false；M1 DISABLED、M2 unsupported、model PAUSED、external human PENDING、ALPHA/HOLD。

检查一个合法 fixture，即使包含拒绝映射、opaque controls 或单位 finding，仍返回完整收据与 exit0。输入非法则整个请求 typed refusal，stdout 空、exit2。输出超过128KiB必须在任何 stdout write 前失败，不能先写 header／部分 finding。收据 canonical JSON 使用 UTF-8、sort_keys、compact separators、ensure_ascii=False、allow_nan=False，不带 final LF。

## 5. API 与 CLI

- 域：`tickwitness.domain.data_evidence.spot_preflight.inspect_spot_fixture(request: bytes) -> Row`，以及稳定 typed `SpotPreflightValidationError`。错误有固定 code 与经过限制的 structural field pointer／message，不回显原始数值或 payload。常量为 MAX_REQUEST_BYTES=262144、MAX_RESULT_BYTES=131072。
- 应用：`tickwitness.application.spot_preflight.inspect_spot_preflight(request: bytes) -> SpotPreflightInspection`。inspection 仅接收 request bytes，constructor 调用域一次并 cache 完整 canonical receipt bytes；不能通过 arbitrary report bytes／Row／额外 cache 参数注入 counts 或资格。canonical_bytes 不可变，document 每次返回新深拷贝，inspection_id getter 对 canonical_bytes 求 SHA。
- CLI：`inspect-spot-preflight <fixture.json> --input-root PATH`。必需 owner 授权 input root，沿用现有 safe_input 的 bounded regular-file／beneath-root 检查，只读这个有限 fixture。不得打开逻辑 raw_path、profile、实际 dataset／DTO／raw、URL 或外部证据。
- 成功 stdout 是恰好完整 canonical bytes，不加 LF；无 output file／store／cache／directory 创建。domain／safe-input payload-check refusal 沿用现有 `_error` JSON stderr 行为和 exit2，整条 sanitized refusal stderr 最多2048 UTF-8 bytes。该限制仅适用于这类 payload 检查拒绝；既有 argparse parsing／help／usage 格式在此限制之外，保留旧行为，不修改通用 `_error` 或其他旧 CLI 路由。
- 不新增 stable SDK 方法或 MCP tool，不注册父合同三个未来 inspection／staging command，更不新增 replay endpoint、ledger、Budget 或 worker factory。

## 6. 最小合成例

下例 hash 都只是 fixture 声明，程序不寻找任何逻辑原文件。row_index=5 说明保留原坐标而不重新编号。若机器声明修订，须先重新冻结并更新 preflight_contract_sha256，再接受该新版本；不能只复用 format_id。

```json
{
  "schema_version": 1,
  "format_id": "tickwitness.spot-synthetic-preflight.v1",
  "contract_sha256": "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61",
  "preflight_contract_sha256": "25d950241ab0cf5129c2a457eb85ffa56ddadee3de97b0bc722fdfb8032605c1",
  "source_role": "synthetic",
  "case_id": "half-usdt-quantum",
  "atoms": [
    {
      "ordinal": 1,
      "event_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "carrier": {
        "raw_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "raw_path": "synthetic-fixture.ndjson",
        "byte_offset": 0,
        "byte_length": 100,
        "line_number": 1,
        "line_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
      },
      "row_index": 5,
      "kind": "book",
      "action": "partial",
      "vendor_utc_ns": "0",
      "price": {"numerator": "1", "denominator": "2"},
      "base_quantity": {"numerator": "1", "denominator": "100000000"},
      "native_amount": {"numerator": "1", "denominator": "1"}
    }
  ],
  "groups": [
    {"class": "book_batch", "source_ordinals": [1], "rejection_reason": null}
  ],
  "opaque_controls": []
}
```

预期检查5项，finding2项，order observation 与 quote representation 各1；partition 只有1个 proposed record。source_integrity、历史、native、研究和 DataReady 不因此升级。

## 7. 远端验收与保留范围

必须覆盖闭字段／duplicate／bool／float／BOM／UTF-8／depth／bounds；canonical rational、int64 边界与中间 arithmetic bounds；carrier 冲突／回返／重叠／乱序与 row gap；book split／跨 carrier／尾项错误／partition 重复遗漏；instrument repeated row／全 null；rejected atom 照样五检查；control null UTC／同 carrier 时间冲突；零 book 数量与零 trade 拒绝；multiplier once、order lot 仅观察、USDT1/2 unit；32样本边界与真实总数；case／双 hash／request raw bytes 身份、constructor 防注入、深拷贝与 CLI 无部分输出／无 store 副作用。合法 finding／未知例和非法输入必须区分 exit0／exit2。

不把全256项 stress 或 malformed tail 的部分发现当成完整成功。既有 required CI 的17 jobs和上限不变，全部项目测试远端跑，不为取回证据重跑已成功任务。旧 v1 FAIL、v2 PASS 和 CLOSED 数据不读、不改、不再处理；不购买、试用、取数、联系供应商或调用模型。

本轮选择原 R2-01 16h 中的4h，连同已接受 R2-01a 4h 后余8h UNCOMMITTED；R2总34h中余26h UNCOMMITTED，原198h／90h不增加，actual effort UNMEASURED。该预测包括本轮合同、实现、远端验证及证据回传，不另从质量钱包重复计价。

状态恢复、PIT cutoff 查询、clock translation、真实 DTO reader、源身份／许可认证、产品 observation／manifest／crosswalk、funded CASH／fees／native roundtrip、coordinator／protocol／verifier 和实际研究均 deferred，不承诺完成父合同全部范围。模型继续 PAUSED，M1 DISABLED、M2 unsupported、外部真人 PENDING、独立安全 NOT_PERFORMED、ALPHA/HOLD、CURRENT132 不变。AWS 闲置时停机，本 probe 不需要启动；未来实机范围另冻数值限额并覆盖所有终态自动停机。
