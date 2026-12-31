"""Independent provided-byte and origin oracles; no real file or mapping authority."""

import builtins
import copy
import io
import json
import pathlib
import socket
import subprocess
from dataclasses import FrozenInstanceError, is_dataclass

import pytest

import tickwitness.domain.data_evidence.actual_spot_input_grouping as grouping_module
import tickwitness.domain.data_evidence.actual_spot_source_mapping as carrier_module
from tickwitness.domain.data_evidence.actual_spot_input_grouping import (
    ActualInputCarrier,
    ActualInputGrouping,
    group_actual_inputs,
)
from tickwitness.domain.data_evidence.actual_spot_source_mapping import (
    ActualCarrierValidationError,
    DtoLine,
)

MIB = 1024 * 1024


def carrier(index=0, **changes):
    """Authored raw-coordinate claims, not hashes computed from nonexistent raw."""
    result = {
        "raw_path": "raw-03.ndjson",
        "raw_sha256": "a" * 64,
        "byte_offset": 17 + index * 29,
        "byte_length": 111,
        "line_number": 3 + index * 7,
        "line_sha256": format(index % 16, "x") * 64,
    }
    result.update(changes)
    return result


def line(claim, status="parsed", **changes):
    result = {
        "schema": "tardis-bitmex-offline-disposition/v2",
        "kind": "line",
        "origin": dict(claim, row_index=None),
        "status": status,
    }
    if status in {"parsed", "control", "unsupported"}:
        result["uninterpreted_fields"] = []
    elif status == "rejected":
        result["reason"] = "authored_refusal"
    result.update(changes)
    return result


def row(claim, index=0, status="applied", **changes):
    result = {
        "schema": "tardis-bitmex-offline-disposition/v2",
        "kind": "row",
        "origin": dict(claim, row_index=index),
        "status": status,
    }
    if status != "unsupported":
        result["uninterpreted_fields"] = []
    result.update(changes)
    return result


def event(claim, index=0, kind="book", action=None, **changes):
    """Literal schema fields; no production parser creates these fixture records."""
    if action is None:
        action = "delete" if kind == "instrument_delete" else "partial"
    result = {
        "schema": "tardis-bitmex-offline-source-event/v2",
        "kind": kind,
        "action": action,
        "symbol": "XBT_USDT",
        "origin": dict(claim, row_index=index),
        "receive_timestamp": "1970-01-01T00:00:00Z",
        "receive_timestamp_ns": "0",
        "clock_basis": "vendor_receive_order",
        "exchange_timestamp": None,
        "exchange_timestamp_ns": None,
        "exchange_transact_time": None,
        "exchange_transact_time_ns": None,
        "exchange_primary_time": None,
        "exchange_primary_time_ns": None,
        "exchange_primary_time_field": None,
    }
    if kind in {"book", "trade"}:
        result.update(
            side="Buy",
            price="5e-1",
            native_size="3",
            quantity_btc={"numerator": "3", "denominator": "100000000"},
            order_lot_ratio={"numerator": "3", "denominator": "10000"},
            order_grid_integral=False,
        )
    if kind == "book":
        result["native_id"] = "19"
    elif kind == "trade":
        result.update(
            trade_id="authored-trade",
            new_trade=action == "insert",
            duplicate_trade_id=False,
            conflicting_trade_id=False,
        )
    elif kind == "instrument":
        result["observed_fields"] = {"symbol": "XBT_USDT"}
    result.update(changes)
    return result


def encoded(document):
    return (
        json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def padded(record, length):
    assert record.endswith(b"\n") and len(record) <= length
    return record[:-1] + b" " * (length - len(record)) + b"\n"


def basic_inputs(*, source=None, parent=None):
    claim = carrier()
    source = [event(claim)] if source is None else source
    parent = [line(claim), row(claim)] if parent is None else parent
    return b"".join(map(encoded, source)), b"".join(map(encoded, parent))


def assert_refusal(events_raw, parents_raw, code):
    with pytest.raises(ActualCarrierValidationError) as caught:
        group_actual_inputs(events_raw, parents_raw)
    assert caught.value.code == code
    assert str(caught.value) == code
    assert caught.value.args == (code,)


def observed_groups(result):
    """Read only output values; all expected positions are authored in each test."""
    return tuple(
        (
            tuple((item.ordinal, item.raw) for item in group.events),
            tuple((item.ordinal, item.raw) for item in group.parents),
        )
        for group in result.carriers
    )


def assert_optional_counts(result, events, parents):
    # The frozen ABI permits derived properties; they cannot disagree if supplied.
    if hasattr(result, "source_event_count"):
        assert result.source_event_count == events
    if hasattr(result, "parent_disposition_count"):
        assert result.parent_disposition_count == parents


def test_empty_provided_values_have_an_empty_immutable_grouping_not_file_completion():
    result = group_actual_inputs(b"", b"")
    assert result.carriers == ()
    assert_optional_counts(result, 0, 0)
    assert is_dataclass(result) and not hasattr(result, "__dict__")
    for name in ("status", "completion", "manifest", "authority", "accepted", "derivation_id"):
        assert not hasattr(result, name)


def test_literal_three_carrier_oracle_retains_gaps_global_ordinals_and_original_bytes():
    first, control, last = carrier(0), carrier(1), carrier(2)
    source_lines = [
        b" \t" + encoded(event(first, 0)).rstrip(b"\n") + b" \t\n",
        encoded(event(first, 2, kind="trade", action="insert")),
        encoded(event(last, 0, kind="instrument_delete")),
    ]
    parent_lines = [
        encoded(line(first)),
        encoded(row(first, 0)),
        encoded(row(first, 1, status="filtered_symbol")),
        encoded(row(first, 2)),
        encoded(line(control, status="control", uninterpreted_fields=["opaque_alpha"])),
        encoded(line(last)),
        encoded(row(last, 0)),
    ]
    events_raw, parents_raw = b"".join(source_lines), b"".join(parent_lines)
    result = group_actual_inputs(events_raw, parents_raw)
    assert observed_groups(result) == (
        (
            ((0, source_lines[0]), (1, source_lines[1])),
            (
                (0, parent_lines[0]),
                (1, parent_lines[1]),
                (2, parent_lines[2]),
                (3, parent_lines[3]),
            ),
        ),
        ((), ((4, parent_lines[4]),)),
        (((2, source_lines[2]),), ((5, parent_lines[5]), (6, parent_lines[6]))),
    )
    assert_optional_counts(result, 3, 7)
    assert events_raw == b"".join(source_lines)
    assert parents_raw == b"".join(parent_lines)
    assert observed_groups(group_actual_inputs(events_raw, parents_raw)) == observed_groups(result)


def test_appending_complete_parent_only_carrier_preserves_every_prefix_line_and_ordinal():
    first, suffix = carrier(0), carrier(1)
    source = encoded(event(first))
    parent_line, parent_row = encoded(line(first)), encoded(row(first))
    suffix_line = encoded(line(suffix, status="unsupported"))
    suffix_row = encoded(row(suffix, status="unsupported"))
    prefix = (((0, source),), ((0, parent_line), (1, parent_row)))
    before = group_actual_inputs(source, parent_line + parent_row)
    after = group_actual_inputs(source, parent_line + parent_row + suffix_line + suffix_row)
    assert observed_groups(before) == (prefix,)
    assert observed_groups(after) == (prefix, ((), ((2, suffix_line), (3, suffix_row))))
    assert_optional_counts(after, 1, 4)


@pytest.mark.parametrize("status", ["parsed", "control", "unsupported", "rejected", "disconnect"])
def test_every_parent_line_kind_can_be_retained_without_a_source_atom(status):
    raw = encoded(line(carrier(), status=status))
    result = group_actual_inputs(b"", raw)
    assert observed_groups(result) == (((), ((0, raw),)),)


def test_all_nonapplied_parent_rows_are_preserved_with_opaque_unknown_reason():
    claim = carrier()
    originals = [
        encoded(line(claim, status="rejected", uninterpreted_fields=["opaque_alpha"])),
        encoded(row(claim, 0, status="filtered_symbol")),
        encoded(row(claim, 1, status="unsupported")),
        encoded(row(claim, 2, status="not_applied_atomic_message")),
        encoded(row(claim, 3, status="authored_unknown_reason")),
    ]
    result = group_actual_inputs(b"", b"".join(originals))
    assert observed_groups(result) == (((), tuple(enumerate(originals))),)


@pytest.mark.parametrize(
    ("kind", "action"),
    [
        ("book", "partial"),
        ("book", "insert"),
        ("book", "update"),
        ("book", "delete"),
        ("trade", "partial"),
        ("trade", "insert"),
        ("instrument", "partial"),
        ("instrument", "insert"),
        ("instrument", "update"),
        ("instrument_delete", "delete"),
    ],
)
def test_all_event_variants_retain_exact_one_to_one_source_and_parent_lines(kind, action):
    claim = carrier()
    event_raw = encoded(event(claim, kind=kind, action=action))
    line_raw, row_raw = encoded(line(claim)), encoded(row(claim))
    result = group_actual_inputs(event_raw, line_raw + row_raw)
    assert observed_groups(result) == (
        (((0, event_raw),), ((0, line_raw), (1, row_raw))),
    )


def test_same_trade_id_and_even_equal_source_payloads_remain_distinct_occurrences():
    claim = carrier()
    first = event(claim, 0, kind="trade", action="insert")
    second = event(claim, 1, kind="trade", action="insert")
    second.update(duplicate_trade_id=True, conflicting_trade_id=True)
    source = [encoded(first), encoded(second)]
    parents = [encoded(line(claim)), encoded(row(claim, 0)), encoded(row(claim, 1))]
    result = group_actual_inputs(b"".join(source), b"".join(parents))
    assert observed_groups(result) == ((tuple(enumerate(source)), tuple(enumerate(parents))),)
    assert_optional_counts(result, 2, 3)


def test_different_paths_can_share_raw_offsets_line_numbers_and_independent_hashes():
    first = carrier(0, raw_path="raw-00.ndjson", raw_sha256="b" * 64)
    last = carrier(0, raw_path="raw-09.ndjson", raw_sha256="c" * 64)
    events = [encoded(event(first)), encoded(event(last))]
    parents = [encoded(line(first)), encoded(row(first)), encoded(line(last)), encoded(row(last))]
    result = group_actual_inputs(b"".join(events), b"".join(parents))
    assert observed_groups(result) == (
        (((0, events[0]),), ((0, parents[0]), (1, parents[1]))),
        (((1, events[1]),), ((2, parents[2]), (3, parents[3]))),
    )


def test_sparse_descending_and_overlapping_claimed_raw_coordinates_are_not_extra_predicates():
    claims = [
        carrier(0, byte_offset=900, line_number=800, byte_length=1000),
        carrier(1, byte_offset=5, line_number=2, byte_length=1000),
        carrier(2, byte_offset=7, line_number=7000, byte_length=1),
    ]
    events = [encoded(event(claim)) for claim in claims]
    parents = [raw for claim in claims for raw in (encoded(line(claim)), encoded(row(claim)))]
    result = group_actual_inputs(b"".join(events), b"".join(parents))
    assert observed_groups(result) == (
        (((0, events[0]),), ((0, parents[0]), (1, parents[1]))),
        (((1, events[1]),), ((2, parents[2]), (3, parents[3]))),
        (((2, events[2]),), ((4, parents[4]), (5, parents[5]))),
    )


@pytest.mark.parametrize("role", ["events", "parents"])
@pytest.mark.parametrize("value", [None, True, "", bytearray(), memoryview(b"")])
def test_top_level_input_is_exact_bytes_without_coercion(role, value):
    events_raw, parents_raw = basic_inputs()
    if role == "events":
        events_raw = value
    else:
        parents_raw = value
    assert_refusal(events_raw, parents_raw, "INVALID_CONTEXT")


def test_bytes_subclasses_are_not_admitted_as_exact_immutable_byte_values():
    class ClaimedBytes(bytes):
        pass

    assert_refusal(ClaimedBytes(b""), b"", "INVALID_CONTEXT")
    assert_refusal(b"", ClaimedBytes(b""), "INVALID_CONTEXT")


@pytest.mark.parametrize("role", ["events", "parents"])
@pytest.mark.parametrize(
    "mutation",
    ["missing_lf", "extra_blank", "leading_blank", "crlf", "bom", "invalid_utf8", "bad_tail"],
)
def test_entire_buffer_framing_refuses_without_a_prefix_result(role, mutation):
    events_raw, parents_raw = basic_inputs()
    target = events_raw if role == "events" else parents_raw
    if mutation == "missing_lf":
        target = target[:-1]
    elif mutation == "extra_blank":
        target += b"\n"
    elif mutation == "leading_blank":
        target = b"\n" + target
    elif mutation == "crlf":
        target = target.replace(b"\n", b"\r\n")
    elif mutation == "bom":
        target = b"\xef\xbb\xbf" + target
    elif mutation == "invalid_utf8":
        target += b"\xff\n"
    else:
        target += b'{"schema":'
    if role == "events":
        events_raw = target
    else:
        parents_raw = target
    assert_refusal(events_raw, parents_raw, "SOURCE_SCHEMA_FAILURE")


@pytest.mark.parametrize("raw", [b"\n", b" \t\n", b"{}\n", b"[]\n", b"null\n", b"{}{}\n"])
def test_empty_whitespace_or_nonrecord_json_is_not_an_empty_supplied_value(raw):
    assert_refusal(raw, b"", "SOURCE_SCHEMA_FAILURE")
    assert_refusal(b"", raw, "SOURCE_SCHEMA_FAILURE")


@pytest.mark.parametrize(
    "mutation",
    [
        "unknown_field",
        "missing_field",
        "legacy_schema",
        "unknown_kind",
        "bad_action",
        "bool_coordinate",
        "float_coordinate",
        "large_coordinate",
        "bad_path",
        "bad_hash",
        "null_event_row",
        "bad_native_integer",
        "bad_decimal",
        "bad_rational",
        "grid_flag",
        "primary_mismatch",
    ],
)
def test_strict_source_schema_is_reused_before_any_join(mutation):
    claim = carrier()
    source = event(claim)
    if mutation == "unknown_field":
        source["unrequested"] = "PRIVATE_UNTRUSTED_PAYLOAD"
    elif mutation == "missing_field":
        del source["symbol"]
    elif mutation == "legacy_schema":
        source["schema"] = "tickwitness.synthetic-spot-source.v1"
    elif mutation == "unknown_kind":
        source["kind"] = "PRIVATE_UNTRUSTED_KIND"
    elif mutation == "bad_action":
        source["action"] = "replace"
    elif mutation == "bool_coordinate":
        source["origin"]["byte_offset"] = True
    elif mutation == "float_coordinate":
        source["origin"]["byte_offset"] = 1.0
    elif mutation == "large_coordinate":
        source["origin"]["byte_offset"] = 1 << 63
    elif mutation == "bad_path":
        source["origin"]["raw_path"] = "../raw-00.ndjson"
    elif mutation == "bad_hash":
        source["origin"]["raw_sha256"] = "A" * 64
    elif mutation == "null_event_row":
        source["origin"]["row_index"] = None
    elif mutation == "bad_native_integer":
        source["native_size"] = "03"
    elif mutation == "bad_decimal":
        source["price"] = "+0.5"
    elif mutation == "bad_rational":
        source["quantity_btc"] = {"numerator": "2", "denominator": "2"}
    elif mutation == "grid_flag":
        source["order_grid_integral"] = True
    else:
        source["exchange_primary_time_field"] = "timestamp"
    assert_refusal(encoded(source), b"", "SOURCE_SCHEMA_FAILURE")


@pytest.mark.parametrize("token", [b"-0", b"1e0", b"NaN", b"Infinity", b"-Infinity"])
def test_json_number_tokens_are_not_coerced_to_valid_coordinates(token):
    source = encoded(event(carrier(byte_offset=0)))
    source = source.replace(b'"byte_offset":0', b'"byte_offset":' + token, 1)
    assert_refusal(source, b"", "SOURCE_SCHEMA_FAILURE")


def test_duplicate_json_keys_invalid_unicode_and_excessive_depth_refuse_safely():
    source = encoded(event(carrier()))
    duplicate = source.replace(b'"side":"Buy"', b'"side":"Buy","side":"Buy"', 1)
    assert_refusal(duplicate, b"", "SOURCE_SCHEMA_FAILURE")
    surrogate = event(carrier(), kind="trade", action="insert", trade_id="\ud800")
    assert_refusal(encoded(surrogate), b"", "SOURCE_SCHEMA_FAILURE")
    deep = b'{"unrequested":' + b"[" * 17 + b"0" + b"]" * 17 + b"}\n"
    assert_refusal(deep, b"", "SOURCE_SCHEMA_FAILURE")


@pytest.mark.parametrize(
    "mutation",
    ["unknown_field", "missing_field", "row_null", "line_row", "bad_status", "unsorted_names"],
)
def test_parent_shapes_remain_closed_even_when_no_events_are_supplied(mutation):
    claim = carrier()
    parent = row(claim) if mutation == "row_null" else line(claim)
    if mutation == "unknown_field":
        parent["unrequested"] = "private_untrusted_name"
    elif mutation == "missing_field":
        del parent["status"]
    elif mutation == "row_null":
        parent["origin"]["row_index"] = None
    elif mutation == "line_row":
        parent["origin"]["row_index"] = 0
    elif mutation == "bad_status":
        parent["status"] = "PRIVATE_BAD_STATUS"
    else:
        parent["uninterpreted_fields"] = ["zeta", "alpha"]
    assert_refusal(b"", encoded(parent), "SOURCE_SCHEMA_FAILURE")


@pytest.mark.parametrize(
    "mutation",
    ["path_hash", "line_offset", "line_length", "line_hash", "offset_line"],
)
def test_event_parent_origin_identity_conflicts_refuse_before_missing_joins(mutation):
    claim = carrier()
    changed = dict(claim)
    if mutation == "path_hash":
        changed["raw_sha256"] = "b" * 64
    elif mutation == "line_offset":
        changed["byte_offset"] += 1
    elif mutation == "line_length":
        changed["byte_length"] += 1
    elif mutation == "line_hash":
        changed["line_sha256"] = "b" * 64
    else:
        changed["line_number"] += 1
    parents = encoded(line(claim)) + encoded(row(claim))
    assert_refusal(encoded(event(changed)), parents, "SOURCE_TOPOLOGY_FAILURE")


def test_one_path_one_raw_hash_applies_across_different_parent_carriers_too():
    first, second = carrier(0), carrier(1, raw_sha256="b" * 64)
    parents = encoded(line(first)) + encoded(line(second))
    assert_refusal(b"", parents, "SOURCE_TOPOLOGY_FAILURE")


@pytest.mark.parametrize(
    "mutation",
    [
        "row_before_line",
        "duplicate_line",
        "line_reappearance",
        "first_row_one",
        "row_gap",
        "row_duplicate",
        "foreign_row",
    ],
)
def test_global_parent_topology_is_not_repaired(mutation):
    first, second = carrier(0), carrier(1)
    if mutation == "row_before_line":
        parent = [row(first), line(first)]
    elif mutation == "duplicate_line":
        parent = [line(first), line(first)]
    elif mutation == "line_reappearance":
        parent = [line(first), line(second), line(first)]
    elif mutation == "first_row_one":
        parent = [line(first), row(first, 1)]
    elif mutation == "row_gap":
        parent = [line(first), row(first, 0), row(first, 2)]
    elif mutation == "row_duplicate":
        parent = [line(first), row(first, 0), row(first, 0)]
    else:
        parent = [line(first), row(second, 0)]
    assert_refusal(b"", b"".join(map(encoded, parent)), "SOURCE_TOPOLOGY_FAILURE")


@pytest.mark.parametrize("mutation", ["backwards", "reappearance", "duplicate_row", "reverse_row"])
def test_source_order_and_row_positions_follow_the_parent_sequence(mutation):
    first, last = carrier(0), carrier(1)
    parents = [line(first), row(first, 0), row(first, 1), line(last), row(last, 0)]
    if mutation == "backwards":
        source = [event(last, 0), event(first, 0)]
    elif mutation == "reappearance":
        source = [event(first, 0), event(last, 0), event(first, 1)]
    elif mutation == "duplicate_row":
        source = [event(first, 0), event(first, 0)]
    else:
        source = [event(first, 1), event(first, 0)]
    assert_refusal(
        b"".join(map(encoded, source)),
        b"".join(map(encoded, parents)),
        "SOURCE_TOPOLOGY_FAILURE",
    )


@pytest.mark.parametrize("mutation", ["unknown_reappears", "unknown_reverses", "known_order_reset"])
def test_unknown_carriers_cannot_hide_observable_source_topology_failures(mutation):
    first, last, unknown = carrier(0), carrier(1), carrier(2)
    parents = [line(first), row(first), line(last), row(last)]
    if mutation == "unknown_reappears":
        source = [event(unknown, 0), event(first, 0), event(unknown, 1)]
    elif mutation == "unknown_reverses":
        source = [event(unknown, 1), event(unknown, 0)]
    else:
        source = [event(last, 0), event(unknown, 0), event(first, 0)]
    assert_refusal(
        b"".join(map(encoded, source)),
        b"".join(map(encoded, parents)),
        "SOURCE_TOPOLOGY_FAILURE",
    )


@pytest.mark.parametrize(
    "mutation",
    ["empty_parents", "unknown_carrier", "missing_source", "no_row", "nonapplied_row", "bad_line"],
)
def test_exact_applied_joins_do_not_accept_a_good_prefix_or_invent_parent_rows(mutation):
    claim = carrier()
    source = [event(claim)]
    parents = [line(claim), row(claim)]
    if mutation == "empty_parents":
        parents = []
    elif mutation == "unknown_carrier":
        source = [event(carrier(1))]
    elif mutation == "missing_source":
        source = []
    elif mutation == "no_row":
        parents = [line(claim)]
    elif mutation == "nonapplied_row":
        parents = [line(claim), row(claim, status="filtered_symbol")]
    else:
        parents = [line(claim, status="control"), row(claim)]
    assert_refusal(
        b"".join(map(encoded, source)),
        b"".join(map(encoded, parents)),
        "SOURCE_JOIN_FAILURE",
    )


@pytest.mark.parametrize("status", ["control", "unsupported", "rejected", "disconnect"])
def test_applied_parent_row_requires_parsed_line_even_without_source(status):
    claim = carrier()
    parents = encoded(line(claim, status=status)) + encoded(row(claim))
    assert_refusal(b"", parents, "SOURCE_JOIN_FAILURE")


@pytest.mark.parametrize("tail_role", ["events", "parents"])
def test_malformed_final_tail_precedes_an_earlier_topology_problem(tail_role):
    first, second = carrier(0), carrier(1)
    source = encoded(event(second)) + encoded(event(first))
    parents = encoded(line(first)) + encoded(row(first))
    parents += encoded(line(second)) + encoded(row(second))
    if tail_role == "events":
        source += b'{"unknown_final_tail":}\n'
    else:
        parents += b'{"unknown_final_tail":}\n'
    assert_refusal(source, parents, "SOURCE_SCHEMA_FAILURE")


@pytest.mark.parametrize("later_problem", ["parent_gap", "identity", "event_order"])
def test_later_observable_topology_precedes_an_earlier_missing_join(later_problem):
    first, last = carrier(0), carrier(1)
    source = [event(first, 7)]  # Legal row coordinate, but no such applied parent row.
    parents = [line(first), row(first), line(last)]
    if later_problem == "parent_gap":
        parents.append(row(last, 1))
    elif later_problem == "identity":
        parents.append(row(dict(last, line_sha256="f" * 64)))
    else:
        source += [event(last, 0), event(first, 8)]
    assert_refusal(
        b"".join(map(encoded, source)),
        b"".join(map(encoded, parents)),
        "SOURCE_TOPOLOGY_FAILURE",
    )


@pytest.mark.parametrize(
    "case",
    [
        "negative_price",
        "zero_price",
        "quantity_scale",
        "bad_calendar",
        "native_time_ns",
        "zero_trade_quantity",
        "rule_profile",
        "min_notional",
        "mixed_family",
        "mixed_action",
        "receive_lexeme",
    ],
)
def test_schema_valid_representation_rejections_remain_groupable(case, monkeypatch):
    claim = carrier()
    first = event(claim, 0)
    source = [first]
    if case == "negative_price":
        first["price"] = "-0.5"
    elif case == "zero_price":
        first["price"] = "0"
    elif case == "quantity_scale":
        first["native_size"] = "4"
    elif case == "bad_calendar":
        first["receive_timestamp"] = "2026-02-30T00:00:00Z"
    elif case == "native_time_ns":
        first.update(
            exchange_timestamp="1970-01-01T00:00:01Z",
            exchange_timestamp_ns="0",
            exchange_primary_time="1970-01-01T00:00:01Z",
            exchange_primary_time_ns="0",
            exchange_primary_time_field="timestamp",
        )
    elif case == "zero_trade_quantity":
        source = [
            event(
                claim,
                0,
                kind="trade",
                action="insert",
                native_size="0",
                quantity_btc={"numerator": "0", "denominator": "1"},
                order_lot_ratio={"numerator": "0", "denominator": "1"},
                order_grid_integral=True,
            )
        ]
    elif case == "rule_profile":
        source = [
            event(claim, kind="instrument", observed_fields={"symbol": "XBT_USDT", "tickSize": "1"})
        ]
    elif case == "min_notional":
        source = [
            event(
                claim,
                kind="instrument",
                observed_fields={"symbol": "XBT_USDT", "minNotional": "1"},
            )
        ]
    elif case == "mixed_family":
        source.append(event(claim, 1, kind="trade", action="insert"))
    elif case == "mixed_action":
        source.append(event(claim, 1, action="update"))
    else:
        source.append(event(claim, 1, receive_timestamp="1970-01-01T00:00:00.0Z"))

    def representation_is_not_selected(*_args, **_kwargs):
        pytest.fail("Grouping invoked representation mapping rather than source topology")

    for module in (carrier_module, grouping_module):
        for name in ("map_actual_carrier", "_represent", "_utc_value", "_draft", "_links"):
            monkeypatch.setattr(module, name, representation_is_not_selected, raising=False)
    source_lines = [encoded(item) for item in source]
    parent_lines = [encoded(line(claim))]
    parent_lines.extend(encoded(row(claim, index)) for index in range(len(source)))
    result = group_actual_inputs(b"".join(source_lines), b"".join(parent_lines))
    assert observed_groups(result) == (
        (tuple(enumerate(source_lines)), tuple(enumerate(parent_lines))),
    )


@pytest.mark.parametrize("role", ["events", "parents"])
def test_total_byte_ceiling_is_checked_before_schema_or_source_parsing(role):
    source, parents = b"invalid schema\n", b"invalid schema\n"
    if role == "events":
        source = b"x" * (8 * MIB + 1)
    else:
        parents = b"x" * (16 * MIB + 1)
    assert_refusal(source, parents, "SOURCE_LIMIT")


@pytest.mark.parametrize("role", ["events", "parents"])
def test_oversized_lf_record_refuses_before_other_invalid_schema(role):
    source, parents = b"invalid schema\n", b"invalid schema\n"
    oversized = b" " * (2 * MIB) + b"\n"
    if role == "events":
        source = oversized
    else:
        parents = oversized
    assert_refusal(source, parents, "SOURCE_LIMIT")


@pytest.mark.parametrize(("role", "maximum"), [("events", 10000), ("parents", 100000)])
def test_record_count_ceiling_is_distinct_from_blank_record_schema(role, maximum):
    at_limit = b"\n" * maximum
    above_limit = at_limit + b"\n"
    if role == "events":
        assert_refusal(at_limit, b"", "SOURCE_SCHEMA_FAILURE")
        assert_refusal(above_limit, b"", "SOURCE_LIMIT")
    else:
        assert_refusal(b"", at_limit, "SOURCE_SCHEMA_FAILURE")
        assert_refusal(b"", above_limit, "SOURCE_LIMIT")


def test_unterminated_fragment_still_counts_toward_the_record_guard():
    assert_refusal(b"\n" * 10000 + b"{", b"", "SOURCE_LIMIT")
    assert_refusal(b"", b"\n" * 100000 + b"{", "SOURCE_LIMIT")


def test_exact_source_8mib_and_each_2mib_record_boundary_accept_legal_provided_bytes():
    claim = carrier()
    source_lines = [padded(encoded(event(claim, index)), 2 * MIB) for index in range(4)]
    parent_lines = [encoded(line(claim))]
    parent_lines.extend(encoded(row(claim, index)) for index in range(4))
    source = b"".join(source_lines)
    assert len(source) == 8 * MIB
    result = group_actual_inputs(source, b"".join(parent_lines))
    assert observed_groups(result) == (
        (tuple(enumerate(source_lines)), tuple(enumerate(parent_lines))),
    )


def test_exact_parent_16mib_boundary_retains_eight_independent_parent_only_carriers():
    originals = [padded(encoded(line(carrier(index))), 2 * MIB) for index in range(8)]
    parents = b"".join(originals)
    assert len(parents) == 16 * MIB
    result = group_actual_inputs(b"", parents)
    assert observed_groups(result) == tuple(
        ((), ((index, raw),)) for index, raw in enumerate(originals)
    )
    assert_optional_counts(result, 0, 8)


def test_successful_10000_source_record_boundary_preserves_every_occurrence():
    claim = carrier()
    originals = [encoded(event(claim, index, kind="instrument_delete")) for index in range(10000)]
    parents = [encoded(line(claim))]
    parents.extend(encoded(row(claim, index)) for index in range(10000))
    source, parent = b"".join(originals), b"".join(parents)
    assert len(source) <= 8 * MIB and len(parent) <= 16 * MIB
    result = group_actual_inputs(source, parent)
    assert observed_groups(result) == ((tuple(enumerate(originals)), tuple(enumerate(parents))),)
    assert_optional_counts(result, 10000, 10001)


def test_nonblank_exact_record_cap_and_one_more_byte_are_distinguished():
    raw = encoded(line(carrier()))
    exact = padded(raw, 2 * MIB)
    result = group_actual_inputs(b"", exact)
    assert observed_groups(result) == (((), ((0, exact),)),)
    assert_refusal(b"", exact[:-1] + b" \n", "SOURCE_LIMIT")


def test_safe_errors_never_echo_untrusted_source_values_names_or_reason_text():
    marker = "PRIVATE_USER_PAYLOAD_DO_NOT_ECHO"
    source = event(carrier(), price=marker)
    parents = line(carrier(), status="control", uninterpreted_fields=[marker])
    with pytest.raises(ActualCarrierValidationError) as caught:
        group_actual_inputs(encoded(source), encoded(parents))
    assert str(caught.value) == "SOURCE_SCHEMA_FAILURE"
    assert caught.value.args == ("SOURCE_SCHEMA_FAILURE",)
    assert marker not in repr(caught.value) and marker not in str(caught.value.__dict__)


def test_returned_group_and_lines_are_deeply_immutable_without_mutable_payloads():
    source, parents = basic_inputs()
    result = group_actual_inputs(source, parents)
    assert type(result.carriers) is tuple
    group = result.carriers[0]
    assert is_dataclass(result) and is_dataclass(group)
    assert not hasattr(result, "__dict__") and not hasattr(group, "__dict__")
    assert type(group.events) is tuple and type(group.parents) is tuple
    assert all(type(item) is DtoLine and type(item.raw) is bytes for item in group.events)
    assert all(type(item) is DtoLine and type(item.raw) is bytes for item in group.parents)
    before = observed_groups(result)
    with pytest.raises(FrozenInstanceError):
        result.carriers = ()
    with pytest.raises(FrozenInstanceError):
        group.parents = ()
    with pytest.raises(FrozenInstanceError):
        group.events[0].raw = b"changed\n"
    detached = list(group.parents)
    detached.clear()
    assert observed_groups(result) == before


def test_named_direct_value_constructors_are_frozen_slots_and_not_a_permission_receipt():
    claim = carrier()
    source = DtoLine(0, encoded(event(claim)))
    parent_line, parent_row = DtoLine(0, encoded(line(claim))), DtoLine(1, encoded(row(claim)))
    direct_carrier = ActualInputCarrier((source,), (parent_line, parent_row))
    direct_grouping = ActualInputGrouping((direct_carrier,))
    assert observed_groups(direct_grouping) == (
        (((0, source.raw),), ((0, parent_line.raw), (1, parent_row.raw))),
    )
    for value in (direct_carrier, direct_grouping):
        assert is_dataclass(value) and not hasattr(value, "__dict__")
        assert not hasattr(value, "accepted") and not hasattr(value, "authority")
    with pytest.raises(FrozenInstanceError):
        direct_carrier.events = ()
    with pytest.raises(FrozenInstanceError):
        direct_grouping.carriers = ()


@pytest.mark.parametrize(
    "shape",
    [
        "event_list",
        "event_tuple_subclass",
        "event_object",
        "event_line_subclass",
        "parent_list",
        "parent_tuple_subclass",
        "parent_object",
        "parent_line_subclass",
        "empty_parents",
    ],
)
def test_direct_carrier_constructor_rejects_nonexact_container_or_member_types(shape):
    class TupleSubclass(tuple):
        pass

    class DtoLineSubclass(DtoLine):
        pass

    claim = carrier()
    source = DtoLine(0, encoded(event(claim)))
    parent = DtoLine(0, encoded(line(claim)))
    events, parents = (source,), (parent,)
    if shape == "event_list":
        events = [source]
    elif shape == "event_tuple_subclass":
        events = TupleSubclass((source,))
    elif shape == "event_object":
        events = (object(),)
    elif shape == "event_line_subclass":
        events = (DtoLineSubclass(source.ordinal, source.raw),)
    elif shape == "parent_list":
        parents = [parent]
    elif shape == "parent_tuple_subclass":
        parents = TupleSubclass((parent,))
    elif shape == "parent_object":
        parents = (object(),)
    elif shape == "parent_line_subclass":
        parents = (DtoLineSubclass(parent.ordinal, parent.raw),)
    else:
        parents = ()
    with pytest.raises(ActualCarrierValidationError) as caught:
        ActualInputCarrier(events, parents)
    assert caught.value.code == "INVALID_CONTEXT"
    assert caught.value.args == ("INVALID_CONTEXT",)


@pytest.mark.parametrize("shape", ["list", "tuple_subclass", "object", "carrier_subclass"])
def test_direct_grouping_constructor_requires_exact_carrier_members_and_tuple(shape):
    class TupleSubclass(tuple):
        pass

    class CarrierSubclass(ActualInputCarrier):
        pass

    parent = DtoLine(0, encoded(line(carrier())))
    direct = ActualInputCarrier((), (parent,))
    if shape == "list":
        carriers = [direct]
    elif shape == "tuple_subclass":
        carriers = TupleSubclass((direct,))
    elif shape == "object":
        carriers = (object(),)
    else:
        carriers = None
    with pytest.raises(ActualCarrierValidationError) as caught:
        if shape == "carrier_subclass":
            ActualInputGrouping((CarrierSubclass((), (parent,)),))
        else:
            ActualInputGrouping(carriers)
    assert caught.value.code == "INVALID_CONTEXT"
    assert caught.value.args == ("INVALID_CONTEXT",)


def test_grouping_needs_no_file_network_process_store_or_callback_authority(monkeypatch):
    source, parents = basic_inputs()
    expected_source, expected_parents = bytes(source), bytes(parents)

    def no_external_effect(*_args, **_kwargs):
        pytest.fail("Pure provided-bytes grouping attempted external I/O")

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", no_external_effect)
        patch.setattr(io, "open", no_external_effect)
        patch.setattr(pathlib.Path, "open", no_external_effect)
        patch.setattr(pathlib.Path, "read_bytes", no_external_effect)
        patch.setattr(socket, "socket", no_external_effect)
        patch.setattr(socket, "create_connection", no_external_effect)
        patch.setattr(subprocess, "Popen", no_external_effect)
        result = group_actual_inputs(source, parents)
    assert observed_groups(result) == (
        (((0, expected_source),), ((0, encoded(line(carrier()))), (1, encoded(row(carrier()))))),
    )
    assert source == expected_source and parents == expected_parents


def test_an_immutable_grouping_result_has_no_public_execution_or_product_surface():
    source, parents = basic_inputs()
    result = group_actual_inputs(source, parents)
    forbidden = (
        "draft_records",
        "atom_links",
        "carrier_link",
        "observation_id",
        "derivation_id",
        "manifest",
        "accepted",
        "status",
        "completion",
        "commit",
        "ack",
        "replay",
        "execute",
    )
    for value in (result, *result.carriers):
        for name in forbidden:
            assert not hasattr(value, name)


def test_input_fixture_mutation_after_encoding_cannot_change_original_returned_bytes():
    claim = carrier()
    authored = event(claim)
    source, parents = basic_inputs(source=[authored])
    result = group_actual_inputs(source, parents)
    changed = copy.deepcopy(authored)
    changed["origin"]["row_index"] = 99
    changed["price"] = "999999"
    assert result.carriers[0].events[0].raw == source
    assert result.carriers[0].events[0].raw != encoded(changed)
