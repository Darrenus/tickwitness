"""Limits that only show when every single record of the supplied bytes is legal."""

from test_actual_spot_input_grouping import (
    MIB,
    assert_refusal,
    carrier,
    encoded,
    event,
    line,
    padded,
    row,
)


def test_legal_events_with_one_byte_above_8mib_are_refused():
    claim, sizes = carrier(), [2 * MIB] * 3 + [MIB, MIB + 1]
    events = [padded(encoded(event(claim, n)), size) for n, size in enumerate(sizes)]
    parents = [encoded(line(claim)), *(encoded(row(claim, n)) for n in range(5))]
    assert sum(map(len, events)) == 8 * MIB + 1
    assert_refusal(b"".join(events), b"".join(parents), "SOURCE_LIMIT")


def test_legal_parents_with_one_byte_above_16mib_are_refused():
    sizes = [2 * MIB] * 7 + [MIB, MIB + 1]
    parents = [padded(encoded(line(carrier(n))), size) for n, size in enumerate(sizes)]
    assert sum(map(len, parents)) == 16 * MIB + 1
    assert_refusal(b"", b"".join(parents), "SOURCE_LIMIT")
