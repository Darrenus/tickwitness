# Exact decimal-grid walkthrough

These original synthetic numeric samples check exact representation under a
caller declaration. They are not exchange messages, licensed market samples,
orders or accepted normalized datasets. This command does not verify source
metadata, currency settlement, order filters, funds, fees or replay suitability.

With price increment 0.005 and quantity increment 0.0001, the positive sample
99.995 / 0.0003 gives exactly 19999 ticks / 3 lots. The second sample gives
20000 ticks / 0 lots; zero quantity is only a numeric result.

The negative file retains all four scalar results. Its first price and quantity
are off-grid with exact ratios 99999/5 and 7/2. Its second price is exactly
1844674407370955161600 ticks, exceeding signed INT64, while zero quantity is
still representable. The result has three findings and no rounded substitute.

From a checkout with TickWitness installed in the chosen Python environment:

    tickwitness inspect-decimal-grid units.json positive.json --input-root examples/decimal-grid
    tickwitness inspect-decimal-grid units.json negative.json --input-root examples/decimal-grid

Both commands exit zero when inspection completes. Inspect the receipt status
and finding_count; exit zero is not an admission to replay. Malformed input
refuses the whole request with exit 2 and no receipt on stdout.

Run the installed-entry walkthrough with a directory that does not yet exist:

    python examples/inspect_decimal_grid.py --work-dir /tmp/my-new-grid-example

It refuses an existing work directory before writing. It copies the three input
fixtures into its new directory, runs two fixed-argv installed CLI subprocesses
with a 30-second timeout each, saves their original stdout receipts as
positive.json.receipt.json and negative.json.receipt.json, and verifies all
three source fixtures and all three copied inputs remain byte-identical.
The command itself has no process, network, native or store authority; the
walkthrough subprocesses only invoke the installed CLI. No dataset is created.

The complete 1..128 sample results are retained. Raw input SHA256 refers to the
actual file bytes; samples_id refers to canonical JSON with decoded decimal
literals and significant array order. Equivalent JSON whitespace does not
change samples_id, while 1 and 1.0 remain different decimal literals.

[Observed remote result](../../docs/planning/r1-03b-decimal-grid-result-2026-12-16.md) records the actual221-test core qualification and links original stdout receipts. Final PR qualification and owner acceptance are separate.
