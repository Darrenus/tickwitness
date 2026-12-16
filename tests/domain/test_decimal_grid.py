"""Exact independent rational oracles and bounded decimal sample identity."""

import hashlib
import json
from fractions import Fraction

import pytest

from tickwitness.domain.data_evidence.decimal_grid import (
    MAX_GRID_COUNT,
    MAX_GRID_SAMPLES,
    MAX_SAMPLES_BYTES,
    DecimalGridSamples,
    DecimalGridValidationError,
    build_decimal_grid_samples,
    canonical_grid_json,
    inspect_decimal_grid_values,
)
from tickwitness.domain.data_evidence.units import build_unit_declaration


def declaration(**changes):
    return build_unit_declaration(
        json.dumps(
            {
                "schema_version": 1,
                "format_id": "tickwitness.unit-declaration.v1",
                "instrument": "BTC-USDT",
                "base_currency": "BTC",
                "quote_currency": "USDT",
                "price_increment": "0.005",
                "quantity_increment": "0.0001",
                "base_unit": "0.00000001",
                "quote_unit": "0.00000001",
                **changes,
            }
        ).encode()
    )


def raw_samples(pairs=None, **changes):
    return json.dumps(
        {
            "schema_version": 1,
            "format_id": "tickwitness.decimal-grid-samples.v1",
            "samples": [{"price": "99.995", "quantity": "0.0003"}] if pairs is None else pairs,
            **changes,
        }
    ).encode()


def report(pairs, **increments):
    return inspect_decimal_grid_values(
        build_decimal_grid_samples(raw_samples(pairs)), declaration(**increments)
    )


@pytest.mark.parametrize(
    ("price", "quantity", "price_step", "quantity_step"),
    [
        ("99.995", "0.0003", "0.005", "0.0001"),
        ("99.999", "0.00035", "0.005", "0.0001"),
        ("100.000", "0.0000", "0.005", "0.0001"),
        ("1", "7", "3", "2"),
        ("0.000000000000000001", "0", "0.000000000000000001", "1"),
        ("9999999999999999999999999999", "1", "0.000000000000000001", "3"),
        ("9223372036854775807", "9223372036854775808", "1", "1"),
        ("9223372036854775807.1", "0", "1", "1"),
    ],
)
def test_every_scalar_matches_independent_fraction_oracle(
    price, quantity, price_step, quantity_step
):
    observed = report(
        [{"price": price, "quantity": quantity}],
        price_increment=price_step,
        quantity_increment=quantity_step,
    )
    findings = 0
    for label, literal, increment in (
        ("price", price, price_step),
        ("quantity", quantity, quantity_step),
    ):
        expected = Fraction(literal) / Fraction(increment)
        scalar = observed["results"][0][label]
        assert scalar["value"] == literal
        assert scalar["ratio_numerator"] == str(expected.numerator)
        assert scalar["ratio_denominator"] == str(expected.denominator)
        if expected.denominator != 1:
            status = "non_integral_grid"
        elif expected.numerator > MAX_GRID_COUNT:
            status = "grid_count_out_of_range"
        else:
            status = "representable"
        assert scalar["status"] == status
        assert scalar["integer_count"] == (
            str(expected.numerator) if status == "representable" else None
        )
        findings += status != "representable"
    assert observed["finding_count"] == findings
    assert observed["status"] == ("not_representable" if findings else "representable")


def test_complete_order_zero_reduction_and_finding_count_count_scalars():
    observed = report(
        [
            {"price": "99.995", "quantity": "0.0003"},
            {"price": "99.999", "quantity": "0.00035"},
            {"price": "100", "quantity": "0.0000"},
        ]
    )
    assert observed["sample_count"] == 3
    assert observed["scalar_check_count"] == 6
    assert observed["finding_count"] == 2
    assert [item["sample_index"] for item in observed["results"]] == [0, 1, 2]
    assert observed["results"][0]["price"]["integer_count"] == "19999"
    assert observed["results"][0]["quantity"]["integer_count"] == "3"
    zero = observed["results"][2]["quantity"]
    assert zero == {
        "value": "0.0000",
        "status": "representable",
        "integer_count": "0",
        "ratio_numerator": "0",
        "ratio_denominator": "1",
    }


@pytest.mark.parametrize("count", [MAX_GRID_COUNT - 1, MAX_GRID_COUNT, MAX_GRID_COUNT + 1])
def test_signed_int64_exact_boundary(count):
    observed = report(
        [{"price": str(count), "quantity": "0"}],
        price_increment="1",
        quantity_increment="1",
    )["results"][0]["price"]
    assert observed["integer_count"] == (str(count) if count <= MAX_GRID_COUNT else None)
    assert observed["status"] == (
        "representable" if count <= MAX_GRID_COUNT else "grid_count_out_of_range"
    )


def test_remainder_precedes_overflow_without_rounding():
    scalar = report([{"price": "9223372036854775807.1", "quantity": "0"}], price_increment="1")[
        "results"
    ][0]["price"]
    assert scalar["status"] == "non_integral_grid"
    assert scalar["integer_count"] is None
    assert scalar["ratio_numerator"] == "92233720368547758071"
    assert scalar["ratio_denominator"] == "10"


@pytest.mark.parametrize(
    "literal",
    [
        "",
        "01",
        "-1",
        "+1",
        "1e2",
        "1E2",
        ".1",
        "1.",
        " 1",
        "1 ",
        "1,000",
        "1_000",
        "\uff11",
        "\u0661",
        "1\n",
        "NaN",
        "Infinity",
        "12345678901234567890123456789",
        "1.0000000000000000000",
    ],
)
@pytest.mark.parametrize("field", ["price", "quantity"])
def test_unsigned_ascii_original_literal_limits(literal, field):
    pair = {"price": "1", "quantity": "0"}
    pair[field] = literal
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(raw_samples([pair]))


@pytest.mark.parametrize("value", [None, True, False, 1, 1.0, [], {}])
@pytest.mark.parametrize("field", ["price", "quantity"])
def test_decimal_fields_are_exact_strings(value, field):
    pair = {"price": "1", "quantity": "0"}
    pair[field] = value
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(raw_samples([pair]))


@pytest.mark.parametrize("literal", ["0", "0.0", "0.000000000000000000"])
def test_price_zero_refuses_whole_request_but_quantity_zero_is_numeric(literal):
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(raw_samples([{"price": literal, "quantity": "1"}]))
    observed = report([{"price": "1", "quantity": literal}])
    assert observed["results"][0]["quantity"]["integer_count"] == "0"


def test_canonical_identity_preserves_literals_and_order_but_not_json_spelling():
    first = raw_samples([{"price": "1", "quantity": "0"}, {"price": "2", "quantity": "0"}])
    original = build_decimal_grid_samples(first)
    escaped = first.replace(b'"1"', b'"\\u0031"')
    reordered_keys = json.dumps(json.loads(first), sort_keys=True, indent=2).encode()
    assert original == build_decimal_grid_samples(escaped)
    assert original == build_decimal_grid_samples(reordered_keys)
    assert hashlib.sha256(original.canonical_bytes).hexdigest() == original.samples_id
    changed_literal = build_decimal_grid_samples(first.replace(b'"1"', b'"1.0"'))
    assert changed_literal.samples_id != original.samples_id
    reverse = build_decimal_grid_samples(
        raw_samples([{"price": "2", "quantity": "0"}, {"price": "1", "quantity": "0"}])
    )
    assert reverse.samples_id != original.samples_id
    fresh = original.document
    fresh["samples"].clear()
    assert len(original.document["samples"]) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": True},
        {"schema_version": 1.0},
        {"schema_version": 2},
        {"format_id": "future"},
        {"samples": []},
        {"samples": {}},
        {"samples": [True]},
        {"samples": [{"price": "1"}]},
        {"samples": [{"price": "1", "quantity": "0", "source_verified": True}]},
        {"extra": False},
    ],
)
def test_closed_sample_schema(changes):
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(raw_samples(**changes))


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[]",
        b"null",
        b"true",
        b"\xff",
        b'{"schema_version":1,"schema_version":1,"format_id":"x","samples":[]}',
        b'{"schema_version":1,"format_id":"tickwitness.decimal-grid-samples.v1",'
        b'"samples":[{"price":"1","price":"2","quantity":"0"}]}',
        b'{"schema_version":1,"format_id":NaN,"samples":[]}',
        b'{"schema_version":1,"format_id":Infinity,"samples":[]}',
        b'{"schema_version":1e0,"format_id":"x","samples":[]}',
        b'{"unknown":' + b"[" * 20 + b"0" + b"]" * 20 + b"}",
        b'{"unknown":' + b"[" * 1200 + b"0" + b"]" * 1200 + b"}",
        b'{"schema_version":' + b"1" * 5000 + b"}",
    ],
)
def test_malformed_bounded_json_refuses_without_partial_samples(raw):
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(raw)


def test_full_sample_and_byte_limits_are_inclusive_without_truncation():
    pairs = [{"price": "1", "quantity": "0"} for _ in range(MAX_GRID_SAMPLES)]
    checked = build_decimal_grid_samples(raw_samples(pairs))
    observed = inspect_decimal_grid_values(checked, declaration())
    assert observed["sample_count"] == 128
    assert len(observed["results"]) == 128
    assert observed["scalar_check_count"] == 256
    assert observed["results"][-1]["sample_index"] == 127
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(raw_samples(pairs + pairs[:1]))
    compact = canonical_grid_json(json.loads(raw_samples()))
    at_limit = compact + b" " * (MAX_SAMPLES_BYTES - len(compact))
    assert build_decimal_grid_samples(at_limit) == build_decimal_grid_samples(compact)
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(at_limit + b" ")


@pytest.mark.parametrize("raw", [bytearray(b"{}"), "{}", None])
def test_bytes_type_is_not_coerced(raw):
    with pytest.raises(DecimalGridValidationError):
        build_decimal_grid_samples(raw)


def test_rejects_forged_samples_and_requires_exact_public_value_objects():
    checked = build_decimal_grid_samples(raw_samples())
    with pytest.raises(DecimalGridValidationError):
        DecimalGridSamples("0" * 64, checked.canonical_bytes)
    with pytest.raises(DecimalGridValidationError):
        DecimalGridSamples(checked.samples_id, raw_samples())
    with pytest.raises(DecimalGridValidationError):
        inspect_decimal_grid_values(checked, declaration().document)
    with pytest.raises(DecimalGridValidationError):
        inspect_decimal_grid_values(checked.document, declaration())
    object.__setattr__(checked, "samples_id", "0" * 64)
    with pytest.raises(DecimalGridValidationError):
        inspect_decimal_grid_values(checked, declaration())


def test_revalidates_the_public_declaration_value_object_before_document_use():
    checked = declaration()
    object.__setattr__(checked, "declaration_id", "0" * 64)
    with pytest.raises(DecimalGridValidationError):
        inspect_decimal_grid_values(build_decimal_grid_samples(raw_samples()), checked)


def test_valid_28_digits_and_18_fractional_digits_are_not_silently_trimmed():
    samples = build_decimal_grid_samples(
        raw_samples(
            [{"price": "1234567890.123456789012345678", "quantity": "0.000000000000000000"}]
        )
    )
    observed = inspect_decimal_grid_values(samples, declaration())
    assert observed["results"][0]["price"]["value"] == "1234567890.123456789012345678"
    assert observed["results"][0]["quantity"]["value"] == "0.000000000000000000"
