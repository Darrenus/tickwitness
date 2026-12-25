# One hidden assumption flips the conclusion

A passive order to buy 2 lots at 100 USD rests in the book with 3 lots ahead of it. Then 3 more lots
join the queue behind it, 3 lots are cancelled and 3 lots trade. Public market data shows those totals,
but not whether the cancelled lots stood ahead of the order or behind it.

| Assumption about the 3 cancelled lots | What happens to the order | Net result | Claim: at least 0 USD |
| --- | --- | --- | --- |
| They were ahead of it | 2 lots filled, 2 USD in fees | −2 USD | false |
| They were behind it | never filled, cancelled at the end | 0 USD | true |

Verdict: `NOT_IDENTIFIABLE_WITHIN_MODEL`. The data and the declared model cannot decide the claim.

## Check it

`evidence/` is the complete portable result. This recalculates it from the original events, without a
trading engine, a database or the network:

```sh
uv run --locked tickwitness verify-tagged-findings examples/queue-flip/evidence --format markdown
```

## Make it again

`claim.json` is the shipped `examples/tagged-queue-request.json` with the comparator `ge` in place of
`gt` and its own title and hypothesis. The steps below need the optional engine
(`uv sync --locked --extra nautilus`) and take about ten seconds. New runs get new identities, because
each attempt records its time.

```sh
set -eu
TW="uv run --locked --extra nautilus tickwitness"
W=.local/queue-flip
id() { python3 -c "import json, sys; print(json.load(sys.stdin)['$1'])"; }
IN="--input-root examples"
ST="--store $W/data --registry $W/registry"
DEV=$($TW import-events queue-observations.jsonl $IN --store $W/data --id-only)
CONFIRM=$($TW import-events replay-confirmation.jsonl $IN --store $W/data --id-only)
SOURCE=$($TW freeze-experiment experiment-request.json $IN $ST --development-dataset $DEV --confirmation-dataset $CONFIRM --id-only)
CLAIM=$($TW freeze-tagged-queue $SOURCE queue-flip/claim.json queue-constraint-request.json $IN $ST | id protocol_id)
$TW run-tagged-queue-pair $CLAIM $ST --ledger $W/ledger > $W/pair.json
RUNS=$(python3 -c "import json; print(*(run['run_id'] for run in json.load(open('$W/pair.json'))['runs']))")
PAIR=$($TW export-tagged-queue-pair $RUNS $ST --ledger $W/ledger --output $W/pair | id bundle_id)
REPORT=$($TW freeze-tagged-finding-protocol $CLAIM tagged-finding-request.json $IN --registry $W/registry | id finding_protocol_id)
$TW issue-tagged-findings $REPORT $W/pair --expected-bundle-id $PAIR --registry $W/registry --output $W/evidence
```

The market data is synthetic and written for this repository. The bundle was generated on 2026-12-25 with
these commands; its bundle ID is `278b1651d60633c154ef4c324348fc173159891dd0a8ac17ab2932ab02e64415`.
It says nothing about real markets: the split of the queue is declared by the researcher, not measured,
and the two assumptions listed here are not all possible ones. The rules are in the
[tagged queue contract](../../docs/contracts/tagged-queue-v1.md) and the
[findings contract](../../docs/contracts/tagged-findings-v1.md).
