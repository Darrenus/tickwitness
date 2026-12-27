# Derive original synthetic spot observations

This is a local/self-hosted CLI and Python application service. It actually maps original synthetic source rows into observation records, an occurrence crosswalk and a manifest. See the [frozen contract](contracts/synthetic-spot-source-mapping-v1.md) and [selected scope](planning/synthetic-spot-source-mapping-2026-12-27.md).

After installing a qualified wheel with Python3.12–3.14, from a checkout containing the example:

```sh
tickwitness map-synthetic-spot spot-source-mapping.synthetic.json --input-root examples > derivation.json
```

The original [fixture](../examples/spot-source-mapping.synthetic.json) contains six source occurrences, fourteen parent dispositions and seven declared carriers. It deliberately retains repeated book level IDs, a row-index gap, a negative book price, small quantities, an instrument multiplier of zero and recorded duplicate/conflict trade flags. These are observations, not assertions that an order is legal or state is consistent. Source role is a caller declaration; arbitrary real fragments cannot be authenticated as synthetic.

Successful stdout is one canonical JSON object without a final newline. The three fields observations_jsonl, crosswalk_jsonl and manifest_json contain the exact UTF8 artifact strings, including their own line endings. Save these strings directly if you need their manifest hashes; parsing and reserializing them changes their identity. The manifest counts original occurrences separately from aggregated book records and parent-only controls.

```python
import json
from pathlib import Path

from tickwitness.application.spot_source_mapping import derive_synthetic_spot
from tickwitness.domain.data_evidence.spot_source_mapping_verify import (
    verify_synthetic_spot_bundle,
)

request = Path("examples/spot-source-mapping.synthetic.json").read_bytes()
mapping = derive_synthetic_spot(request)
verified = verify_synthetic_spot_bundle(
    request,
    mapping.observations_bytes,
    mapping.crosswalk_bytes,
    mapping.manifest_bytes,
)
print(mapping.mapping_id)
print(verified.manifest_document["outcome"])
assert json.loads(mapping.canonical_bytes)["manifest_json"].encode() == mapping.manifest_bytes
```

The application computes once and returns immutable bytes; document getters return detached views. The independent reader requires the original request plus all three artifact byte strings. It verifies source correspondence even when an edited payload has freshly recalculated content hashes. Three outputs alone can establish only internal consistency, not correspondence to original input.

Malformed schema, unknown fields, source ordering, missing parent joins, unsafe paths and hard caps refuse with exit2 and empty stdout. Diagnostics retain only safe codes and field pointers. A valid source whose calendar/precision cannot be represented rejects the entire carrier, accounts for every rejected occurrence and continues later carriers. Its explicit outcome is COMPLETE_ACCOUNTED_WITH_REJECTIONS, with CLI exit0 because accounting completed. This must never be interpreted as an executable or actual-data PASS. If every source carrier rejects and no independent control is retained, observations_jsonl can be empty.

Input is a single relative.json file under an explicitly trusted root, read through the existing no-follow regular-file boundary. Request256KiB, embedded streams192KiB, atoms256, dispositions1024, carriers256 and JSON depth16 are fixed; the three artifacts share1MiB, while escaped outer transport has its own2MiB+4096-byte cap. There is no URL/source path, real-data flag or environment override. Embedded source schemas are synthetic-only and cannot be silently submitted to the actual product adapter.

Remote regression includes six payload variants, exact original-LF hashes, complete carrier joins, atomic rejection and recalculated-hash tampering. The [installed-wheel check](../scripts/smoke_spot_mapping.py) freezes four derivations and four independent readers within one shared60-second deadline, retains every request/stdout/stderr/artifact and imports the package outside source. Existing workflow/job limits and SDK budgets are unchanged.

State reconstruction, PIT cutoff queries, actual source/rights qualification, native CASH, worker/protocol execution, research and the Agent remain separate dependencies. ModelPAUSED, M1DISABLED, external humanPENDING, DataReady=false and ALPHA/HOLD/CURRENT132 remain in every manifest. This scope does not start AWS or reset any original budget.
