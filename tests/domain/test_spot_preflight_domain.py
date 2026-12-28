"""Synthetic occurrence accounting, exact independent unit oracles and whole-input refusals."""

import hashlib
import json
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest

from tickwitness.domain.data_evidence.spot_preflight import (
    CONTRACT_SHA256,
    MAX_REQUEST_BYTES,
    MAX_RESULT_BYTES,
    PREFLIGHT_CONTRACT_SHA256,
    RECEIPT_FORMAT_ID,
    REQUEST_FORMAT_ID,
    SpotPreflightValidationError,
    inspect_spot_fixture,
)


def ratio(numerator, denominator=1):
    return {"numerator": str(numerator), "denominator": str(denominator)}


def carrier(offset=0, line=1, **changes):
    return {
        "raw_sha256": "a" * 64,
        "raw_path": "synthetic-fixture.ndjson",
        "byte_offset": offset,
        "byte_length": 100,
        "line_number": line,
        "line_sha256": f"{line:064x}",
        **changes,
    }


def atom(ordinal=1, *, kind="book", origin=None, row=None, **changes):
    return {
        "ordinal": ordinal,
        "event_sha256": "b" * 64,
        "carrier": carrier() if origin is None else deepcopy(origin),
        "row_index": ordinal * 2 + 1 if row is None else row,
        "kind": kind,
        "action": "insert" if kind == "new_trade" else "partial",
        "vendor_utc_ns": "0",
        "price": None if kind == "instrument_rule" else ratio(1, 2),
        "base_quantity": None if kind == "instrument_rule" else ratio(1, 100_000_000),
        "native_amount": None if kind == "instrument_rule" else ratio(1),
        **changes,
    }


def group(ordinals, kind="book_batch", reason=None):
    return {"class": kind, "source_ordinals": ordinals, "rejection_reason": reason}


def fixture(items=None, mappings=None, controls=None, **changes):
    items = [atom()] if items is None else items
    return {
        "schema_version": 1,
        "format_id": REQUEST_FORMAT_ID,
        "contract_sha256": CONTRACT_SHA256,
        "preflight_contract_sha256": PREFLIGHT_CONTRACT_SHA256,
        "source_role": "synthetic",
        "case_id": "original-row-gap",
        "atoms": items,
        "groups": [group(list(range(1, len(items) + 1)))] if mappings is None else mappings,
        "opaque_controls": [] if controls is None else controls,
        **changes,
    }


def encoded(document):
    return json.dumps(document, ensure_ascii=False).encode()


def checked(document):
    return inspect_spot_fixture(encoded(document))


def expect_refused(document, code=None):
    with pytest.raises(SpotPreflightValidationError) as caught:
        checked(document)
    if code is not None:
        assert caught.value.code == code
    assert str(caught.value).isascii()
    assert len(str(caught.value)) < 600
    return caught.value


def test_half_quote_unit_and_order_lot_are_distinct_exact_findings():
    document = fixture([atom(row=5)])
    before = deepcopy(document)
    raw = encoded(document)
    result = inspect_spot_fixture(raw)
    units = result["unit_inspection"]
    assert result["format_id"] == RECEIPT_FORMAT_ID
    assert result["status"] == "COMPLETED"
    assert result["request_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["contract_sha256"] == CONTRACT_SHA256
    assert result["preflight_contract_sha256"] == PREFLIGHT_CONTRACT_SHA256
    assert units["predicate_checks"] == 5
    assert units["findings_total"] == 2
    assert units["findings_sample_truncated"] is False
    assert [
        (f["predicate"], f["ratio_numerator"], f["ratio_denominator"]) for f in units["findings"]
    ] == [
        ("order_quantity_lot_observation", "1", "10000"),
        ("quote_money_quantum", "1", "2"),
    ]
    assert units["findings"][0]["classification"] == "ORDER_GRID_OBSERVATION_ONLY"
    assert result["counts"]["proposed_records"] == 1
    assert result["gates"]["data_ready"] is False
    assert result["gates"]["research_execution"] == "NOT_ADMITTED"
    profile_bytes = (
        Path(__file__).resolve().parents[2] / "research/contracts/spot-synthetic-preflight-v1.json"
    ).read_bytes()
    assert hashlib.sha256(profile_bytes).hexdigest() == (
        "25d950241ab0cf5129c2a457eb85ffa56ddadee3de97b0bc722fdfb8032605c1"
    )
    expected_gates = json.loads(profile_bytes)["fixed_gates"]
    assert result["gates"].keys() == expected_gates.keys()
    for name, expected in expected_gates.items():
        assert type(result["gates"][name]) is type(expected)
        assert result["gates"][name] == expected
    assert document == before


def test_parent_and_probe_pin_are_independent_exact_contract_identities():
    result = checked(fixture())
    assert result["contract_sha256"] == (
        "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61"
    )
    assert result["preflight_contract_sha256"] == (
        "25d950241ab0cf5129c2a457eb85ffa56ddadee3de97b0bc722fdfb8032605c1"
    )
    assert result["contract_sha256"] != result["preflight_contract_sha256"]


def test_order_lot_remainder_alone_preserves_representable_market_quantity():
    result = checked(fixture([atom(price=ratio(1))]))
    assert result["status"] == "COMPLETED"
    assert result["counts"]["accounted_atoms"] == 1
    assert result["unit_inspection"]["findings_total"] == 1
    assert result["unit_inspection"]["findings"][0]["predicate"] == (
        "order_quantity_lot_observation"
    )
    assert result["gates"]["executable"] is False


def test_multiplier_is_applied_once_and_signed_integral_mismatch_still_fails():
    correct = checked(fixture())["unit_inspection"]["predicate_failure_counts"]
    assert correct["native_multiplier_once"] == 0
    doubled = checked(fixture([atom(base_quantity=ratio(1, 10_000_000_000_000_000))]))
    first = doubled["unit_inspection"]["findings"][0]
    assert (first["ratio_numerator"], first["ratio_denominator"]) == ("99999999", "100000000")
    negative = checked(fixture([atom(native_amount=ratio(0))]))
    first = negative["unit_inspection"]["findings"][0]
    assert first["predicate"] == "native_multiplier_once"
    assert (first["ratio_numerator"], first["ratio_denominator"]) == ("-1", "1")


def test_complete_atomic_book_preserves_row_gaps_and_repeated_content_hashes():
    document = fixture(
        [
            atom(index + 1, row=row, base_quantity=ratio(1, 10_000), native_amount=ratio(10_000))
            for index, row in enumerate([1, 5, 9])
        ]
    )
    result = checked(document)
    assert result["counts"]["atoms"] == result["counts"]["accounted_atoms"] == 3
    assert result["counts"]["groups"] == result["counts"]["proposed_records"] == 1
    assert result["counts"]["unique_carriers"] == 1
    assert result["unit_inspection"]["predicate_checks"] == 15
    assert result["unit_inspection"]["status"] == "NO_FINDINGS"
    assert result["unit_inspection"]["findings"] == []


def test_rejected_book_still_checks_every_priced_occurrence():
    result = checked(
        fixture(
            [atom(index + 1) for index in range(3)],
            [group([1, 2, 3], "rejected", "FIXTURE_REJECTION")],
        )
    )
    assert result["partition_status"] == "COMPLETE_ACCOUNTING_WITH_REJECTIONS"
    assert result["counts"]["rejected_atoms"] == 3
    assert result["counts"]["proposed_records"] == 0
    assert result["unit_inspection"]["predicate_checks"] == 15
    assert result["unit_inspection"]["findings_total"] == 6
    assert [f["atom_ordinal"] for f in result["unit_inspection"]["findings"]] == [1, 1, 2, 2, 3, 3]


def test_seed_instrument_and_controls_never_become_new_trades_or_state_proof():
    items = [
        atom(1, row=1),
        atom(2, row=5),
        atom(3, kind="new_trade", origin=carrier(100, 2)),
        atom(4, kind="historical_trade_seed", origin=carrier(200, 3)),
        atom(5, kind="instrument_rule", origin=carrier(300, 4), row=7),
        atom(6, kind="instrument_rule", origin=carrier(300, 4), row=7),
    ]
    mappings = [
        group([1, 2]),
        group([3], "new_trade"),
        group([4], "historical_trade_seed"),
        group([5], "instrument_rule"),
        group([6], "instrument_rule"),
    ]
    controls = [
        {"parent_index": 0, "carrier": carrier(), "vendor_utc_ns": "0"},
        {"parent_index": 9, "carrier": carrier(), "vendor_utc_ns": None},
        {"parent_index": 12, "carrier": carrier(400, 5), "vendor_utc_ns": None},
    ]
    result = checked(fixture(items, mappings, controls))
    assert result["counts"]["source_atom_kind_counts"] == {
        "book": 2,
        "new_trade": 1,
        "historical_trade_seed": 1,
        "instrument_rule": 2,
    }
    assert result["counts"]["proposed_records"] == 5
    assert result["counts"]["opaque_controls"] == 3
    assert result["counts"]["unique_carriers"] == 5
    assert result["unit_inspection"]["predicate_checks"] == 20
    for name in ("source_integrity", "source_rights"):
        assert result["gates"][name] == "NOT_CHECKED"
    for name in ("state_reconstruction", "utc_knowledge", "historical_execution"):
        assert result["gates"][name] == "NOT_EVALUABLE"
    assert result["gates"]["native_roundtrip"] == "NOT_PERFORMED"
    assert result["gates"]["model"] == "PAUSED"
    assert result["gates"]["M1"] == "DISABLED"


def test_instrument_only_has_no_vacuous_unit_pass():
    result = checked(
        fixture(
            [atom(1, kind="instrument_rule", row=5), atom(2, kind="instrument_rule", row=5)],
            [group([1], "instrument_rule"), group([2], "instrument_rule")],
        )
    )
    assert result["unit_inspection"] == {
        "status": "NO_APPLICABLE_PRICED_ATOMS",
        "predicate_checks": 0,
        "findings_total": 0,
        "findings_sample_truncated": False,
        "predicate_failure_counts": {
            "native_multiplier_once": 0,
            "price_tick": 0,
            "market_quantity_quantum": 0,
            "order_quantity_lot_observation": 0,
            "quote_money_quantum": 0,
        },
        "findings": [],
    }
    assert result["gates"]["executable"] is False


def test_zero_book_quantity_has_five_checks_without_zero_division_or_settlement():
    result = checked(fixture([atom(base_quantity=ratio(0), native_amount=ratio(0))]))
    assert result["unit_inspection"]["predicate_checks"] == 5
    assert result["unit_inspection"]["status"] == "NO_FINDINGS"
    assert result["gates"]["native_called"] is False
    assert result["gates"]["research_execution"] == "NOT_ADMITTED"


@pytest.mark.parametrize(
    ("price", "quantity", "native"),
    [
        (Fraction(1, 2), Fraction(1, 100_000_000), 1),
        (Fraction(3, 7), Fraction(17, 1_000_000_000), 2),
        (Fraction(10), Fraction(1, 10_000), 10_000),
        (Fraction(1, 2), Fraction(0), 0),
        (Fraction((1 << 256) - 1), Fraction((1 << 256) - 2, (1 << 256) - 1), 0),
        (Fraction(1, (1 << 256) - 1), Fraction(1, (1 << 256) - 1), 0),
    ],
)
def test_all_five_ratios_match_independent_closed_form_oracles(price, quantity, native):
    result = checked(
        fixture(
            [
                atom(
                    price=ratio(price.numerator, price.denominator),
                    base_quantity=ratio(quantity.numerator, quantity.denominator),
                    native_amount=ratio(native),
                )
            ]
        )
    )["unit_inspection"]
    expected = {
        "native_multiplier_once": native - quantity * 100_000_000,
        "price_tick": price * 2,
        "market_quantity_quantum": quantity * 100_000_000,
        "order_quantity_lot_observation": quantity * 10_000,
        "quote_money_quantum": price * quantity * 100_000_000,
    }
    failed = {
        name: Fraction(value)
        for name, value in expected.items()
        if (value != 0 if name == "native_multiplier_once" else value.denominator != 1)
    }
    assert result["findings_total"] == len(failed)
    assert result["predicate_checks"] == 5
    assert [f["predicate"] for f in result["findings"]] == list(failed)
    for finding in result["findings"]:
        value = failed[finding["predicate"]]
        assert (finding["ratio_numerator"], finding["ratio_denominator"]) == (
            str(value.numerator),
            str(value.denominator),
        )


@pytest.mark.parametrize(
    ("count", "total", "truncated"), [(16, 32, False), (17, 34, True), (256, 512, True)]
)
def test_sampling_preserves_complete_totals_and_first_32_traversal_order(count, total, truncated):
    raw = encoded(fixture([atom(index + 1) for index in range(count)]))
    assert len(raw) <= MAX_REQUEST_BYTES
    result = inspect_spot_fixture(raw)
    units = result["unit_inspection"]
    assert units["findings_total"] == total
    assert units["findings_sample_truncated"] is truncated
    assert units["predicate_checks"] == 5 * count
    assert len(units["findings"]) == 32
    assert units["findings"][-1]["atom_ordinal"] == 16
    assert units["findings"][-1]["predicate"] == "quote_money_quantum"
    assert len(json.dumps(result, separators=(",", ":")).encode()) <= MAX_RESULT_BYTES


def test_raw_request_whitespace_changes_identity_and_gate_mutation_cannot_affect_next_call():
    raw = encoded(fixture())
    first = inspect_spot_fixture(raw)
    second = inspect_spot_fixture(raw + b"\n ")
    assert first["request_sha256"] != second["request_sha256"]
    assert first["unit_inspection"] == second["unit_inspection"]
    first["gates"]["data_ready"] = True
    first["counts"]["atoms"] = 0
    again = inspect_spot_fixture(raw)
    assert again["gates"]["data_ready"] is False
    assert again["counts"]["atoms"] == 1


def test_logical_carrier_file_is_never_opened(monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("pure preflight attempted filesystem access")

    monkeypatch.setattr("builtins.open", forbidden)
    assert inspect_spot_fixture(encoded(fixture()))["status"] == "COMPLETED"


def test_exact_request_size_is_accepted_and_first_excess_byte_refuses():
    raw = encoded(fixture())
    padded = raw + b" " * (MAX_REQUEST_BYTES - len(raw))
    assert inspect_spot_fixture(padded)["request_sha256"] == hashlib.sha256(padded).hexdigest()
    with pytest.raises(SpotPreflightValidationError, match="INPUT_TOO_LARGE"):
        inspect_spot_fixture(padded + b" ")


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b"", "INVALID_INPUT_BYTES"),
        (bytearray(b"{}"), "INVALID_INPUT_BYTES"),
        (b"\xff", "INVALID_UTF8"),
        (b"\xef\xbb\xbf{}", "BOM_NOT_ALLOWED"),
        (b"{", "INVALID_JSON"),
        (b"[]", "INVALID_TYPE_OR_VALUE"),
        (b'{"schema_version":1,"schema_version":1}', "DUPLICATE_FIELD"),
        (b'{"schema_version":1.0}', "JSON_FLOAT_NOT_ALLOWED"),
        (b'{"schema_version":1e0}', "JSON_FLOAT_NOT_ALLOWED"),
        (b'{"schema_version":NaN}', "JSON_FLOAT_NOT_ALLOWED"),
        (b'{"schema_version":Infinity}', "JSON_FLOAT_NOT_ALLOWED"),
        (b'{"schema_version":-Infinity}', "JSON_FLOAT_NOT_ALLOWED"),
        (b'{"schema_version":-0}', "JSON_INTEGER_LIMIT"),
        (b'{"schema_version":-1}', "JSON_INTEGER_LIMIT"),
        (b'{"schema_version":10000000000000000000}', "JSON_INTEGER_LIMIT"),
        (b'{"case_id":"\\ud800"}', "INVALID_UTF8"),
    ],
)
def test_strict_json_rejects_before_domain_traversal(raw, code):
    with pytest.raises(SpotPreflightValidationError) as caught:
        inspect_spot_fixture(raw)
    assert caught.value.code == code


@pytest.mark.parametrize(
    ("levels", "code"), [(15, "UNKNOWN_OR_MISSING_FIELD"), (16, "JSON_DEPTH_LIMIT")]
)
def test_depth_boundary_counts_root_zero(levels, code):
    nested = 0
    for _ in range(levels):
        nested = [nested]
    expect_refused(fixture(unrecognized=nested), code)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", True),
        ("schema_version", "1"),
        ("format_id", "tickwitness.spot-observations.v1"),
        ("format_id", "tickwitness.normalized-events.v1"),
        ("contract_sha256", "0" * 64),
        ("preflight_contract_sha256", "0" * 64),
        ("source_role", "actual"),
    ],
)
def test_header_cannot_alias_another_format_source_or_contract(field, value):
    error = expect_refused(fixture(**{field: value}), "UNSUPPORTED_VERSION_OR_CONTRACT")
    assert error.field_pointer == "/" + field


@pytest.mark.parametrize(
    "field", ["ordinal", "row_index", "carrier", "price", "base_quantity", "native_amount"]
)
def test_bool_is_not_an_atom_number_or_nested_model(field):
    expect_refused(fixture([atom(**{field: True})]))


@pytest.mark.parametrize("target", ["request", "atom", "carrier", "rational", "group", "control"])
@pytest.mark.parametrize("change", ["missing", "extra"])
def test_every_nested_object_is_closed(target, change):
    document = fixture(controls=[{"parent_index": 0, "carrier": carrier(), "vendor_utc_ns": None}])
    rows = {
        "request": document,
        "atom": document["atoms"][0],
        "carrier": document["atoms"][0]["carrier"],
        "rational": document["atoms"][0]["price"],
        "group": document["groups"][0],
        "control": document["opaque_controls"][0],
    }
    row = rows[target]
    if change == "missing":
        row.pop(next(iter(row)))
    else:
        row["secret_payload_must_not_echo"] = "DO_NOT_ECHO"
    error = expect_refused(document, "UNKNOWN_OR_MISSING_FIELD")
    assert "DO_NOT_ECHO" not in str(error)
    assert "secret_payload_must_not_echo" not in str(error)


@pytest.mark.parametrize(
    ("numerator", "denominator"),
    [
        ("-0", "1"),
        ("+1", "1"),
        ("01", "1"),
        (" 1", "1"),
        ("1", "0"),
        ("1", "-1"),
        ("1", "01"),
        ("2", "4"),
        ("0", "7"),
        (str(1 << 256), "1"),
        ("1", str(1 << 256)),
        ("1" * 1000, "1"),
        (True, "1"),
        ("1", False),
    ],
)
def test_rational_lexemes_bounds_and_gcd_refuse_without_silent_normalization(
    numerator, denominator
):
    expect_refused(
        fixture([atom(price={"numerator": numerator, "denominator": denominator})]),
        "INVALID_RATIONAL",
    )


@pytest.mark.parametrize(
    ("kind", "field", "value"),
    [
        ("book", "price", ratio(0)),
        ("book", "price", ratio(-1)),
        ("book", "base_quantity", ratio(-1)),
        ("book", "native_amount", ratio(-1)),
        ("book", "native_amount", ratio(1, 2)),
        ("new_trade", "base_quantity", ratio(0)),
        ("historical_trade_seed", "base_quantity", ratio(0)),
        ("instrument_rule", "price", ratio(1)),
        ("instrument_rule", "base_quantity", ratio(0)),
        ("instrument_rule", "native_amount", ratio(0)),
    ],
)
def test_kind_specific_numeric_constraints_are_input_errors(kind, field, value):
    expect_refused(fixture([atom(kind=kind, **{field: value})]), "INVALID_ATOM")


@pytest.mark.parametrize("value", ["-9223372036854775808", "0", "9223372036854775807"])
def test_signed_int64_utc_boundaries_are_exact_strings(value):
    assert checked(fixture([atom(vendor_utc_ns=value)]))["status"] == "COMPLETED"


@pytest.mark.parametrize(
    "value", ["-9223372036854775809", "9223372036854775808", "+0", "-0", "00", " 1", 1, True, None]
)
def test_utc_never_coerces_or_imputes(value):
    expect_refused(fixture([atom(vendor_utc_ns=value)]), "INVALID_TIMESTAMP")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("byte_offset", True),
        ("byte_length", 0),
        ("line_number", False),
        ("row_index", 9_999_999_999_999_999_999),
        ("raw_path", "raw-00.ndjson"),
        ("raw_sha256", "A" * 64),
    ],
)
def test_carrier_metadata_and_row_coordinates_have_strict_bounds(field, value):
    item = atom()
    if field == "row_index":
        item[field] = value
    else:
        item["carrier"][field] = value
    expect_refused(fixture([item]))


def test_int64_metadata_end_is_exact_and_overflow_refuses():
    maximum = (1 << 63) - 1
    item = atom(origin=carrier(maximum - 100, maximum), row=maximum)
    assert checked(fixture([item]))["counts"]["atoms"] == 1
    item["carrier"]["byte_offset"] += 1
    expect_refused(fixture([item]), "INVALID_CARRIER")


@pytest.mark.parametrize(
    "problem", ["return", "overlap", "line_order", "same_offset_conflict", "raw_identity", "time"]
)
def test_carrier_geometry_is_validated_without_reordering(problem):
    first, second = atom(1), atom(2, origin=carrier(100, 2))
    items = [first, second]
    if problem == "return":
        items.append(atom(3))
    elif problem == "overlap":
        second["carrier"]["byte_offset"] = 50
    elif problem == "line_order":
        second["carrier"]["line_number"] = 1
    elif problem == "same_offset_conflict":
        second["carrier"]["byte_offset"] = 0
    elif problem == "raw_identity":
        second["carrier"]["raw_sha256"] = "d" * 64
    else:
        second["carrier"] = carrier()
        second["vendor_utc_ns"] = "1"
    expect_refused(fixture(items), "CARRIER_CONFLICT_OR_ORDER")


@pytest.mark.parametrize("problem", ["row_equal", "row_backwards", "kind", "action"])
def test_same_carrier_atom_rows_and_single_message_identity_cannot_be_repaired(problem):
    first, second = atom(1, row=5), atom(2, row=7)
    if problem == "row_equal":
        second["row_index"] = 5
    elif problem == "row_backwards":
        second["row_index"] = 1
    elif problem == "kind":
        second = atom(2, kind="new_trade", row=7)
    else:
        second["action"] = "update"
    expect_refused(fixture([first, second]), "INVALID_ATOM")


def test_cross_carrier_utc_can_go_backwards_without_translation_or_state_claim():
    result = checked(
        fixture(
            [atom(1, vendor_utc_ns="100"), atom(2, origin=carrier(100, 2), vendor_utc_ns="0")],
            [group([1]), group([2])],
        )
    )
    assert result["gates"]["clock_translation_implemented"] is False
    assert result["gates"]["utc_knowledge"] == "NOT_EVALUABLE"


@pytest.mark.parametrize(
    "mappings",
    [
        [group([1]), group([2])],
        [group([1, 2], "new_trade")],
        [group([1], "rejected", "REJECTED_FIRST_HALF"), group([2])],
        [group([1]), group([2], "rejected", "REJECTED_SECOND_HALF")],
    ],
)
def test_book_carrier_is_one_atomic_group_including_rejected_mapping(mappings):
    expect_refused(fixture([atom(1), atom(2)], mappings), "NON_ATOMIC_GROUP")


@pytest.mark.parametrize("ordinals", [[1, 1], [2, 1], [1, 2, 2]])
def test_duplicate_or_permuted_partition_cannot_hide_tail(ordinals):
    expect_refused(fixture([atom(1), atom(2)], [group(ordinals)]), "PARTITION_MISMATCH")


def test_cross_carrier_group_and_nonbook_aggregation_refuse():
    expect_refused(
        fixture([atom(1), atom(2, origin=carrier(100, 2))], [group([1, 2])]),
        "NON_ATOMIC_GROUP",
    )
    expect_refused(
        fixture(
            [atom(1, kind="instrument_rule", row=5), atom(2, kind="instrument_rule", row=5)],
            [group([1, 2], "instrument_rule")],
        ),
        "NON_ATOMIC_GROUP",
    )


def test_missing_final_occurrence_and_invalid_final_row_never_return_partial_receipt():
    items = [atom(1, kind="new_trade"), atom(2, kind="new_trade", origin=carrier(100, 2))]
    expect_refused(fixture(items, [group([1], "new_trade")]), "PARTITION_MISMATCH")
    items[-1]["price"] = ratio(0)
    expect_refused(
        fixture(items, [group([1], "new_trade"), group([2], "new_trade")]), "INVALID_ATOM"
    )


@pytest.mark.parametrize(
    ("kind", "reason"),
    [("book_batch", "UNREQUESTED_TAG"), ("rejected", None), ("rejected", "lowercase")],
)
def test_rejection_reason_is_closed_and_never_implicit(kind, reason):
    expect_refused(fixture(mappings=[group([1], kind, reason)]))


@pytest.mark.parametrize(
    "problem",
    ["parent_duplicate", "parent_backwards", "carrier_backwards", "known_time_conflict"],
)
def test_opaque_controls_remain_unknown_but_must_have_consistent_coordinates(problem):
    controls = [
        {"parent_index": 1, "carrier": carrier(), "vendor_utc_ns": None},
        {"parent_index": 2, "carrier": carrier(100, 2), "vendor_utc_ns": None},
    ]
    code = "INVALID_CONTROL"
    if problem == "parent_duplicate":
        controls[1]["parent_index"] = 1
    elif problem == "parent_backwards":
        controls[1]["parent_index"] = 0
    elif problem == "carrier_backwards":
        controls[0]["carrier"], controls[1]["carrier"] = (
            controls[1]["carrier"],
            controls[0]["carrier"],
        )
        code = "CARRIER_CONFLICT_OR_ORDER"
    else:
        controls[0]["vendor_utc_ns"] = "1"
        code = "CARRIER_CONFLICT_OR_ORDER"
    expect_refused(fixture(controls=controls), code)


@pytest.mark.parametrize("field", ["atoms", "groups"])
def test_empty_or_257_item_collections_refuse(field):
    expect_refused(fixture(**{field: []}), "INVALID_TYPE_OR_VALUE")
    value = [atom(index + 1) for index in range(257)] if field == "atoms" else [group([1])] * 257
    expect_refused(fixture(**{field: value}), "INVALID_TYPE_OR_VALUE")


def test_control_limit_counts_every_unknown_without_creating_source_atoms():
    controls = [
        {"parent_index": index, "carrier": carrier(), "vendor_utc_ns": None} for index in range(256)
    ]
    result = checked(fixture(controls=controls))
    assert result["counts"]["opaque_controls"] == 256
    assert result["counts"]["atoms"] == result["counts"]["proposed_records"] == 1
    controls.append({"parent_index": 256, "carrier": carrier(), "vendor_utc_ns": None})
    expect_refused(fixture(controls=controls), "INVALID_TYPE_OR_VALUE")


def test_instrument_rows_may_repeat_but_cannot_go_backwards():
    expect_refused(
        fixture(
            [atom(1, kind="instrument_rule", row=5), atom(2, kind="instrument_rule", row=4)],
            [group([1], "instrument_rule"), group([2], "instrument_rule")],
        ),
        "INVALID_ATOM",
    )


def test_case_identifier_boundary_is_explicit():
    assert checked(fixture(case_id="a" * 64))["case_id"] == "a" * 64
    expect_refused(fixture(case_id="a" * 65), "INVALID_IDENTIFIER")


def test_error_does_not_reflect_sensitive_invalid_identifier():
    marker = "secret-token-must-not-echo\n\u202e"
    error = expect_refused(fixture(case_id=marker), "INVALID_IDENTIFIER")
    assert marker not in str(error)
    assert error.field_pointer == "/case_id"
