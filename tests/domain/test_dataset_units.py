"""Conditional amount representation: exact arithmetic, complete counting, strict boundaries."""

import hashlib
import json
from dataclasses import FrozenInstanceError
from typing import cast

import pytest

from tickwitness.domain.data_evidence.units import (
    MAX_AMOUNT_ITEMS,
    MAX_DECLARATION_BYTES,
    MAX_INSPECTION_DATA_BYTES,
    MAX_UNIT_COUNT,
    UnitDeclaration,
    UnitInspectionValidationError,
    build_unit_declaration,
    inspect_unit_representation,
)


def declaration(**changes: object) -> bytes:
    return json.dumps(
        {
            "schema_version": 1,
            "format_id": "tickwitness.unit-declaration.v1",
            "instrument": "BTC-USDT",
            "base_currency": "BTC",
            "quote_currency": "USDT",
            "price_increment": "1",
            "quantity_increment": "1",
            "base_unit": "1",
            "quote_unit": "1",
            **changes,
        },
        ensure_ascii=False,
    ).encode()


def row(kind: str, sequence: int = 1, **changes: object) -> dict[str, object]:
    common: dict[str, object] = {
        "schema_version": 1,
        "type": kind,
        "source": "original-synthetic",
        "instrument": "BTC-USDT",
        "session": "unit-fixture",
        "capture_seq": sequence,
        "event_time_ns": sequence,
        "receive_time_ns": sequence + 1,
    }
    if kind == "trade":
        common.update(
            trade_id=f"trade-{sequence}", price_ticks=1, quantity_lots=1, aggressor_side="buy"
        )
    elif kind == "snapshot":
        common.update(last_sequence=sequence, bids=[[1, 1]], asks=[])
    else:
        common.update(first_sequence=sequence, last_sequence=sequence, bids=[[1, 0]], asks=[])
    return {**common, **changes}


def encoded(*records: dict[str, object]) -> bytes:
    return b"".join(
        json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        + b"\n"
        for record in records
    )


def inspect(data: bytes, **changes: object) -> dict[str, object]:
    return inspect_unit_representation(data, build_unit_declaration(declaration(**changes)))


def findings(report: dict[str, object]) -> list[dict[str, object]]:
    return cast("list[dict[str, object]]", report["findings"])


def test_equivalent_decimal_spellings_have_one_immutable_canonical_identity() -> None:
    first = build_unit_declaration(declaration(price_increment="0.00500", base_unit="0.01000"))
    other = build_unit_declaration(declaration(price_increment="0.005", base_unit="0.01"))
    assert first == other
    assert first.declaration_id == hashlib.sha256(first.canonical_bytes).hexdigest()
    document = first.document
    document["price_increment"] = "999"
    assert first.document["price_increment"] == "0.005"
    with pytest.raises(FrozenInstanceError):
        first.declaration_id = "0" * 64
    with pytest.raises(UnitInspectionValidationError):
        UnitDeclaration("0" * 64, first.canonical_bytes)
    with pytest.raises(UnitInspectionValidationError):
        UnitDeclaration(hashlib.sha256(declaration()).hexdigest(), declaration())


@pytest.mark.parametrize(
    "field", ["price_increment", "quantity_increment", "base_unit", "quote_unit"]
)
@pytest.mark.parametrize(
    "value",
    [
        True,
        1,
        1.0,
        None,
        [],
        {},
        "0",
        "-1",
        "+1",
        "1e-8",
        "NaN",
        "Infinity",
        ".1",
        "1.",
        "01",
        " 1",
        "1 ",
        "\u0661",
        "1.0000000000000000000",
        "12345678901.000000000000000000",
    ],
)
def test_decimal_grammar_type_and_pre_normalization_limits_refuse(
    field: str, value: object
) -> None:
    with pytest.raises(UnitInspectionValidationError):
        build_unit_declaration(declaration(**{field: value}))


@pytest.mark.parametrize("value", ["1", "0.1", "0.000000000000000001", "1.000000000000000000"])
def test_currency_unit_quanta_accept_the_closed_precision_range(value: str) -> None:
    assert build_unit_declaration(declaration(base_unit=value, quote_unit=value)).document


@pytest.mark.parametrize("value", ["10", "0.03", "0.0000000000000000001"])
def test_currency_units_cannot_be_arbitrary_increments(value: str) -> None:
    with pytest.raises(UnitInspectionValidationError):
        build_unit_declaration(declaration(base_unit=value))


def test_increment_allows_exact_28_digits_and_non_power_grids() -> None:
    value = "1234567890.123456789012345678"
    assert (
        build_unit_declaration(declaration(price_increment=value)).document["price_increment"]
        == value
    )
    report = inspect(
        encoded(row("trade")),
        price_increment="0.025",
        quantity_increment="0.04",
        base_unit="0.01",
        quote_unit="0.001",
    )
    assert report["status"] == "representable"
    assert report["scalar_check_count"] == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", True),
        ("schema_version", 1.0),
        ("schema_version", 2),
        ("format_id", "other"),
        ("instrument", ""),
        ("instrument", " BTC-USDT"),
        ("instrument", "BTC-USDT\n"),
        ("instrument", "A\u0085B"),
        ("instrument", "😀" * 33),
        ("instrument", "A\ud800B"),
        ("base_currency", "btc"),
        ("base_currency", "1BTC"),
        ("base_currency", "B_TC"),
        ("base_currency", "\uff22TC"),
        ("base_currency", "ABCDEFGHIJKLM"),
        ("base_currency", "USDT"),
        ("quote_currency", True),
    ],
)
def test_declaration_labels_versions_and_utf8_byte_boundaries_refuse(
    field: str, value: object
) -> None:
    if value == "A\ud800B":
        raw = declaration().replace(b'"BTC-USDT"', b'"A\\ud800B"')
    else:
        raw = declaration(**{field: value})
    with pytest.raises(UnitInspectionValidationError):
        build_unit_declaration(raw)


@pytest.mark.parametrize("instrument", ["😀" * 32, "BTC USDT"])
def test_instrument_uses_bytes_not_ascii_or_character_count(instrument: str) -> None:
    assert (
        build_unit_declaration(declaration(instrument=instrument)).document["instrument"]
        == instrument
    )


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[]",
        b"null",
        b"true",
        b"\xff",
        b"\xef\xbb\xbf{}",
        b'{"schema_version":1,"schema_version":1}',
        b'{"schema_version":NaN}',
        b'{"schema_version":1.0}',
        b'{"schema_version":' + b"[" * 2000 + b"0" + b"]" * 2000 + b"}",
        bytearray(b"{}"),
        None,
    ],
)
def test_hostile_json_and_non_bytes_are_typed_refusals(raw: bytes) -> None:
    with pytest.raises(UnitInspectionValidationError):
        build_unit_declaration(raw)


def test_closed_fields_and_exact_declaration_byte_cap() -> None:
    raw = declaration()
    for changed in (
        json.loads(raw) | {"unknown": "1"},
        {k: v for k, v in json.loads(raw).items() if k != "base_unit"},
    ):
        with pytest.raises(UnitInspectionValidationError):
            build_unit_declaration(json.dumps(changed).encode())
    exact = b" " * (MAX_DECLARATION_BYTES - len(raw)) + raw
    assert build_unit_declaration(exact) == build_unit_declaration(raw)
    with pytest.raises(UnitInspectionValidationError):
        build_unit_declaration(b" " + exact)


def test_quantities_and_notionals_use_the_complete_product_not_increment_alone() -> None:
    report = inspect(
        encoded(row("trade", quantity_lots=2)), price_increment="0.005", quote_unit="0.01"
    )
    assert report["status"] == "representable"
    assert (
        inspect(
            encoded(row("trade", quantity_lots=2)),
            quantity_increment="0.005",
            base_unit="0.01",
            quote_unit="0.01",
        )["status"]
        == "representable"
    )
    single = inspect(
        encoded(row("trade")), quantity_increment="0.005", base_unit="0.01", quote_unit="0.01"
    )
    assert [r["unit_ratio_denominator"] for r in findings(single)] == ["2", "2"]


@pytest.mark.parametrize(
    "increment,numerator,denominator",
    [
        ("0.49", "49", "100"),
        ("0.50", "1", "2"),
        ("0.51", "51", "100"),
        ("1.50", "3", "2"),
    ],
)
def test_subunits_are_reduced_rationals_without_any_rounded_substitute(
    increment: str,
    numerator: str,
    denominator: str,
) -> None:
    report = inspect(encoded(row("trade")), quantity_increment=increment)
    assert report["status"] == "not_representable"
    assert report["finding_count"] == 2
    for finding in findings(report):
        assert finding["reason"] == "non_integral_units"
        assert finding["unit_ratio_numerator"] == numerator
        assert finding["unit_ratio_denominator"] == denominator
        assert set(finding) == {
            "record_line",
            "capture_seq",
            "event_type",
            "field",
            "level_index",
            "measure",
            "reason",
            "unit_ratio_numerator",
            "unit_ratio_denominator",
        }


def test_delta_zero_deletion_and_empty_books_are_not_order_admission() -> None:
    report = inspect(
        encoded(row("snapshot", bids=[], asks=[]), row("delta", 2)), quantity_increment="0.49"
    )
    assert report["status"] == "representable"
    assert (report["record_count"], report["amount_item_count"], report["scalar_check_count"]) == (
        2,
        1,
        2,
    )
    empty = inspect(encoded(row("snapshot", bids=[], asks=[])))
    assert empty["amount_item_count"] == empty["scalar_check_count"] == empty["finding_count"] == 0
    for record in (row("snapshot", bids=[[1, 0]]), row("trade", quantity_lots=0)):
        with pytest.raises(UnitInspectionValidationError):
            inspect(encoded(record))


def test_signed64_boundary_reduction_and_overflow_are_exact() -> None:
    maximum = MAX_UNIT_COUNT
    assert inspect(encoded(row("trade", quantity_lots=maximum)))["status"] == "representable"
    assert (
        inspect(
            encoded(row("trade", price_ticks=10**18, quantity_lots=maximum)),
            price_increment="0.000000000000000001",
        )["status"]
        == "representable"
    )
    overflow = inspect(encoded(row("trade", price_ticks=2, quantity_lots=maximum)))
    assert [
        (r["measure"], r["reason"], r["unit_ratio_numerator"], r["unit_ratio_denominator"])
        for r in findings(overflow)
    ] == [("quote_notional", "units_out_of_range", str(2 * maximum), "1")]
    non_integral = inspect(encoded(row("trade", quantity_lots=maximum)), quantity_increment="1.5")
    assert [r["reason"] for r in findings(non_integral)] == ["non_integral_units"] * 2
    assert [r["unit_ratio_numerator"] for r in findings(non_integral)] == [str(3 * maximum)] * 2


def test_record_array_and_scalar_order_are_preserved_across_streams() -> None:
    report = inspect(
        encoded(
            row("snapshot", bids=[[5, 1], [2, 1]], asks=[[9, 1], [1, 1]]),
            row("trade", 2, price_ticks=3),
            row(
                "trade", 1, source="second-source", session="other", price_ticks=2, quantity_lots=2
            ),
        ),
        quantity_increment="0.5",
    )
    assert (
        report["record_count"],
        report["stream_count"],
        report["amount_item_count"],
        report["scalar_check_count"],
        report["finding_count"],
    ) == (3, 2, 6, 12, 9)
    assert [
        (f["record_line"], f["field"], f["level_index"], f["measure"]) for f in findings(report)
    ] == [
        (1, "bids", 0, "base_quantity"),
        (1, "bids", 0, "quote_notional"),
        (1, "bids", 1, "base_quantity"),
        (1, "asks", 0, "base_quantity"),
        (1, "asks", 0, "quote_notional"),
        (1, "asks", 1, "base_quantity"),
        (1, "asks", 1, "quote_notional"),
        (2, "trade", None, "base_quantity"),
        (2, "trade", None, "quote_notional"),
    ]


def test_accepted_duplicates_stale_records_and_unknown_clock_still_count_every_amount() -> None:
    duplicate = row("snapshot", receive_time_ns=None)
    report = inspect(encoded(duplicate, duplicate), quantity_increment="0.5")
    assert (report["record_count"], report["amount_item_count"], report["finding_count"]) == (
        2,
        2,
        4,
    )
    stale = inspect(
        encoded(
            row("snapshot", last_sequence=10),
            row("delta", 2, first_sequence=11, last_sequence=11, bids=[[1, 2]]),
            row("delta", 3, first_sequence=5, last_sequence=6, bids=[[1, 1]]),
        ),
        quantity_increment="0.5",
    )
    assert stale["amount_item_count"] == 3
    assert [r["record_line"] for r in findings(stale)] == [1, 1, 3, 3]


@pytest.mark.parametrize("items", [32, 33, 80])
def test_first_64_is_only_a_sample_and_never_the_total_scan_limit(items: int) -> None:
    report = inspect(
        encoded(row("snapshot", bids=[[i, 1] for i in range(1, items + 1)])),
        price_increment="2",
        quantity_increment="0.49",
    )
    assert report["amount_item_count"] == items
    assert report["scalar_check_count"] == 2 * items
    # price increment 2 with tick multiple 50 can make quote units integral.
    expected = items + sum(1 for price in range(1, items + 1) if price % 50 != 0)
    assert report["finding_count"] == expected
    assert len(findings(report)) == min(expected, 64)
    assert report["findings_sample_truncated"] is (expected > 64)


def test_65_findings_truncate_only_the_sample_after_the_first_64() -> None:
    report = inspect(
        encoded(row("snapshot", bids=[[i, 1] for i in (*range(1, 33), 50)])),
        price_increment="2",
        quantity_increment="0.49",
    )
    assert report["finding_count"] == 65
    assert len(findings(report)) == 64
    assert report["findings_sample_truncated"] is True
    assert findings(report)[-1]["level_index"] == 31


def test_full_sample_cannot_hide_a_late_instrument_mismatch_or_quarantine() -> None:
    first = row("snapshot", bids=[[i, 1] for i in range(1, 40)])
    with pytest.raises(UnitInspectionValidationError, match="instrument"):
        inspect(encoded(first, row("trade", 2, instrument="OTHER")), quantity_increment="0.49")
    with pytest.raises(UnitInspectionValidationError, match="accepted"):
        inspect(
            encoded(first, row("delta", 2, first_sequence=3, last_sequence=3)),
            quantity_increment="0.49",
        )


@pytest.mark.parametrize("data", [b"", b"not json\n", b"{}\n", b"\xff\n", b"[]\n"])
def test_malformed_and_noncanonical_data_refuse_atomically(data: bytes) -> None:
    with pytest.raises(UnitInspectionValidationError):
        inspect(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": True},
        {"price_ticks": 1.0},
        {"quantity_lots": True},
        {"price_ticks": MAX_UNIT_COUNT + 1},
        {"unknown": 1},
    ],
)
def test_old_normalized_shape_and_integer_contract_is_not_bypassed(
    changes: dict[str, object],
) -> None:
    with pytest.raises(UnitInspectionValidationError):
        inspect(encoded(row("trade", **changes)))


def test_a_forged_declaration_dto_cannot_bypass_validation() -> None:
    good = build_unit_declaration(declaration())
    object.__setattr__(good, "declaration_id", "0" * 64)
    with pytest.raises(UnitInspectionValidationError, match="identity"):
        inspect_unit_representation(encoded(row("trade")), good)


def test_original_normalized_line_byte_cap_still_applies() -> None:
    data = encoded(
        row(
            "snapshot",
            bids=[[MAX_UNIT_COUNT - i, MAX_UNIT_COUNT] for i in range(1000)],
            asks=[[MAX_UNIT_COUNT - 1000 - i, MAX_UNIT_COUNT] for i in range(1000)],
        )
    )
    assert 65_536 < len(data) < MAX_INSPECTION_DATA_BYTES
    with pytest.raises(UnitInspectionValidationError, match="max_line_bytes"):
        inspect(data)


def test_noncanonical_input_is_not_silently_repaired() -> None:
    data = encoded(row("trade"))
    for changed in (
        data[:-1],
        data.replace(b"\n", b"\r\n"),
        json.dumps(row("trade")).encode() + b"\n",
    ):
        with pytest.raises(UnitInspectionValidationError, match="canonical"):
            inspect(changed)


def test_record_and_level_limits_are_fixed_without_caller_overrides() -> None:
    data = encoded(*(row("trade", i) for i in range(1, 10_001)))
    assert inspect(data)["record_count"] == 10_000
    with pytest.raises(UnitInspectionValidationError, match="max_records"):
        inspect(data + encoded(row("trade", 10_001)))
    accepted = inspect(encoded(row("snapshot", bids=[[i, 1] for i in range(1, 1001)])))
    assert accepted["amount_item_count"] == 1000
    with pytest.raises(UnitInspectionValidationError, match="max_levels"):
        inspect(encoded(row("snapshot", bids=[[i, 1] for i in range(1, 1002)])))


def test_100000_amount_items_mean_200000_checks_and_findings_not_an_early_success() -> None:
    records = [
        row(
            "snapshot",
            i,
            bids=[[price, 1] for price in range(1, 1001)],
            asks=[[price, 1] for price in range(1001, 2001)],
        )
        for i in range(1, 51)
    ]
    data = encoded(*records)
    report = inspect(data, price_increment="0.000000000000000001", quantity_increment="0.49")
    assert report["amount_item_count"] == MAX_AMOUNT_ITEMS
    assert report["scalar_check_count"] == report["finding_count"] == 200_000
    assert len(findings(report)) == 64
    assert report["findings_sample_truncated"] is True
    with pytest.raises(UnitInspectionValidationError, match="amount items"):
        inspect(data + encoded(row("trade", 51)))


def _sized_trade(sequence: int, desired: int | None = None) -> bytes:
    record = row("trade", sequence, source="s", session="r", trade_id=f"{sequence:05d}")
    minimum = len(encoded(record))
    extra = 761 if desired is None else desired - minimum
    assert 0 <= extra <= 761
    for key, maximum in (("source", 255), ("session", 255), ("trade_id", 251)):
        used = min(extra, maximum)
        record[key] = cast("str", record[key]) + "x" * used
        extra -= used
    assert extra == 0
    return encoded(record)


def test_exact_8mib_canonical_dataset_is_inspected_and_plus_one_byte_refuses() -> None:
    chunks: list[bytes] = []
    used = 0
    sequence = 1
    while used + len(_sized_trade(sequence)) <= MAX_INSPECTION_DATA_BYTES:
        chunk = _sized_trade(sequence)
        chunks.append(chunk)
        used += len(chunk)
        sequence += 1
    used -= len(chunks.pop())
    sequence -= 1
    remaining = MAX_INSPECTION_DATA_BYTES - used
    second_min = len(
        encoded(row("trade", sequence + 1, source="s", session="r", trade_id=f"{sequence + 1:05d}"))
    )
    first_size = min(len(_sized_trade(sequence)), remaining - second_min)
    chunks.extend(
        (_sized_trade(sequence, first_size), _sized_trade(sequence + 1, remaining - first_size))
    )
    data = b"".join(chunks)
    assert len(data) == MAX_INSPECTION_DATA_BYTES
    assert inspect(data)["status"] == "representable"
    with pytest.raises(UnitInspectionValidationError, match="8 MiB"):
        inspect(data + b"\n")
