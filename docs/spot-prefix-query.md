# Query an original synthetic spot prefix

The CLI and Python application service reconstruct a declared level-ID book from complete synthetic carriers. They apply exact partial, insert, update and delete batches, retain the last entire instrument observation, and return a bounded canonical receipt. See the [frozen contract](contracts/synthetic-spot-prefix-query-v1.md) and [selected six-hour scope](planning/synthetic-spot-prefix-query-2026-12-28.md).

After installing a qualified wheel with Python3.12–3.14, use the original synthetic fixture in a checkout:

```sh
tickwitness query-synthetic-spot spot-prefix-query.synthetic.json --input-root examples --carrier-prefix 4 --utc-ceiling-ns 400 > prefix.json
```

`--carrier-prefix` counts complete carriers, including rejected and parent-only carriers. It does not count observation rows. `--utc-ceiling-ns` is an inclusive ceiling on the declared vendor-receive UTC proxy. Both are necessary: an equal-time carrier after the prefix remains excluded, while a known receive time above the ceiling inside the selected prefix refuses the whole query. This does not establish the platform's actual historical point-in-time availability.

```python
from pathlib import Path

from tickwitness.application.spot_prefix_query import query_synthetic_spot

request = Path("examples/spot-prefix-query.synthetic.json").read_bytes()
inspection = query_synthetic_spot(request, carrier_prefix=4, utc_ceiling_ns=400)
core = inspection.projection_document
print(core["projection"]["decision"])
print(core["projection"]["book"])
print(inspection.projection_id)
print(inspection.inspection_id)
```

The application derives the old source mapping once. Its pure core independently verifies the entire original request and three derived artifacts once, then folds selected carriers atomically. Saved report bytes or caller-trusted state cannot replace this path. Accessing document properties returns detached copies and does not derive, verify or replay again. `projection_document` contains the complete core, including projection ID, state and gates; `document` contains the outer receipt as well.

`MODEL_AVAILABLE` means only that the declared synthetic model is READY without sticky uncertainty. `EMPTY` means a verified zero-carrier query. `NOT_EVALUABLE` preserves an uninitialized, invalidated or unknown result; it is not a profitable strategy or successful real-data replay. Complete negative evaluations still exit0 with a receipt. Input, cutoff and safe-path refusals exit2 with empty stdout and sanitized bounded stderr.

Snapshots replace the entire level map. Updates replace full price and quantity under this explicit synthetic convention. Delete requires the current ID, side and exact price, then removes that level; recorded trade quantity is not inferred as a fill. Signed prices, zero quantities, distinct IDs at one price and source row-index gaps remain observable. A batch error applies no partial rows. A later valid snapshot can recover a soft state error. Rejected carriers, unknown/regressing receive time, opaque controls and untimed boundaries create sticky uncertainty: a later snapshot cannot erase it, and both book and instrument observation are then null.

Only the last complete original instrument record is retained, without merging missing fields or looking up future metadata. A separate tombstone says whether that record declared delete; its original payload remains untouched. The inherited closed source schema represents delete as instrument_delete without observed_fields; a valued instrument/delete input is refused, not silently broadened into a new schema. Effective/asof rule history is UNKNOWN. Trades and historical seeds are accounted but never subtracted from book depth or treated as fills.

Each receipt identifies all four complete input byte strings. Its separate core/projection ID commits only the selected complete prefix and the two cutoffs. Appending valid new complete carriers after an unchanged prefix can change the full receipt identity while preserving the projection. Malformed or tampered tails still invalidate the entire bundle, even for prefix0.

Use a single relative.json under an explicitly trusted `--input-root`. Existing no-follow regular-file protection and original source limits remain: request256KiB, embedded streams192KiB, atoms/carriers256, dispositions1024 and exact bounded rationals. Canonical core and whole receipt each have a1MiB limit; stdout has no final newline and is never silently truncated. Only final levels and at most256 carrier summaries are materialized, with at most32 coded findings plus an explicit total/truncation flag.

The [installed-wheel smoke](../scripts/smoke_spot_prefix.py) uses literal expected outcomes outside source, within the existing distribution job. It is an independent test oracle, not an independent state-result verifier. Actual remote qualification belongs to the candidate PR and must include complete logs and artifacts; local source inspection is not a test result.

Actual-source rights/adaptation, native execution, workers/protocols, unseen research windows and the research Agent remain separate work. Source authenticity, native continuity, capture completeness, clock accuracy and actual historical availability are unqualified. ModelPAUSED, M1DISABLED, external humanPENDING, DataReady=false and ALPHA/HOLD/CURRENT132 remain. This command does not acquire network, store, ledger or AWS authority or reset an original protocol budget.
