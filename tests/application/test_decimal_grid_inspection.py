"""Complete identified receipts, checksum limits and hostile receipt mutation."""

import hashlib
import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from tickwitness.application.decimal_grid_inspection import (
    MAX_GRID_RECEIPT_BYTES,
    DecimalGridInspection,
    inspect_decimal_grid,
)
from tickwitness.domain.data_evidence.decimal_grid import (
    DecimalGridValidationError,
    canonical_grid_json,
)
from tickwitness.domain.data_evidence.units import build_unit_declaration

DECLARATION = (
    Path(__file__).resolve().parents[2] / "examples/dataset-units/units.json"
).read_bytes()
FALSE_CLAIMS = (
    "source_metadata_verified",
    "clock_accuracy_verified",
    "order_rules_verified",
    "funding_verified",
    "fees_verified",
    "native_conversion_verified",
    "replay_qualified",
    "normalized_dataset_admitted",
)


def samples(pairs=None):
    return json.dumps(
        {
            "schema_version": 1,
            "format_id": "tickwitness.decimal-grid-samples.v1",
            "samples": (
                [
                    {"price": "99.995", "quantity": "0.0003"},
                    {"price": "99.999", "quantity": "0.00035"},
                    {"price": "100", "quantity": "0"},
                ]
                if pairs is None
                else pairs
            ),
        }
    ).encode()


def receipt():
    return inspect_decimal_grid(DECLARATION, samples())


def test_immutable_complete_receipt_reuses_declaration_without_promoting_authority():
    observed = receipt()
    row = observed.document
    assert len(row) == 21
    declaration = build_unit_declaration(DECLARATION)
    assert row["declaration_id"] == declaration.declaration_id
    assert row["declaration"] == declaration.document
    assert row["samples_input_sha256"] == hashlib.sha256(samples()).hexdigest()
    assert row["format_id"] == "tickwitness.decimal-grid-inspection.v1"
    assert row["sample_count"] == 3
    assert row["scalar_check_count"] == 6
    assert row["finding_count"] == 2
    assert row["status"] == "not_representable"
    assert row["input_basis"] == "caller_decimal_samples"
    assert row["unit_basis"] == "caller_declared"
    for label in FALSE_CLAIMS:
        assert row[label] is False
    assert DecimalGridInspection(observed.canonical_bytes) == observed
    row["results"][0]["price"]["integer_count"] = "bad"
    row["declaration"]["instrument"] = "CHANGED"
    assert observed.document["results"][0]["price"]["integer_count"] == "19999"
    assert observed.document["declaration"]["instrument"] == "BTC-USDT"
    with pytest.raises(FrozenInstanceError):
        observed.canonical_bytes = b"{}"


def test_raw_checksum_and_canonical_samples_identity_are_separate_observations():
    raw = samples()
    formatted = json.dumps(json.loads(raw), indent=2, sort_keys=True).encode()
    first = inspect_decimal_grid(DECLARATION, raw).document
    second = inspect_decimal_grid(DECLARATION, formatted).document
    assert first["samples_id"] == second["samples_id"]
    assert first["samples_input_sha256"] != second["samples_input_sha256"]
    assert second["samples_input_sha256"] == hashlib.sha256(formatted).hexdigest()
    changed = inspect_decimal_grid(DECLARATION, raw.replace(b'"99.995"', b'"99.9950"')).document
    assert changed["samples_id"] != first["samples_id"]
    assert changed["results"][0]["price"]["integer_count"] == "19999"


@pytest.mark.parametrize("claim", FALSE_CLAIMS)
@pytest.mark.parametrize("value", [True, 0, None, "false"])
def test_elevated_or_wrong_type_scope_claims_refuse(claim, value):
    document = receipt().document
    document[claim] = value
    with pytest.raises(DecimalGridValidationError):
        DecimalGridInspection(canonical_grid_json(document))


@pytest.mark.parametrize(
    "mutation",
    [
        "unknown_top",
        "unknown_scalar",
        "missing_top",
        "missing_scalar",
        "version_bool",
        "format",
        "count_bool",
        "count_wrong",
        "checks_wrong",
        "findings_wrong",
        "status",
        "index_bool",
        "index_wrong",
        "drop_result",
        "swap_results",
        "sample_identity",
        "declaration_identity",
        "declaration_change",
        "declaration_unnormalized",
        "fake_integer",
        "numeric_integer",
        "ratio_unreduced",
        "ratio_leading_zero",
        "ratio_false",
        "wrong_status",
        "zero_denominator",
        "zero_price",
        "unknown_pair",
        "scope_basis",
        "input_basis",
    ],
)
def test_receipt_recomputes_identities_order_types_and_every_scalar(mutation):
    row = receipt().document
    first = row["results"][0]
    price = first["price"]
    if mutation == "unknown_top":
        row["rounded"] = False
    elif mutation == "unknown_scalar":
        price["source_verified"] = True
    elif mutation == "missing_top":
        del row["status"]
    elif mutation == "missing_scalar":
        del price["ratio_denominator"]
    elif mutation == "version_bool":
        row["schema_version"] = True
    elif mutation == "format":
        row["format_id"] = "future"
    elif mutation == "count_bool":
        row["sample_count"] = True
    elif mutation == "count_wrong":
        row["sample_count"] = 2
    elif mutation == "checks_wrong":
        row["scalar_check_count"] = 5
    elif mutation == "findings_wrong":
        row["finding_count"] = 1
    elif mutation == "status":
        row["status"] = "representable"
    elif mutation == "index_bool":
        first["sample_index"] = False
    elif mutation == "index_wrong":
        first["sample_index"] = 1
    elif mutation == "drop_result":
        row["results"].pop()
    elif mutation == "swap_results":
        row["results"].reverse()
    elif mutation == "sample_identity":
        row["samples_id"] = "0" * 64
    elif mutation == "declaration_identity":
        row["declaration_id"] = "0" * 64
    elif mutation == "declaration_change":
        row["declaration"]["quote_currency"] = "USD"
    elif mutation == "declaration_unnormalized":
        row["declaration"]["price_increment"] = "0.0050"
        row["declaration_id"] = hashlib.sha256(canonical_grid_json(row["declaration"])).hexdigest()
    elif mutation == "fake_integer":
        price["integer_count"] = "20000"
    elif mutation == "numeric_integer":
        price["integer_count"] = 19999
    elif mutation == "ratio_unreduced":
        price["ratio_numerator"], price["ratio_denominator"] = "39998", "2"
    elif mutation == "ratio_leading_zero":
        price["ratio_numerator"] = "019999"
    elif mutation == "ratio_false":
        row["results"][2]["quantity"]["ratio_numerator"] = False
    elif mutation == "wrong_status":
        row["results"][1]["price"]["status"] = "grid_count_out_of_range"
    elif mutation == "zero_denominator":
        price["ratio_denominator"] = "0"
    elif mutation == "zero_price":
        price["value"] = "0"
    elif mutation == "unknown_pair":
        first["dataset_id"] = "0" * 64
    elif mutation == "scope_basis":
        row["unit_basis"] = "exchange_verified"
    elif mutation == "input_basis":
        row["input_basis"] = "captured_market"
    with pytest.raises(DecimalGridValidationError):
        DecimalGridInspection(canonical_grid_json(row))


@pytest.mark.parametrize("identity", ["declaration_id", "samples_id", "samples_input_sha256"])
@pytest.mark.parametrize("value", [None, True, "A" * 64, "0" * 63, "not-a-digest"])
def test_digest_reference_types_are_closed(identity, value):
    document = receipt().document
    document[identity] = value
    with pytest.raises(DecimalGridValidationError):
        DecimalGridInspection(canonical_grid_json(document))


def test_raw_checksum_is_a_reference_not_a_claim_of_original_input_authentication():
    document = receipt().document
    document["samples_input_sha256"] = "0" * 64
    checked = DecimalGridInspection(canonical_grid_json(document))
    assert checked.document["samples_input_sha256"] == "0" * 64
    assert checked.document["source_metadata_verified"] is False


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[]",
        b"\xff",
        bytearray(b"{}"),
        None,
        b'{"schema_version":1,"schema_version":1}',
        b'{"schema_version":NaN}',
        b'{"schema_version":1.0}',
        b" " * (MAX_GRID_RECEIPT_BYTES + 1),
    ],
)
def test_receipt_raw_limits_and_json_rejections(raw):
    with pytest.raises(DecimalGridValidationError):
        DecimalGridInspection(raw)


def test_noncanonical_receipt_and_duplicate_fields_refuse():
    row = receipt().document
    with pytest.raises(DecimalGridValidationError):
        DecimalGridInspection(json.dumps(row, indent=2).encode())
    raw = receipt().canonical_bytes
    duplicate = raw.replace(b'"schema_version":1', b'"schema_version":1,"schema_version":1')
    with pytest.raises(DecimalGridValidationError):
        DecimalGridInspection(duplicate)


def test_maximum_complete_results_fit_receipt_limit_and_validate_without_truncation():
    pairs = [
        {"price": "1234567890.123456789012345678", "quantity": "9999999999999999999999999999"}
        for _ in range(128)
    ]
    observed = inspect_decimal_grid(DECLARATION, samples(pairs))
    assert len(observed.canonical_bytes) <= MAX_GRID_RECEIPT_BYTES
    row = observed.document
    assert row["sample_count"] == 128
    assert row["scalar_check_count"] == 256
    assert row["finding_count"] == 256
    assert row["results"][-1]["sample_index"] == 127
    assert len(row["results"]) == 128


def test_all_declared_identity_context_retained_but_only_increments_drive_arithmetic():
    original = inspect_decimal_grid(DECLARATION, samples()).document
    changed = json.loads(DECLARATION)
    changed["instrument"] = "SYNTHETIC"
    changed["base_currency"] = "X"
    changed["quote_currency"] = "Y"
    changed["base_unit"] = "1"
    changed["quote_unit"] = "1"
    updated = inspect_decimal_grid(json.dumps(changed).encode(), samples()).document
    assert updated["declaration_id"] != original["declaration_id"]
    assert updated["results"] == original["results"]
    assert updated["source_metadata_verified"] is False


@pytest.mark.parametrize("raw", [b"", b"{}", b"\xff", b"[]", b" " * 32769, bytearray(DECLARATION)])
def test_application_converts_old_declaration_validation_errors(raw):
    with pytest.raises(DecimalGridValidationError, match="unit declaration"):
        inspect_decimal_grid(raw, samples())


def test_no_partial_inspection_when_a_later_pair_is_malformed():
    with pytest.raises(DecimalGridValidationError):
        inspect_decimal_grid(
            DECLARATION,
            samples([{"price": "1", "quantity": "0"}, {"price": "2", "quantity": "-1"}]),
        )


def test_declaration_is_validated_before_samples():
    with pytest.raises(DecimalGridValidationError, match="unit declaration"):
        inspect_decimal_grid(b"{}", b"invalid")


def test_scope_does_not_acquire_store_network_or_process(monkeypatch):
    import builtins
    import importlib
    import socket
    import subprocess

    original_import = builtins.__import__
    original_module = importlib.import_module

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Arithmetic inspection attempted an execution capability")

    def guarded_import(name, *args, **kwargs):
        if name.startswith(("nautilus_trader", "tickwitness.infrastructure")):
            forbidden()
        return original_import(name, *args, **kwargs)

    def guarded_module(name, *args, **kwargs):
        if name.startswith(("nautilus_trader", "tickwitness.infrastructure")):
            forbidden()
        return original_module(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(importlib, "import_module", guarded_module)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    assert receipt().document["finding_count"] == 2
