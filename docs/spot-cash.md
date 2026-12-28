# Inspect an original synthetic cash lifecycle

`inspect-spot-cash` explains exact funding, reservations, fills, fees and releases for one
declared BTC/USDT LIMIT/GTC order. It computes a finite accounting transcript. It does
not submit orders, match market data, call a native engine, create a research ledger
or establish historical execution eligibility.

The [closed contract](contracts/synthetic-spot-cash-lifecycle-v1.md) and
[machine profile](../research/contracts/synthetic-spot-cash-lifecycle-v1.json) define
the exact format. The [example](../examples/spot-cash.synthetic.json) is original
synthetic material; its `source_role` is a declaration, not provenance authentication.

## Run the example

With the package installed and the example under a chosen input directory:

```sh
python -m tickwitness inspect-spot-cash spot-cash.synthetic.json --input-root examples
```

The fixture argument must be a relative lowercase `.json` path under `--input-root`.
The safe reader rejects traversal, symlinks, nonregular files and oversized input.
No store, registry, run or output option is added. Successful stdout is the complete
canonical receipt, without a trailing newline; shell redirection is optional.

The example declares initial BTC0 and USDT1.01, a BUY for0.01BTC at a limit of100,
maker fee1/200 and taker fee1/100. These are model inputs, not a venue fee claim.
BTC and USDT use atoms of10^-8; prices and rates are reduced rational objects.

| Action | Declared accounting result |
| --- | --- |
| Reserve | Lock USDT1.01: principal1 plus maximum fee0.01. |
| Maker fill0.005BTC at99 | Gross USDT0.495, fee0.002475, remaining maximum-fee lock0.505, immediate excess release0.007525. |
| Same fill ID and payload | Explicit no-op; balances and cumulative fees stay unchanged. |
| Cancel | Release the remaining USDT0.505; preserve the unfilled0.005BTC quantity. |
| Repeat cancel | Explicit terminal-cancel no-op; no second release. |
| EOF | Preserve the cancelled state and remaining quantity; no implied fill or liquidation. |

Final declared balances are BTC500000atoms (0.005BTC) and USDT51252500atoms
(0.512525USDT), with zero locked funds. The status is `CANCELLED`, not `FILLED`.
This is a cash-conservation example, not realized profit or native execution evidence.

## Read the receipt

`initial_state` and `last_committed_state` show each asset's free, locked and total
units, plus cumulative gross credits, gross debits and fees. Every examined event
has `before` and `after` states and its applicable exact monetary legs. BUY reserve
and remaining reserve expose principal and maximum-fee legs separately. Non-applicable
legs are `null`; an applicable zero is the string `"0"`.

For BTC and USDT separately:

```text
free + locked = total
initial + credits - debits - fees = total
```

The reducer rejects a non-integral money leg before mutation. For example, a fill
of one BTC atom at0.5USDT/BTC requires half a USDT atom. It cannot be rounded into
this model. Integrality of a combined reservation also cannot hide non-integral
principal and fee components.

`completion` describes how much of the declared transcript was evaluated:

| Result | Meaning and CLI exit |
| --- | --- |
| `COMPLETE` / `CONSISTENT` | All actions, including the final EOF, were accepted under the declared accounting model; exit0. |
| `STOPPED_PREFIX` / `REFUSED` | A known funding, grid, limit, precision or lifecycle violation stopped the first failing action atomically; exit0. |
| `STOPPED_PREFIX` / `NOT_EVALUABLE` | Required policy or fill liquidity is explicitly unknown; exit0. |
| `STOPPED_PREFIX` / `UNSUPPORTED` | The declared fee asset or rebate is outside this model; exit0. |
| `invalid_spot_cash` | The complete input is malformed or a parse/output bound failed; exit2 with empty stdout and a bounded error on stderr. |
| `unsafe_input` | The existing safe reader refused the path or payload size; exit2 with empty stdout and a bounded error on stderr. |

A financial failure retains `last_committed_state`, an explicit failure event and
the `unexamined` tail count. The failed event changes no balance, fee or remembered
fill ID. Its unexamined EOF must not be treated as an applied cancellation.
Structural validation covers the entire request first: a malformed later event,
duplicate JSON field or event after EOF rejects the whole inspection, even if an
earlier financial event would have stopped.

Unknown maker/taker rates, fee asset, min-notional or liquidity use the permitted
`null` values; they are never silently zero. An explicit synthetic zero min-notional
or fee does not establish historical rules. Only USDT fees are supported. This
independent synthetic algebra accepts bounded nonnegative rates for boundary checks;
SELL rate1 may have exact zero net, while negative net proceeds refuse. It does not
widen any parent product fee qualification.

## Integration and verification

The CLI calls `tickwitness.application.spot_cash.inspect_spot_cash(request_bytes)`.
Its immutable `SpotCashInspection` caches canonical bytes and their SHA256
`inspection_id`; `document` returns a deep copy. Domain parsing and the reducer run
once per inspection. This application integration does not add a method to the
stable five-method SDK or introduce an execution endpoint.

Project validation runs remotely. Focused CLI/application/domain tests cover the
format, atomic prefix, financial boundaries and absence of store/native/process/network
authority. `scripts/smoke_spot_cash.py --python PATH --work-dir ROOT` exercises four
original synthetic cases through the installed wheel's isolated CLI from outside
the source directory. It uses one shared60s deadline, never retries children, and
saves each input, exact stdout/stderr and a checked `return.json` in a fresh output
directory. It is invoked in the existing distribution job; no extra job or budget
is created. CI artifact families `spot-cash-contracts-*` and `spot-cash-wheel-*`
provide source-bound evidence when the corresponding jobs actually complete.
The presence of this guide or a static script is not a claim that those runs passed.

Every receipt keeps native roundtrip `NOT_PERFORMED`, historical execution
`NOT_EVALUABLE`, hypothetical execution and research `NOT_ADMITTED`, cash product
`NOT_QUALIFIED`, and DataReady/product-spot readiness false. Models remain paused,
M1 disabled and external human review pending. This slice needs no AWS or GPU.
