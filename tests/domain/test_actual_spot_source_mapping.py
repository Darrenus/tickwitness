"""Authored actual-schema literals qualify one pure carrier, never actual admission."""

import builtins
import copy
import hashlib
import json
import os
import socket
import sqlite3
import subprocess
from dataclasses import FrozenInstanceError
from fractions import Fraction
from pathlib import Path

import pytest

from tickwitness.domain.data_evidence.actual_spot_source_mapping import (
    ActualCarrierValidationError,
    DtoLine,
    map_actual_carrier,
)

PROFILE = "authored.control.v1"
SOURCE = "tardis-bitmex-offline-source-event/v2"
PARENT = "tardis-bitmex-offline-disposition/v2"
EPOCH = "1970-01-01T00:00:00Z"
GROUP = {
    "raw_path": "raw-00.ndjson",
    "raw_sha256": "a" * 64,
    "byte_offset": 400,
    "byte_length": 1200,
    "line_number": 7,
    "line_sha256": "b" * 64,
}


def canonical(value):
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def ratio(numerator, denominator=1):
    value = Fraction(numerator, denominator)
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def event(kind="book", action="partial", row=0, *, size=3, price="0.500"):
    value = {
        "schema": SOURCE,
        "kind": kind,
        "action": action,
        "symbol": "XBT_USDT",
        "origin": {**GROUP, "row_index": row},
        "receive_timestamp": EPOCH,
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
        value.update(
            side="Buy",
            price=price,
            native_size=str(size),
            quantity_btc=ratio(size, 100_000_000),
            order_lot_ratio=ratio(size, 10000),
            order_grid_integral=size % 10000 == 0,
        )
    if kind == "book":
        value["native_id"] = "17"
    elif kind == "trade":
        value.update(
            trade_id="authored-trade-\U0001f680",
            new_trade=action == "insert",
            duplicate_trade_id=False,
            conflicting_trade_id=False,
        )
    elif kind == "instrument":
        value["observed_fields"] = {"symbol": "XBT_USDT"}
    return value


def parent(kind="line", status="parsed", row=None):
    value = {
        "schema": PARENT,
        "kind": kind,
        "origin": {**GROUP, "row_index": row},
        "status": status,
    }
    if kind == "line" and status in {"parsed", "control", "unsupported"}:
        value["uninterpreted_fields"] = []
    elif kind == "line" and status == "rejected":
        value["reason"] = "authored_reason"
    elif kind == "row" and status != "unsupported":
        value["uninterpreted_fields"] = []
    return value


def carrier(values=(), *, statuses=None, line_status="parsed", source_base=11, parent_base=31):
    if statuses is None:
        present = {value["origin"]["row_index"] for value in values}
        statuses = [
            "applied" if row in present else "filtered_symbol"
            for row in range(max(present, default=-1) + 1)
        ]
    events = tuple(DtoLine(source_base + i, canonical(value)) for i, value in enumerate(values))
    parent_values = [parent(status=line_status)]
    parent_values.extend(parent("row", status, row) for row, status in enumerate(statuses))
    parents = tuple(
        DtoLine(parent_base + i, canonical(value))
        for i, value in enumerate(parent_values)
    )
    return events, parents


def mapped(events, parents, **context):
    return map_actual_carrier(events, parents, source_profile_semantics_id=PROFILE, **context)


def document(raw):
    assert type(raw) is bytes
    value = json.loads(raw)
    assert raw == canonical(value)
    return value


def source_ref(line):
    return {
        "source_event_ordinal": line.ordinal,
        "row_index": json.loads(line.raw)["origin"]["row_index"],
        "event_sha256": hashlib.sha256(line.raw).hexdigest(),
    }


def parent_ref(line):
    return {
        "file": "dispositions.jsonl",
        "record_ordinal": line.ordinal,
        "record_sha256": hashlib.sha256(line.raw).hexdigest(),
    }


def clocks(rows=(), *, receive=EPOCH, receive_ns="0", native=None):
    if native is None:
        native = [
            {
                "row_index": row,
                "timestamp_lexeme": None,
                "timestamp_ns": None,
                "transact_time_lexeme": None,
                "transact_time_ns": None,
                "primary_field": None,
                "primary_ns": None,
            }
            for row in rows
        ]
    return {
        "policy_id": "spot.vendor-receive-order-uncalibrated.v1",
        "receive_utc_ns": receive_ns if rows else None,
        "receive_utc_lexeme": receive if rows else None,
        "receive_time_state": "RECORDED_VENDOR_PROXY" if rows else "UNKNOWN",
        "receive_monotonic_ns": None,
        "native_rows": native,
        "clock_offset_ns": None,
        "clock_accuracy": "UNKNOWN",
    }


def draft(payload, events, parents, *, expected_clocks=None):
    return {
        "format_id": "tickwitness.internal.actual-carrier-draft.v1",
        "source_profile_semantics_id": PROFILE,
        "payload": payload,
        "source_group": GROUP,
        "source_rows": [source_ref(line) for line in events],
        "parent_disposition_refs": [parent_ref(line) for line in parents],
        "clocks": expected_clocks
        if expected_clocks is not None
        else clocks(tuple(json.loads(line.raw)["origin"]["row_index"] for line in events)),
    }


def book_payload(rows=(0,), *, action="partial", quantity=None, price=None):
    return {
        "variant": "book_batch",
        "action": action,
        "target_symbol": "XBT_USDT",
        "completeness": "COMPLETE_CARRIER",
        "rows": [
            {
                "source_row_index": row,
                "level_id": "17",
                "side": "Buy",
                "price": price if price is not None else {"numerator": "1", "denominator": "2"},
                "price_state": "RECORDED_OR_SOURCE_RESOLVED",
                "quantity_btc": quantity
                if quantity is not None
                else {"numerator": "3", "denominator": "100000000"},
                "quantity_state": "RECORDED_OR_SOURCE_RESOLVED",
            }
            for row in rows
        ],
    }


def assert_rejected(result, events, reason, causal_row):
    assert result.status == "REJECTED_CARRIER"
    assert result.draft_records == ()
    assert result.reason_code == reason
    assert result.causal_source_row_index == causal_row
    assert len(result.atom_links) == len(events)
    for raw, line in zip(result.atom_links, events, strict=True):
        row = document(raw)
        assert row["source_event_ref"] == source_ref(line)
        assert row["disposition"] == "REJECTED_WITH_REASON"
        assert row["reason_code"] == reason
        assert row["causal_source_row_index"] == causal_row
        assert row["draft_record_index"] is None
    link = document(result.carrier_link)
    assert link["disposition"] == "REJECTED_CARRIER"
    assert link["draft_record_indices"] == []
    assert link["reason_code"] == reason
    assert link["causal_source_row_index"] == causal_row


def test_complete_partial_is_one_literal_batch_with_original_gap_and_exact_local_links():
    first, last = event(row=0), event(row=2)
    last["side"] = "Sell"
    events, parents = carrier([first, last])
    result = mapped(events, parents, segment_before=4)
    assert result.status == "MAPPED_CARRIER"
    assert result.reason_code is None
    assert result.causal_source_row_index is None
    assert result.next_segment == 4
    payload = book_payload((0, 2))
    payload["rows"][1]["side"] = "Sell"
    expected = draft(payload, events, (parents[0], parents[1], parents[3]))
    assert result.draft_records == (canonical(expected),)
    assert document(result.carrier_link) == {
        "format_id": "tickwitness.internal.actual-carrier-link.v1",
        "entry_kind": "PARENT_CARRIER",
        "source_group": GROUP,
        "parent_ref": parent_ref(parents[0]),
        "line_status": "parsed",
        "disposition": "SOURCE_BACKED_CARRIER",
        "reason_code": None,
        "causal_source_row_index": None,
        "draft_record_indices": [0],
        "parent_rows": {"first_ordinal": 32, "count": 3},
        "row_accounting": {
            "rows": 3,
            "applied": 2,
            "filtered_symbol": 1,
            "unsupported": 0,
            "atomic_not_applied": 0,
            "other_reason": 0,
        },
    }
    for raw, line, joined_parent in zip(
        result.atom_links, events, (parents[1], parents[3]), strict=True
    ):
        assert document(raw) == {
            "format_id": "tickwitness.internal.actual-carrier-link.v1",
            "entry_kind": "SOURCE_ATOM",
            "source_group": GROUP,
            "source_event_ref": source_ref(line),
            "parent_row_ref": parent_ref(joined_parent),
            "disposition": "MAPPED_BOOK_BATCH",
            "reason_code": None,
            "causal_source_row_index": None,
            "draft_record_index": 0,
            "source_flags": None,
        }


@pytest.mark.parametrize("action", ["partial", "insert", "update", "delete"])
def test_all_book_actions_keep_zero_quantities_as_observations(action):
    events, parents = carrier([event(action=action, size=0)])
    result = mapped(events, parents)
    assert result.draft_records == (
        canonical(draft(book_payload(action=action, quantity=ratio(0)), events, parents)),
    )
    assert result.status == "MAPPED_CARRIER"


@pytest.mark.parametrize(
    "lexeme,expected",
    [
        ("1e-18", {"numerator": "1", "denominator": "1000000000000000000"}),
        (
            "115792089237316195423570985008687907853269984665640564039457584007913129639935",
            {
                "numerator": (
                    "115792089237316195423570985008687907853269984665640564039457584007913129639935"
                ),
                "denominator": "1",
            },
        ),
    ],
)
def test_positive_exact_decimal_and_maximal_256_bit_component_are_not_rounded(lexeme, expected):
    events, parents = carrier([event(price=lexeme)])
    result = mapped(events, parents)
    assert result.status == "MAPPED_CARRIER"
    assert document(result.draft_records[0])["payload"]["rows"][0]["price"] == expected


@pytest.mark.parametrize("lexeme", ["01", "1e19", "9" * 81, "0x10", "+1"])
def test_source_decimal_grammar_refuses_before_product_representation(lexeme):
    events, parents = carrier([event(price=lexeme)])
    with pytest.raises(ActualCarrierValidationError, match="^SOURCE_SCHEMA_FAILURE$"):
        mapped(events, parents)


@pytest.mark.parametrize(
    "action,variant,role,classification",
    [
        ("insert", "new_trade", "INSERT", "MAPPED_NEW_TRADE"),
        ("partial", "historical_trade_seed", "PARTIAL_SEED", "RETAINED_HISTORICAL_TRADE_SEED"),
    ],
)
def test_trade_insert_and_seed_have_literal_payloads_and_scoped_source_identity(
    action, variant, role, classification
):
    value = event("trade", action)
    value.update(duplicate_trade_id=True, conflicting_trade_id=True)
    events, parents = carrier([value])
    result = mapped(events, parents)
    payload = {
        "variant": variant,
        "source_row_index": 0,
        "side": "Buy",
        "price": {"numerator": "1", "denominator": "2"},
        "quantity_btc": {"numerator": "3", "denominator": "100000000"},
        "trade_id": "authored-trade-\U0001f680",
        "trade_id_scope": PROFILE + "/" + hashlib.sha256(canonical(GROUP)).hexdigest(),
        "trade_role": role,
    }
    assert result.draft_records == (canonical(draft(payload, events, parents)),)
    assert b"\\ud83d\\ude80" in result.draft_records[0]
    link = document(result.atom_links[0])
    assert link["disposition"] == classification
    assert link["source_flags"] == {
        "duplicate_trade_id": True,
        "conflicting_trade_id": True,
    }


def test_repeated_trade_ids_are_not_deduplicated_or_recomputed():
    values = [event("trade", "insert", row=0), event("trade", "insert", row=1)]
    events, parents = carrier(values)
    result = mapped(events, parents)
    assert len(result.draft_records) == 2
    assert [document(raw)["draft_record_index"] for raw in result.atom_links] == [0, 1]
    assert [document(raw)["source_flags"] for raw in result.atom_links] == [
        {"duplicate_trade_id": False, "conflicting_trade_id": False},
        {"duplicate_trade_id": False, "conflicting_trade_id": False},
    ]
    assert [document(raw)["payload"]["trade_id"] for raw in result.draft_records] == [
        "authored-trade-\U0001f680",
        "authored-trade-\U0001f680",
    ]


@pytest.mark.parametrize("action", ["partial", "insert", "update"])
def test_instrument_rules_have_literal_fixed_units_order_and_unknown_authority(action):
    value = event("instrument", action)
    value["observed_fields"].update(
        tickSize="5e-1",
        lotSize="10000.0",
        minOrderQty="1e4",
        underlyingToPositionMultiplier="100000000",
        minNotional=None,
        timestamp="1970-01-01T00:00:00.000000001Z",
    )
    events, parents = carrier([value])
    result = mapped(events, parents)
    fields = [
        ("price_tick_USDT_per_BTC", {"numerator": "1", "denominator": "2"}),
        ("order_lot_BTC", {"numerator": "1", "denominator": "10000"}),
        ("order_minimum_BTC", {"numerator": "1", "denominator": "10000"}),
        ("native_amount_BTC_multiplier", {"numerator": "1", "denominator": "100000000"}),
        ("min_notional_USDT", None),
    ]
    payload = {
        "variant": "instrument_rule",
        "source_row_index": 0,
        "source_action": action,
        "action_state": "RECORDED",
        "rules": [
            {
                "name": name,
                "value": observed,
                "knowledge": "OBSERVED_ONLY" if observed is not None else "UNKNOWN",
                "effective_at_ns": None,
                "effective_coverage": "UNKNOWN",
                "evidence_refs": [source_ref(events[0])],
            }
            for name, observed in fields
        ],
        "current_scope_validity": "UNKNOWN",
        "asof_qualification": "UNKNOWN",
    }
    assert result.draft_records == (canonical(draft(payload, events, parents)),)
    assert document(result.atom_links[0])["disposition"] == "RETAINED_INSTRUMENT_RULE"


def test_missing_null_and_deleted_instrument_rules_are_not_backfilled():
    first, second = event("instrument", "update", row=0), event("instrument", "update", row=1)
    first["observed_fields"]["tickSize"] = None
    events, parents = carrier([first, second])
    result = mapped(events, parents)
    payloads = [document(raw)["payload"] for raw in result.draft_records]
    assert payloads[0]["rules"] == [
        {
            "name": "price_tick_USDT_per_BTC",
            "value": None,
            "knowledge": "UNKNOWN",
            "effective_at_ns": None,
            "effective_coverage": "UNKNOWN",
            "evidence_refs": [source_ref(events[0])],
        }
    ]
    assert payloads[1]["rules"] == []
    events, parents = carrier([event("instrument_delete", "delete")])
    result = mapped(events, parents)
    assert document(result.draft_records[0])["payload"] == {
        "variant": "instrument_rule",
        "source_row_index": 0,
        "source_action": "delete",
        "action_state": "RECORDED",
        "rules": [],
        "current_scope_validity": "UNKNOWN",
        "asof_qualification": "UNKNOWN",
    }


@pytest.mark.parametrize("status", ["parsed", "control", "unsupported", "rejected"])
def test_parent_only_carrier_is_one_untimed_opaque_control_without_inference(status):
    events, parents = carrier(line_status=status)
    result = mapped(events, parents)
    payload = {
        "variant": "source_control",
        "parent_status": status,
        "scope": "UNKNOWN",
        "recorded_table": None,
        "recorded_action": None,
        "uninterpreted_field_names": [],
        "native_payload_state": "NOT_RECORDED",
        "state_effect": "UNKNOWN",
    }
    assert result.draft_records == (canonical(draft(payload, (), parents)),)
    assert result.atom_links == ()
    link = document(result.carrier_link)
    assert link["disposition"] == "OPAQUE_SOURCE_CONTROL"
    assert link["parent_rows"] == {"first_ordinal": None, "count": 0}


def test_disconnect_is_exactly_one_boundary_and_increments_the_local_segment_once():
    events, parents = carrier(line_status="disconnect")
    result = mapped(events, parents, segment_before=9)
    payload = {
        "variant": "segment_boundary",
        "reason": "DISCONNECT",
        "scope": "BOOK_AND_INSTRUMENT",
        "boundary_time_state": "UNKNOWN",
        "state_effect": "INVALIDATE",
        "observed_from": "PARENT_DISPOSITION",
        "new_segment_ordinal": 10,
        "requires_actual_partial": True,
    }
    assert result.draft_records == (canonical(draft(payload, (), parents)),)
    assert result.next_segment == 10
    assert result.atom_links == ()
    assert document(result.carrier_link)["disposition"] == "DISCONNECT_BOUNDARY"


def test_nonapplied_rows_are_accounted_without_extra_control_or_public_reason_echo():
    statuses = [
        "applied",
        "filtered_symbol",
        "unsupported",
        "not_applied_atomic_message",
        "secret_reason",
    ]
    events, parents = carrier([event()], statuses=statuses)
    result = mapped(events, parents)
    assert len(result.draft_records) == 1
    assert document(result.draft_records[0])["payload"]["variant"] == "book_batch"
    assert document(result.draft_records[0])["parent_disposition_refs"] == [
        parent_ref(parents[0]),
        parent_ref(parents[1]),
    ]
    assert document(result.carrier_link)["row_accounting"] == {
        "rows": 5,
        "applied": 1,
        "filtered_symbol": 1,
        "unsupported": 1,
        "atomic_not_applied": 1,
        "other_reason": 1,
    }
    assert b"secret_reason" not in result.carrier_link


def test_opaque_names_are_private_payload_values_and_never_instructions():
    value = parent(status="control")
    names = ["__import__('os').system('do-not-execute')", "private_field"]
    value["uninterpreted_fields"] = names
    parents = (DtoLine(31, canonical(value)),)
    result = mapped((), parents)
    assert len(result.draft_records) == 1
    payload = document(result.draft_records[0])["payload"]
    assert payload["uninterpreted_field_names"] == names
    assert payload["recorded_table"] is None
    assert payload["recorded_action"] is None
    assert payload["state_effect"] == "UNKNOWN"


def test_parent_only_control_retains_sorted_private_row_names_with_own_line_reference_only():
    line = parent(status="control")
    line["uninterpreted_fields"] = ["connection", "shared"]
    row = parent("row", "not_applied_atomic_message", 0)
    row["uninterpreted_fields"] = ["payload_private", "shared"]
    parents = (DtoLine(31, canonical(line)), DtoLine(32, canonical(row)))
    result = mapped((), parents)
    assert len(result.draft_records) == 1
    value = document(result.draft_records[0])
    assert value["payload"]["uninterpreted_field_names"] == [
        "connection",
        "payload_private",
        "shared",
    ]
    assert value["parent_disposition_refs"] == [parent_ref(parents[0])]
    assert value["source_rows"] == []
    assert value["clocks"] == clocks()
    assert document(result.carrier_link)["row_accounting"] == {
        "rows": 1,
        "applied": 0,
        "filtered_symbol": 0,
        "unsupported": 0,
        "atomic_not_applied": 1,
        "other_reason": 0,
    }


@pytest.mark.parametrize(
    "lexeme,ns",
    [
        ("1969-12-31T23:59:59.999999999Z", "-1"),
        ("1677-09-21T00:12:43.145224192Z", "-9223372036854775808"),
        ("2262-04-11T23:47:16.854775807Z", "9223372036854775807"),
    ],
)
def test_receive_time_exact_epoch_and_int64_boundary_oracles(lexeme, ns):
    value = event()
    value.update(receive_timestamp=lexeme, receive_timestamp_ns=ns)
    events, parents = carrier([value])
    result = mapped(events, parents)
    assert document(result.draft_records[0])["clocks"] == clocks(
        (0,), receive=lexeme, receive_ns=ns
    )


@pytest.mark.parametrize("primary", ["timestamp", "transactTime"])
def test_native_clocks_remain_rowwise_and_may_follow_receive(primary):
    value = event()
    if primary == "timestamp":
        value.update(
            exchange_timestamp="1970-01-01T00:00:00.000000002Z", exchange_timestamp_ns="2"
        )
    value.update(
        exchange_transact_time="1970-01-01T00:00:00.000000001Z",
        exchange_transact_time_ns="1",
        exchange_primary_time="1970-01-01T00:00:00.000000002Z"
        if primary == "timestamp"
        else "1970-01-01T00:00:00.000000001Z",
        exchange_primary_time_ns="2" if primary == "timestamp" else "1",
        exchange_primary_time_field=primary,
    )
    events, parents = carrier([value])
    result = mapped(events, parents)
    native = {
        "row_index": 0,
        "timestamp_lexeme": value["exchange_timestamp"],
        "timestamp_ns": value["exchange_timestamp_ns"],
        "transact_time_lexeme": "1970-01-01T00:00:00.000000001Z",
        "transact_time_ns": "1",
        "primary_field": primary,
        "primary_ns": "2" if primary == "timestamp" else "1",
    }
    assert document(result.draft_records[0])["clocks"] == clocks((0,), native=[native])


@pytest.mark.parametrize(
    "kind,action,field,bad,reason",
    [
        ("book", "partial", "price", "0", "NONPOSITIVE_PRICE"),
        ("book", "partial", "price", "-0.5", "NONPOSITIVE_PRICE"),
        ("trade", "insert", "price", "0", "NONPOSITIVE_PRICE"),
        ("trade", "partial", "native_size", "0", "NONPOSITIVE_TRADE_QUANTITY"),
        ("book", "partial", "quantity_btc", ratio(1), "SOURCE_QUANTITY_MISMATCH"),
        ("book", "partial", "order_lot_ratio", ratio(1), "SOURCE_ORDER_LOT_MISMATCH"),
        ("book", "partial", "price", str(1 << 256), "CARRIER_RATIONAL_LIMIT"),
    ],
)
def test_bad_final_sibling_rejects_the_whole_carrier(kind, action, field, bad, reason):
    first, last = event(kind, action, row=0), event(kind, action, row=1)
    last[field] = bad
    if field == "native_size":
        last.update(quantity_btc=ratio(0), order_lot_ratio=ratio(0), order_grid_integral=True)
    elif field == "order_lot_ratio":
        last["order_grid_integral"] = True
    events, parents = carrier([first, last])
    result = mapped(events, parents)
    assert_rejected(result, events, reason, 1)


@pytest.mark.parametrize(
    "lexeme,ns",
    [
        ("1970-02-30T00:00:00Z", "0"),
        (EPOCH, "1"),
        ("2262-04-11T23:47:16.854775808Z", "9223372036854775808"),
        ("1677-09-21T00:12:43.145224191Z", "-9223372036854775809"),
        (EPOCH, "100000000000000000000"),
        (EPOCH, "-100000000000000000000"),
    ],
)
def test_bad_receive_calendar_ns_or_product_int64_rejects_without_repair(lexeme, ns):
    value = event()
    value.update(receive_timestamp=lexeme, receive_timestamp_ns=ns)
    events, parents = carrier([value])
    assert_rejected(mapped(events, parents), events, "INVALID_PUBLISHED_UTC", 0)


def test_equivalent_receive_instants_with_different_recorded_lexemes_are_not_merged():
    first, last = event(row=0), event(row=1)
    last["receive_timestamp"] = "1970-01-01T00:00:00.0Z"
    events, parents = carrier([first, last])
    assert_rejected(mapped(events, parents), events, "CARRIER_RECEIVE_TIME_MISMATCH", 1)


def test_invalid_published_timestamp_never_falls_back_to_valid_transact_time():
    value = event()
    value.update(
        exchange_timestamp="1970-02-30T00:00:00Z",
        exchange_timestamp_ns="0",
        exchange_transact_time=EPOCH,
        exchange_transact_time_ns="0",
        exchange_primary_time="1970-02-30T00:00:00Z",
        exchange_primary_time_ns="0",
        exchange_primary_time_field="timestamp",
    )
    events, parents = carrier([value])
    assert_rejected(mapped(events, parents), events, "INVALID_PUBLISHED_UTC", 0)


@pytest.mark.parametrize("family", ["action", "kind"])
def test_mixed_carrier_rejects_all_atoms_at_first_differing_row(family):
    values = [event(row=0), event(row=1)]
    values[1] = (
        event(action="update", row=1) if family == "action" else event("trade", "partial", row=1)
    )
    events, parents = carrier(values)
    assert_rejected(mapped(events, parents), events, "MIXED_SOURCE_CARRIER", 1)


@pytest.mark.parametrize("family", ["action", "kind"])
def test_earlier_bad_price_precedes_a_later_mixed_family_or_action(family):
    first = event(row=0, price="0")
    last = event(action="update", row=1) if family == "action" else event("trade", "partial", row=1)
    events, parents = carrier([first, last])
    assert_rejected(mapped(events, parents), events, "NONPOSITIVE_PRICE", 0)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("tickSize", "1", "RULE_PROFILE_VALUE_MISMATCH"),
        ("lotSize", "1", "RULE_PROFILE_VALUE_MISMATCH"),
        ("minOrderQty", "0", "RULE_PROFILE_VALUE_MISMATCH"),
        ("underlyingToPositionMultiplier", "0", "RULE_PROFILE_VALUE_MISMATCH"),
        ("minNotional", "0", "UNQUALIFIED_SOURCE_RULE_UNITS"),
        ("timestamp", "1970-02-30T00:00:00Z", "INVALID_PUBLISHED_UTC"),
    ],
)
def test_rule_profile_and_excluded_units_reject_whole_instrument_carrier(field, value, reason):
    values = [event("instrument", "update", row=0), event("instrument", "update", row=1)]
    values[1]["observed_fields"][field] = value
    events, parents = carrier(values)
    assert_rejected(mapped(events, parents), events, reason, 1)


def test_source_order_then_field_order_decides_the_primary_causal_row():
    first, second = event(row=0, price="0"), event(row=1, price="0")
    second["receive_timestamp"] = "1970-02-30T00:00:00Z"
    events, parents = carrier([first, second])
    assert_rejected(mapped(events, parents), events, "NONPOSITIVE_PRICE", 0)
    value = event("instrument", "update")
    value["observed_fields"].update(tickSize="1", minNotional="0")
    events, parents = carrier([value])
    assert_rejected(mapped(events, parents), events, "RULE_PROFILE_VALUE_MISMATCH", 0)


def test_exact_original_line_bytes_and_global_ordinals_are_not_reserialized_or_renumbered():
    events, parents = carrier([event()], source_base=9999, parent_base=99998)
    original = json.dumps(event(), ensure_ascii=False, indent=1).encode() + b"\n"
    # A DTO line is one physical LF record; whitespace inside that record is legal.
    original = original.replace(b"\n ", b" ").replace(b"\n}", b" }")
    events = (DtoLine(events[0].ordinal, original),)
    result = mapped(events, parents)
    value = document(result.draft_records[0])
    assert value["source_rows"] == [source_ref(events[0])]
    assert value["source_rows"][0]["event_sha256"] != hashlib.sha256(canonical(event())).hexdigest()
    assert [r["record_ordinal"] for r in value["parent_disposition_refs"]] == [99998, 99999]


@pytest.mark.parametrize(
    "mutation,code",
    [
        ("empty_parent", "SOURCE_TOPOLOGY_FAILURE"),
        ("row_before_line", "SOURCE_TOPOLOGY_FAILURE"),
        ("second_line", "SOURCE_TOPOLOGY_FAILURE"),
        ("parent_ordinal_gap", "SOURCE_TOPOLOGY_FAILURE"),
        ("event_ordinal_gap", "SOURCE_TOPOLOGY_FAILURE"),
        ("duplicate_source_row", "SOURCE_TOPOLOGY_FAILURE"),
        ("parent_row_gap", "SOURCE_TOPOLOGY_FAILURE"),
        ("carrier_conflict", "SOURCE_TOPOLOGY_FAILURE"),
        ("missing_applied", "SOURCE_JOIN_FAILURE"),
        ("unmatched_applied", "SOURCE_JOIN_FAILURE"),
        ("nonapplied_has_atom", "SOURCE_JOIN_FAILURE"),
        ("nonparsed_line_has_atom", "SOURCE_JOIN_FAILURE"),
    ],
)
def test_structural_topology_and_exact_joins_refuse_before_any_representation(mutation, code):
    values = [event(row=0, price="0"), event(row=1)]
    events, parents = carrier(values)
    if mutation == "empty_parent":
        parents = ()
    elif mutation == "row_before_line":
        parents = parents[1:]
    elif mutation == "second_line":
        parents = (parents[0], DtoLine(32, canonical(parent())), parents[2])
    elif mutation == "parent_ordinal_gap":
        parents = (parents[0], DtoLine(33, parents[1].raw), DtoLine(34, parents[2].raw))
    elif mutation == "event_ordinal_gap":
        events = (events[0], DtoLine(13, events[1].raw))
    elif mutation == "duplicate_source_row":
        events = (events[0], DtoLine(12, canonical(event(row=0))))
    elif mutation == "parent_row_gap":
        parents = (*parents[:2], DtoLine(33, canonical(parent("row", "applied", 2))))
    elif mutation == "carrier_conflict":
        value = event(row=1)
        value["origin"]["line_sha256"] = "c" * 64
        events = (events[0], DtoLine(12, canonical(value)))
    elif mutation == "missing_applied":
        parents = parents[:2]
    elif mutation == "unmatched_applied":
        events = events[:1]
    elif mutation == "nonapplied_has_atom":
        parents = (*parents[:2], DtoLine(33, canonical(parent("row", "filtered_symbol", 1))))
    elif mutation == "nonparsed_line_has_atom":
        parents = (DtoLine(31, canonical(parent(status="control"))), *parents[1:])
    with pytest.raises(ActualCarrierValidationError) as captured:
        mapped(events, parents)
    assert captured.value.code == code
    assert str(captured.value) == code


@pytest.mark.parametrize(
    "mutation",
    [
        "synthetic_schema",
        "legacy_schema",
        "unknown",
        "nested_unknown",
        "missing",
        "null",
        "bool_coordinate",
        "negative_zero",
        "float_coordinate",
        "exponent_coordinate",
        "nan_coordinate",
        "infinite_coordinate",
        "overflow_coordinate",
        "duplicate",
        "bom",
        "cr",
        "blank",
        "missing_lf",
        "two_records",
        "utf8",
        "malformed_tail",
        "noncanonical_ratio",
        "zero_denominator",
        "nonreduced_zero",
        "bool_flag",
        "conflict_without_duplicate",
        "wrong_new_trade",
        "wrong_grid",
        "half_native_pair",
        "wrong_primary",
        "unsupported_origin",
        "depth17",
    ],
)
def test_closed_schema_framing_and_source_relations_refuse_without_echo(mutation):
    value = event("trade", "insert")
    secret = "PRIVATE_UNTRUSTED_KEY_DO_NOT_ECHO"
    if mutation == "synthetic_schema":
        value["schema"] = "tickwitness.synthetic-spot-source-event.v2"
    elif mutation == "legacy_schema":
        value["schema"] = "legacy.normalized.v1"
    elif mutation == "unknown":
        value[secret] = secret
    elif mutation == "nested_unknown":
        value["origin"][secret] = secret
    elif mutation == "missing":
        del value["receive_timestamp"]
    elif mutation == "null":
        value["receive_timestamp"] = None
    elif mutation == "bool_coordinate":
        value["origin"]["row_index"] = False
    elif mutation == "noncanonical_ratio":
        value["quantity_btc"] = {"numerator": "03", "denominator": "100000000"}
    elif mutation == "zero_denominator":
        value["quantity_btc"]["denominator"] = "0"
    elif mutation == "nonreduced_zero":
        value["quantity_btc"] = {"numerator": "0", "denominator": "2"}
    elif mutation == "bool_flag":
        value["new_trade"] = 1
    elif mutation == "conflict_without_duplicate":
        value["conflicting_trade_id"] = True
    elif mutation == "wrong_new_trade":
        value["new_trade"] = False
    elif mutation == "wrong_grid":
        value["order_grid_integral"] = True
    elif mutation == "half_native_pair":
        value["exchange_timestamp"] = EPOCH
    elif mutation == "wrong_primary":
        value.update(
            exchange_primary_time=EPOCH,
            exchange_primary_time_ns="0",
            exchange_primary_time_field="timestamp",
        )
    elif mutation == "unsupported_origin":
        value["origin"]["raw_path"] = "../private.ndjson"
    elif mutation == "depth17":
        nested = secret
        for _ in range(17):
            nested = [nested]
        value[secret] = nested
    _events, parents = carrier([event("trade", "insert")])
    raw = canonical(value)
    if mutation in {
        "negative_zero",
        "float_coordinate",
        "exponent_coordinate",
        "nan_coordinate",
        "infinite_coordinate",
        "overflow_coordinate",
    }:
        token = {
            "negative_zero": b"-0",
            "float_coordinate": b"0.0",
            "exponent_coordinate": b"0e0",
            "nan_coordinate": b"NaN",
            "infinite_coordinate": b"Infinity",
            "overflow_coordinate": b"9223372036854775808",
        }[mutation]
        raw = raw.replace(b'"row_index":0', b'"row_index":' + token)
    elif mutation == "duplicate":
        raw = raw.replace(b'"symbol":', b'"symbol":"' + secret.encode() + b'","symbol":')
    elif mutation == "bom":
        raw = b"\xef\xbb\xbf" + raw
    elif mutation == "cr":
        raw = raw[:-1] + b"\r\n"
    elif mutation == "blank":
        raw = b"\n"
    elif mutation == "missing_lf":
        raw = raw[:-1]
    elif mutation == "two_records":
        raw += raw
    elif mutation == "utf8":
        raw = b"\xff\n"
    elif mutation == "malformed_tail":
        raw = raw[:-2] + b",\n"
    with pytest.raises(ActualCarrierValidationError) as captured:
        mapped((DtoLine(11, raw),), parents)
    assert captured.value.code == "SOURCE_SCHEMA_FAILURE"
    assert str(captured.value) == "SOURCE_SCHEMA_FAILURE"
    assert secret not in str(captured.value)


@pytest.mark.parametrize("ordinal", [True, -1, 1.0])
def test_dto_line_constructor_does_not_coerce_coordinates(ordinal):
    with pytest.raises(ActualCarrierValidationError, match="^INVALID_CONTEXT$"):
        DtoLine(ordinal, b"{}\n")


@pytest.mark.parametrize("raw", [bytearray(b"{}\n"), memoryview(b"{}\n"), "{}\n"])
def test_dto_line_constructor_requires_immutable_bytes(raw):
    with pytest.raises(ActualCarrierValidationError, match="^INVALID_CONTEXT$"):
        DtoLine(0, raw)


@pytest.mark.parametrize("field,value", [("source", 10000), ("parent", 100000)])
def test_role_specific_global_ordinal_caps_are_not_rebased(field, value):
    events, parents = carrier([event()])
    if field == "source":
        events = (DtoLine(value, events[0].raw),)
    else:
        parents = tuple(DtoLine(value + i, line.raw) for i, line in enumerate(parents))
    with pytest.raises(ActualCarrierValidationError, match="^SOURCE_LIMIT$"):
        mapped(events, parents)


@pytest.mark.parametrize("profile", ["", "bad/profile", "x" * 129, None, True])
def test_profile_is_only_strict_internal_context_and_never_arbitrary_input(profile):
    events, parents = carrier([event()])
    with pytest.raises(ActualCarrierValidationError, match="^INVALID_CONTEXT$"):
        map_actual_carrier(events, parents, source_profile_semantics_id=profile)


@pytest.mark.parametrize("segment", [-1, True, 1.0, 1 << 63])
def test_segment_context_is_nonnegative_int64_without_coercion(segment):
    events, parents = carrier(line_status="disconnect")
    with pytest.raises(ActualCarrierValidationError, match="^INVALID_CONTEXT$"):
        mapped(events, parents, segment_before=segment)


def test_disconnect_cannot_overflow_the_local_segment_counter():
    events, parents = carrier(line_status="disconnect")
    with pytest.raises(ActualCarrierValidationError, match="^SOURCE_LIMIT$"):
        mapped(events, parents, segment_before=(1 << 63) - 1)


def test_source_record_limit_refuses_before_parsing_or_truncating():
    _events, parents = carrier([event()])
    with pytest.raises(ActualCarrierValidationError, match="^SOURCE_LIMIT$"):
        mapped((DtoLine(11, b" " * (2 * 1024 * 1024 + 1)),), parents)


def test_oversized_atomic_control_is_rejected_instead_of_split_or_name_truncated():
    value = parent(status="control")
    value["uninterpreted_fields"] = ["\U0001f680" * 180000]
    # A valid UTF-8 source record fits2MiB; canonical ASCII output needs>2MiB.
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
    assert len(raw) < 2 * 1024 * 1024
    parents = (DtoLine(31, raw),)
    assert_rejected(mapped((), parents), (), "CONTROL_RECORD_LIMIT", None)


def test_real_oversized_book_draft_rejects_all_5000_atoms_without_splitting_or_losing_joins():
    count = 5000
    rows = tuple(range(count))
    events, parents = carrier([event(row=row) for row in rows], source_base=0, parent_base=0)
    # Fixed authored count, ordinary valid source grammar and original global ordinals.
    assert len(events) == count
    assert len(parents) == count + 1
    assert sum(len(line.raw) for line in events) < 8 * 1024 * 1024
    assert sum(len(line.raw) for line in parents) < 16 * 1024 * 1024
    assert all(len(line.raw) < 2 * 1024 * 1024 for line in (*events, *parents))
    # An independent expected-payload/reference/clock encoding establishes why this
    # single atomic draft cannot fit; production mapping never chooses the count.
    expected_draft_bytes = canonical(draft(book_payload(rows), events, parents))
    assert len(expected_draft_bytes) > 2 * 1024 * 1024
    result = mapped(events, parents)
    assert result.status == "REJECTED_CARRIER"
    assert result.reason_code == "CARRIER_PRODUCT_LIMIT"
    assert result.causal_source_row_index == 0
    assert result.draft_records == ()
    assert len(result.atom_links) == count
    for raw, source, applied in zip(result.atom_links, events, parents[1:], strict=True):
        assert document(raw) == {
            "format_id": "tickwitness.internal.actual-carrier-link.v1",
            "entry_kind": "SOURCE_ATOM",
            "source_group": GROUP,
            "source_event_ref": source_ref(source),
            "parent_row_ref": parent_ref(applied),
            "disposition": "REJECTED_WITH_REASON",
            "reason_code": "CARRIER_PRODUCT_LIMIT",
            "causal_source_row_index": 0,
            "draft_record_index": None,
            "source_flags": None,
        }
    link = document(result.carrier_link)
    assert link["disposition"] == "REJECTED_CARRIER"
    assert link["draft_record_indices"] == []
    assert link["reason_code"] == "CARRIER_PRODUCT_LIMIT"
    assert link["causal_source_row_index"] == 0
    assert link["parent_ref"] == parent_ref(parents[0])
    assert link["parent_rows"] == {"first_ordinal": 1, "count": count}
    assert link["row_accounting"] == {
        "rows": count,
        "applied": count,
        "filtered_symbol": 0,
        "unsupported": 0,
        "atomic_not_applied": 0,
        "other_reason": 0,
    }


def test_inputs_and_results_are_immutable_and_never_claim_operation_level_qualification():
    value = event()
    events, parents = carrier([value])
    before = (events, parents, copy.deepcopy(value))
    result = mapped(events, parents)
    assert (events, parents, value) == before
    with pytest.raises(FrozenInstanceError):
        events[0].ordinal = 99
    with pytest.raises(FrozenInstanceError):
        result.status = "COMPLETE"
    assert type(result.draft_records) is tuple
    assert type(result.atom_links) is tuple
    changed = document(result.draft_records[0])
    changed["payload"]["rows"].clear()
    assert len(document(result.draft_records[0])["payload"]["rows"]) == 1
    for forbidden in ("completion", "manifest", "observation_id", "derivation_id", "commit", "ack"):
        assert not hasattr(result, forbidden)
        assert forbidden not in document(result.draft_records[0])


def test_pure_domain_mapping_acquires_no_file_process_network_or_database_authority(monkeypatch):
    events, parents = carrier([event()])
    expected = canonical(draft(book_payload(), events, parents))

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Pure carrier mapping attempted external authority")

    for target, name in (
        (builtins, "open"),
        (Path, "open"),
        (os, "open"),
        (subprocess, "Popen"),
        (subprocess, "run"),
        (socket, "socket"),
        (socket, "create_connection"),
        (sqlite3, "connect"),
    ):
        monkeypatch.setattr(target, name, forbidden)
    assert mapped(events, parents).draft_records == (expected,)
