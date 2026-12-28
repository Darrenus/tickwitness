"""Original timed carrier fixtures, with no reducer-derived expected state."""

import copy
import json
from fractions import Fraction

from spot_mapping_fixtures import disposition, event
from spot_mapping_fixtures import make_request as mapping_request

CONTRACT_SHA256 = "4611ef6a8090dee8dc82bbf6d554b7aee55a1b5961863808d49b49515c027045"


def encode_lines(rows):
    return "".join(
        json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
        for row in rows
    )


def rational(numerator, denominator=1):
    value = Fraction(numerator, denominator)
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def timed(row, receive_ns):
    """The fixture clock is confined to the first UTC second, without inference."""
    assert 0 <= receive_ns < 1_000_000_000
    row["receive_timestamp"] = f"1970-01-01T00:00:00.{receive_ns:09d}Z"
    row["receive_timestamp_ns"] = str(receive_ns)
    return row


def book_event(action, line, level_id, side="Buy", price="100", size=10000, row=0, receive_ns=None):
    value = event("book", action, line=line, row=row, size=size, price=price)
    value.update(native_id=str(level_id), side=side)
    return timed(value, line * 100 if receive_ns is None else receive_ns)


def instrument_event(line, action="update", receive_ns=None, observed_fields=None):
    value = event("instrument_delete" if action == "delete" else "instrument", action, line=line)
    if action != "delete":
        value["observed_fields"] = copy.deepcopy(
            {
                "symbol": "XBT_USDT",
                "tickSize": "0.5",
                "lotSize": "10000",
                "minOrderQty": None,
            }
            if observed_fields is None
            else observed_fields
        )
    return timed(value, line * 100 if receive_ns is None else receive_ns)


def clean_rows():
    return [
        book_event("partial", 1, 1),
        book_event("partial", 1, 2, side="Sell", price="101", size=20000, row=1),
        book_event("insert", 2, 3, price="98"),
        book_event("update", 3, 1, price="99", size=15000),
        book_event("delete", 4, 2, side="Sell", price="101", size=12345),
        instrument_event(5),
        instrument_event(6, "delete"),
    ]


def parents_for(events):
    """Explicit applied rows, grouped in already-declared source order."""
    rows = []
    previous_line = None
    for value in events:
        line = value["origin"]["line_number"]
        if line != previous_line:
            rows.append(disposition(line=line))
            previous_line = line
        rows.append(disposition("row", "applied", line=line, row=value["origin"]["row_index"]))
    return rows


def make_request(*, events=None, parents=None, case_id="prefix_original"):
    selected = clean_rows() if events is None else copy.deepcopy(events)
    return mapping_request(
        events=selected,
        parents=parents_for(selected) if parents is None else copy.deepcopy(parents),
        case_id=case_id,
    )


def encode_request(document=None):
    return json.dumps(
        make_request() if document is None else document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")
