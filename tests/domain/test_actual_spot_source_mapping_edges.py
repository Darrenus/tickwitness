"""Exact edges of the source grammar, the frozen field order and the declared byte limits."""

import json

import pytest
from test_actual_spot_source_mapping import (
    EPOCH,
    GROUP,
    assert_rejected,
    canonical,
    carrier,
    document,
    draft,
    event,
    mapped,
    parent,
    ratio,
    source_ref,
)

from tickwitness.domain.data_evidence import actual_spot_source_mapping
from tickwitness.domain.data_evidence.actual_spot_source_mapping import (
    ActualCarrierValidationError,
    DtoLine,
)

IMPOSSIBLE_DAY = "1970-02-30T00:00:00Z"
BOOK, RULE = ("book", "partial"), ("instrument", "update")


def native(field, lexeme, ns):
    name = {"timestamp": "exchange_timestamp", "transactTime": "exchange_transact_time"}[field]
    return {
        name: lexeme,
        f"{name}_ns": ns,
        "exchange_primary_time": lexeme,
        "exchange_primary_time_ns": ns,
        "exchange_primary_time_field": field,
    }


def one_row(kind="book", action="partial", **changes):
    return carrier([{**event(kind, action), **changes}])


def one_control(**changes):
    return (), (DtoLine(0, canonical({**parent(status="control"), **changes})),)


def outcome(events, parents):
    try:
        result = mapped(events, parents)
    except ActualCarrierValidationError as error:
        return error.code
    return result.reason_code or result.status


@pytest.mark.parametrize(
    "lexeme,ns",
    [("1970-01-01T00:00:00.5Z", "500000000"), ("1970-01-01T00:00:00.012Z", "12000000")],
)
def test_short_fraction_of_a_second_is_padded_on_the_right(lexeme, ns):
    result = mapped(*one_row(receive_timestamp=lexeme, receive_timestamp_ns=ns))
    assert result.status == "MAPPED_CARRIER"
    assert document(result.draft_records[0])["clocks"]["receive_utc_ns"] == ns


@pytest.mark.parametrize(
    "times",
    [
        native("timestamp", EPOCH, "1"),
        native("transactTime", EPOCH, "1"),
        native("transactTime", IMPOSSIBLE_DAY, "0"),
        native("transactTime", IMPOSSIBLE_DAY, "0") | native("timestamp", EPOCH, "0"),
    ],
    ids=["timestamp_ns", "transact_ns", "transact_day", "transact_day_beside_valid_timestamp"],
)
def test_every_published_native_time_must_be_a_real_instant_with_its_own_ns(times):
    events, parents = one_row(**times)
    assert_rejected(mapped(events, parents), events, "INVALID_PUBLISHED_UTC", 0)


def test_recorded_duplicate_without_conflict_keeps_both_flags_apart():
    result = mapped(*one_row("trade", "insert", duplicate_trade_id=True))
    assert document(result.atom_links[0])["source_flags"] == {
        "duplicate_trade_id": True,
        "conflicting_trade_id": False,
    }


@pytest.mark.parametrize(
    "family,changes,reason",
    [
        (BOOK, {"action": "update", "receive_timestamp": IMPOSSIBLE_DAY}, "MIXED_SOURCE_CARRIER"),
        (
            BOOK,
            {"receive_timestamp": "1970-01-01T00:00:00.0Z"}
            | native("timestamp", IMPOSSIBLE_DAY, "0"),
            "CARRIER_RECEIVE_TIME_MISMATCH",
        ),
        (
            BOOK,
            native("transactTime", IMPOSSIBLE_DAY, "0") | {"price": "0"},
            "INVALID_PUBLISHED_UTC",
        ),
        (BOOK, {"price": "0", "quantity_btc": ratio(7, 100_000_000)}, "NONPOSITIVE_PRICE"),
        (
            BOOK,
            {"quantity_btc": ratio(7, 100_000_000), "order_lot_ratio": ratio(7, 10_000)},
            "SOURCE_QUANTITY_MISMATCH",
        ),
        (
            RULE,
            {
                "observed_fields": {
                    "symbol": "XBT_USDT",
                    "minNotional": "1",
                    "timestamp": IMPOSSIBLE_DAY,
                }
            },
            "UNQUALIFIED_SOURCE_RULE_UNITS",
        ),
    ],
    ids=[
        "action_before_receive",
        "receive_before_timestamp",
        "transact_time_before_price",
        "price_before_quantity",
        "quantity_before_order_lot",
        "notional_before_rule_timestamp",
    ],
)
def test_earlier_field_of_the_frozen_order_names_the_reason(family, changes, reason):
    """The second row breaks both neighbours, the first row is sound."""
    events, parents = carrier([event(*family, row=0), event(*family, row=1) | changes])
    assert_rejected(mapped(events, parents), events, reason, 1)


@pytest.mark.parametrize(
    "last,beyond",
    [
        (
            one_control(uninterpreted_fields=["a", "b"]),
            one_control(uninterpreted_fields=["b", "a"]),
        ),
        (
            one_control(origin={**GROUP, "raw_path": "raw-09.ndjson", "row_index": None}),
            one_control(origin={**GROUP, "raw_path": "raw-10.ndjson", "row_index": None}),
        ),
        (
            one_row("trade", "insert", trade_id="\U0001f680" * 256),
            one_row("trade", "insert", trade_id="x" * 257),
        ),
    ],
    ids=["sorted_names", "ten_raw_files", "trade_id_code_points"],
)
def test_source_grammar_is_exact_at_its_edge(last, beyond):
    assert outcome(*last) == "MAPPED_CARRIER"
    assert outcome(*beyond) == "SOURCE_SCHEMA_FAILURE"


@pytest.mark.parametrize("sign", ["", "-"])
def test_source_ns_of_21_digits_is_judged_as_a_time_and_of_22_as_a_broken_schema(sign):
    assert outcome(*one_row(receive_timestamp_ns=sign + "9" * 21)) == "INVALID_PUBLISHED_UTC"
    assert outcome(*one_row(receive_timestamp_ns=sign + "9" * 22)) == "SOURCE_SCHEMA_FAILURE"


@pytest.mark.parametrize("levels,reaches_parser", [(16, True), (17, False)])
def test_json_parser_never_reads_more_than_sixteen_levels(monkeypatch, levels, reaches_parser):
    parse, texts = json.loads, []

    def recorded(text, **options):
        texts.append(text)
        return parse(text, **options)

    monkeypatch.setattr(json, "loads", recorded)
    nested = b'{"a":' + b"[" * (levels - 1) + b"]" * (levels - 1) + b"}\n"
    assert outcome((), (DtoLine(0, nested),)) == "SOURCE_SCHEMA_FAILURE"
    assert bool(texts) is reaches_parser


def filled(lines, size):
    """Spread trailing blanks over the original lines until together they have this size."""
    share, rest = divmod(size, len(lines))
    sizes = [share + rest] + [share] * (len(lines) - 1)
    return tuple(
        DtoLine(line.ordinal, line.raw[:-1] + b" " * (wanted - len(line.raw)) + b"\n")
        for line, wanted in zip(lines, sizes, strict=True)
    )


@pytest.mark.parametrize("extra,expected", [(0, "MAPPED_CARRIER"), (1, "SOURCE_LIMIT")])
@pytest.mark.parametrize(
    "role,rows,limit",
    [
        ("source", 1, 2_097_152),
        ("source", 8, 8_388_608),
        ("parent", 0, 2_097_152),
        ("parent", 8, 16_777_216),
    ],
    ids=["source_line", "source_lines", "parent_line", "parent_lines"],
)
def test_input_byte_limits_are_inclusive(role, rows, limit, extra, expected):
    events, parents = carrier([event(row=row) for row in range(rows)])
    if role == "source":
        events = filled(events, limit + extra)
    else:
        parents = filled(parents, limit + extra)
    assert outcome(events, parents) == expected


def control_with_draft(length):
    events, parents = one_control(uninterpreted_fields=["a" * length])
    payload = {
        "variant": "source_control",
        "parent_status": "control",
        "scope": "UNKNOWN",
        "recorded_table": None,
        "recorded_action": None,
        "uninterpreted_field_names": ["a" * length],
        "native_payload_state": "NOT_RECORDED",
        "state_effect": "UNKNOWN",
    }
    return events, parents, canonical(draft(payload, events, parents))


def test_one_draft_record_may_fill_but_not_exceed_two_mebibytes():
    length = 1 + 2_097_152 - len(control_with_draft(1)[2])
    events, parents, expected = control_with_draft(length)
    assert len(expected) == 2_097_152
    assert mapped(events, parents).draft_records == (expected,)
    assert outcome(*control_with_draft(length + 1)[:2]) == "CONTROL_RECORD_LIMIT"


def test_all_drafts_of_one_carrier_share_an_inclusive_byte_limit(monkeypatch):
    assert actual_spot_source_mapping._OUTPUT_BYTES == 16_777_216
    products = {
        "tickSize": "price_tick_USDT_per_BTC",
        "lotSize": "order_lot_BTC",
        "minOrderQty": "order_minimum_BTC",
        "underlyingToPositionMultiplier": "native_amount_BTC_multiplier",
        "minNotional": "min_notional_USDT",
    }
    observed = {"symbol": "XBT_USDT"} | dict.fromkeys(products)
    events, parents = carrier(
        [event("instrument", "update", row) | {"observed_fields": observed} for row in range(2)]
    )
    expected = tuple(
        canonical(
            draft(
                {
                    "variant": "instrument_rule",
                    "source_row_index": row,
                    "source_action": "update",
                    "action_state": "RECORDED",
                    "rules": [
                        {
                            "name": name,
                            "value": None,
                            "knowledge": "UNKNOWN",
                            "effective_at_ns": None,
                            "effective_coverage": "UNKNOWN",
                            "evidence_refs": [source_ref(events[row])],
                        }
                        for name in products.values()
                    ],
                    "current_scope_validity": "UNKNOWN",
                    "asof_qualification": "UNKNOWN",
                },
                events[row : row + 1],
                (parents[0], parents[1 + row]),
            )
        )
        for row in range(2)
    )
    size = sum(map(len, expected))
    monkeypatch.setattr(actual_spot_source_mapping, "_OUTPUT_BYTES", size)
    assert mapped(events, parents).draft_records == expected
    monkeypatch.setattr(actual_spot_source_mapping, "_OUTPUT_BYTES", size - 1)
    assert outcome(events, parents) == "CARRIER_PRODUCT_LIMIT"
