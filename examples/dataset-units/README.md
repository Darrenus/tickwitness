# Exact units of sealed data

The source is three original synthetic BTC-USDT messages, not exchange data. Prices are integer ticks of0.005 quote/base, quantities integer lots of0.0001base; base/quote unit declarations are arithmetic assumptions. The application verifies the existing sealed dataset closure and reports exact quantity and notional representation. No metadata permission, clock calibration, order filter, funds, fees, native conversion or replay is qualified.

With TickWitness installed from this candidate, run from the candidate source/sdist (the example is shipped there):

```sh
python examples/inspect_dataset_units.py --work-dir /tmp/tickwitness-new-unit-example
```

Choose a NEW work directory with an existing parent. Reusing any existing directory refuses before fixture/store writes. The example imports only its original synthetic fixture into a new store, invokes the actual installed CLI twice, saves the two stdout receipts there and verifies protected fixture/CAS/manifest bytes are unchanged. The second declaration deliberately changes base_unit to0.001:five positive quantities cannot be represented, while the zero deletion remains exactlyzero. All6amountitems/12scalarchecks are accounted for. An integration test automatically runs this shipped example in remote CI and blocks native/process/network activity for this path.

For an existing accepted dataset, use the read-only command directly:

```sh
tickwitness inspect-dataset-units DATASET_ID units.json --input-root ./declarations --store ./data
```

Exit0 means the inspection completed; inspect status=representable ornot_representable and fullfinding_count. Malformed input exits2 with invalid_unit_inspection; existing store/safe-file errors retain their codes. The first64problems are sampled with a truncation flag, every item within fixedlimits is still checked/countable. Do not treat representable as sourceGO, financial permission, an order lot rule, account admission or native/replay support.

See the [frozen contract](../../docs/contracts/dataset-unit-inspection-v1.md). The path is an explicit trusted-owner inspection and is not an Agent/confirmation tool grant. Existing budgets, SDK and EUR/USD replay retain their contracts; M1disabled, modelpaused, external-humanPENDING.
