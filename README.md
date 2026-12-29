# TickWitness

[![Documentation](https://github.com/Darrenus/tickwitness/actions/workflows/docs.yml/badge.svg)](https://github.com/Darrenus/tickwitness/actions/workflows/docs.yml)
[![Engineering](https://github.com/Darrenus/tickwitness/actions/workflows/engineering.yml/badge.svg)](https://github.com/Darrenus/tickwitness/actions/workflows/engineering.yml)

**A backtest says that a trading idea makes money. TickWitness checks whether that still holds when you
change an assumption that the data cannot confirm, and keeps evidence that anyone can verify offline.**

中文：回测说「这个策略赚钱」。TickWitness 检查：换掉一个数据无法证实的假设，结论还成立吗？并留下任何人都能离线核验的证据。

## One hidden assumption flips the conclusion

A passive order to buy 2 lots waits in the queue at 100 USD. Three lots at that price are cancelled, then
three lots trade. Public market data does not show whether the cancelled lots stood ahead of the order or
behind it.

| Assumption about the cancelled lots | What happens to the order | Net result | Claim: "it does not lose money" |
| --- | --- | --- | --- |
| They were ahead of it | filled, 2 USD in fees | −2 USD | **false** |
| They were behind it | never filled | 0 USD | **true** |

TickWitness ran both cases on the same frozen data, recalculated the accounts itself and concluded
`NOT_IDENTIFIABLE_WITHIN_MODEL`: these data cannot decide the claim. A backtest shows you only one of the
two rows.

Check that result yourself. The last command takes about a second and needs no trading engine. You need
Linux or macOS and [uv](https://docs.astral.sh/uv/) 0.12.13:

```sh
git clone https://github.com/Darrenus/tickwitness.git
cd tickwitness
uv sync --locked
uv run --locked tickwitness verify-tagged-findings examples/queue-flip/evidence --format markdown
```

[How this example was made](examples/queue-flip/README.md), with the commands to run it again.

## What it does

1. **Freeze.** The claim, the data, the assumptions and the budget get a fixed identity before anything
   runs. Every run uses up one attempt, also when it fails.
2. **Replay.** A pinned engine ([NautilusTrader](https://nautilustrader.io) 1.231.0, optional) replays the
   recorded order book.
3. **Audit.** Fills, fees, cash and positions are recalculated without trusting the engine.
4. **Search.** Within the limits you declared, it tries other message delays or both queue assumptions,
   looks for a case that breaks the claim, and can shorten the data that is needed to show it.
5. **Export.** The result is a folder of hashed files. Verifying it needs neither the engine nor your
   database nor the network, and a changed file is detected. It shows that the result follows from the
   data, not where the data came from.

## What it does not do

- It is not a trading system, connects to no exchange and does not predict profit.
- "No counterexample found" covers only the cases on the frozen list. It is not a proof.
- It replays one kind of input today: EUR/USD order book events with one built-in limit order strategy.
  It does not run your own strategy code. All shipped examples are synthetic.

## Status

Alpha, [maintained by one person with AI assistance](docs/planning/working-agreement.md). The code here is
the unreleased version `0.2.0.dev0`; the preview [v0.1.0a1](docs/releases/0.1.0a1.md) is on GitHub Releases,
not on PyPI. Nobody outside the project has reproduced a result yet, and there has been no independent
security review. Use it only with data and machines that you trust: isolated execution of untrusted code
(M1) and hosting (M2) are not available. Runs with AI models are paused. [Support matrix and
limits](docs/support.md).

## Read on

| If you want to | Start here |
| --- | --- |
| install it and replay the first example | [Quickstart](docs/quickstart.md) (written for `v0.1.0a1`) |
| go from your own events to a verified bundle | [Data import](docs/data-import.md), then the [evidence workflow](docs/evidence-workflow.md) |
| test a claim against message delay or queue position | [Scenarios](docs/scenarios.md) and [queues](docs/queues.md) |
| check a declared spot order or its source records (synthetic only, no replay) | [Spot cash](docs/spot-cash.md), [preflight](docs/spot-preflight.md), [source mapping](docs/spot-source-mapping.md) and [book prefix](docs/spot-prefix-query.md) |
| call it from Python | [Python SDK](docs/python-sdk.md) |
| know the exact rules | [Contracts](docs/contracts) and [decisions](docs/adr) |
| see the design, the plan or older records | [All documents](docs/README.md) |

## Develop

```sh
make sync    # locked environment
make check   # lint, format, types, tests, documents
make build   # source archive and wheel
```

`make check` runs the whole test suite, which takes about 20 minutes on one core. Start with
[CONTRIBUTING](CONTRIBUTING.md) and the [development guide](docs/development.md). Report a vulnerability as
described in [SECURITY](SECURITY.md), not in a public issue.

## License

[Apache-2.0](LICENSE). No third-party market data is included.
