# 检查一个合成现货 fixture

`inspect-spot-preflight` 检查合成请求的声明关系和五个精确单位谓词。它不读取真实source DTO／raw，不生成产品observation／crosswalk，也不执行订单、CASH、native或研究。来源完整性／许可不在本工具中认证，所有执行门保持关闭。

从已安装本候选版本的环境，在源码包目录下运行：

```sh
tickwitness inspect-spot-preflight spot-preflight.synthetic.json --input-root examples
```

Python调用使用同一个应用服务：

```python
from pathlib import Path
from tickwitness.application.spot_preflight import inspect_spot_preflight

request = Path("examples/spot-preflight.synthetic.json").read_bytes()
inspection = inspect_spot_preflight(request)
receipt = inspection.document
receipt_id = inspection.inspection_id
```

Python示例只适用于调用者明确拥有并选择的合成请求。CLI对路径还执行safe_input的beneath-root、regular-file和字节上限检查，拒绝symlink、FIFO、路径穿越及超限文件。逻辑carrier.raw_path不会被打开。

该原创fixture使用假的carrier／event hash、row_index7和时间字符串42，这些只是合成声明，不是实际行情。检查五项，保留两条finding：

| 谓词 | 精确比值 | 结果 |
| --- | --- | --- |
| native_multiplier_once | 0 | 满足 |
| price_tick | 1 | 满足 |
| market_quantity_quantum | 1 | 满足 |
| order_quantity_lot_observation | 1／10000 | 订单lot观察 |
| quote_money_quantum | 1／2 | 候选USDT8表示不足 |

检查成功返回exit0和status=COMPLETED；这包括有finding、rejected组或opaque-control的合法请求。它表示检查完成，不表示市场数据错误、执行可用或历史真实性已知。order-lot残差不删除市场观察。格式、类型、身份、partition或上限错误拒绝整个请求，exit2、stdout为空，stderr返回有界脱敏JSON错误。

成功stdout恰好为完整canonical JSON bytes，**不追加LF**。如将其存入文件，请直接保留这些字节；inspection_id为该完整内容的SHA256，不嵌在收据里。请求原始空白和LF计入request_sha256，不能通过重新序列化请求替代其原始字节身份。

`SpotPreflightInspection` 只接受request bytes。它验证一次并缓存canonical收据，document每次返回深副本；修改副本不改变原收据。任意report／cache参数不能注入可信结果。此应用服务不增加stable SDK或MCP方法。

限制为输入256KiB、JSON depth16、最多各256个atom／group／opaque-control、finding样本32条、receipt128KiB。所有适用谓词完整计数后再截断finding样本；JSON float、重复／未知字段和bool-as-int拒绝。具体Rational、carrier、partition及状态约定见[规范合同](contracts/spot-synthetic-preflight-v1.md)与[机器合同](../research/contracts/spot-synthetic-preflight-v1.json)。

请求同时pin父产品合同与本probe机器合同两个不同SHA，不能交换或沿用未固定的新规则；运行时不读取profile文件。新probe通过也不完成父合同的真实数据适配或普遍partial-fill金额闭包。

本轮项目验证在远端执行。仓库的安装检查会单独记录是否实际构建wheel、无索引／无依赖安装到临时venv，并从源码目录外以Python隔离模式运行此命令；只有实际测试通过才可声称安装链路通过。该检查不是新的SDK／研究资格或M1证明。

AWS闲置停机，模型PAUSED、M1DISABLED、M2unsupported、真人复验PENDING、ALPHA/HOLD保持。实际DTO、clock／cutoff、funded CASH／native及研究资格需后续独立选择。
