"""Immutable, complete decimal-grid receipts without data-store or execution access."""

import hashlib
import re
from dataclasses import dataclass
from typing import cast

from tickwitness.domain.data_evidence.decimal_grid import (
    MAX_GRID_SAMPLES,
    SAMPLES_FORMAT,
    DecimalGridValidationError,
    build_decimal_grid_samples,
    canonical_grid_json,
    inspect_decimal_grid_values,
    parse_grid_json,
)
from tickwitness.domain.data_evidence.units import (
    UnitInspectionValidationError,
    build_unit_declaration,
)

type Row = dict[str, object]
MAX_GRID_RECEIPT_BYTES = 131_072
_SCOPE: Row = {
    "input_basis": "caller_decimal_samples",
    "unit_basis": "caller_declared",
    "source_metadata_verified": False,
    "clock_accuracy_verified": False,
    "order_rules_verified": False,
    "funding_verified": False,
    "fees_verified": False,
    "native_conversion_verified": False,
    "replay_qualified": False,
    "normalized_dataset_admitted": False,
}
_REPORT_FIELDS = {"status", "sample_count", "scalar_check_count", "finding_count", "results"}
_RECEIPT_FIELDS = (
    {
        "schema_version",
        "format_id",
        "declaration_id",
        "declaration",
        "samples_id",
        "samples_input_sha256",
    }
    | _REPORT_FIELDS
    | _SCOPE.keys()
)
_SCALAR_FIELDS = {"value", "status", "integer_count", "ratio_numerator", "ratio_denominator"}


def _object(value: object, fields: set[str], label: str) -> Row:
    if type(value) is not dict or cast("Row", value).keys() != fields:
        raise DecimalGridValidationError(label + " fields differ")
    return cast("Row", value)


def _identity(value: object, label: str) -> str:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise DecimalGridValidationError(label + " must be a lowercase SHA-256 digest")
    return value


def _receipt(raw: bytes) -> Row:
    document = parse_grid_json(raw, MAX_GRID_RECEIPT_BYTES, "Decimal-grid receipt")
    row = _object(document, _RECEIPT_FIELDS, "Decimal-grid receipt")
    if canonical_grid_json(row) != raw:
        raise DecimalGridValidationError("Decimal-grid receipt must be canonical")
    if (
        type(row["schema_version"]) is not int
        or row["schema_version"] != 1
        or row["format_id"] != "tickwitness.decimal-grid-inspection.v1"
    ):
        raise DecimalGridValidationError("Unsupported decimal-grid receipt")
    for label in ("declaration_id", "samples_id", "samples_input_sha256"):
        _identity(row[label], label)
    for label, expected in _SCOPE.items():
        if type(row[label]) is not type(expected) or row[label] != expected:
            raise DecimalGridValidationError("Decimal-grid inspection does not grant " + label)
    declaration_document = row["declaration"]
    if type(declaration_document) is not dict:
        raise DecimalGridValidationError("Receipt requires a complete canonical declaration")
    declaration_raw = canonical_grid_json(cast("Row", declaration_document))
    try:
        declaration = build_unit_declaration(declaration_raw)
    except UnitInspectionValidationError as error:
        raise DecimalGridValidationError("Invalid unit declaration: " + str(error)) from error
    if (
        declaration_raw != declaration.canonical_bytes
        or declaration.declaration_id != row["declaration_id"]
    ):
        raise DecimalGridValidationError("Receipt declaration identity or normalization differs")
    results = row["results"]
    if type(results) is not list or not 1 <= len(cast("list[object]", results)) <= MAX_GRID_SAMPLES:
        raise DecimalGridValidationError("Receipt requires 1 through 128 complete results")
    samples: list[Row] = []
    for index, result in enumerate(cast("list[object]", results)):
        pair = _object(result, {"sample_index", "price", "quantity"}, "Grid result")
        if type(pair["sample_index"]) is not int or pair["sample_index"] != index:
            raise DecimalGridValidationError(
                "Grid sample indexes must preserve complete input order"
            )
        price = _object(pair["price"], _SCALAR_FIELDS, "Price result")
        quantity = _object(pair["quantity"], _SCALAR_FIELDS, "Quantity result")
        samples.append({"price": price["value"], "quantity": quantity["value"]})
    reconstructed = build_decimal_grid_samples(
        canonical_grid_json({"schema_version": 1, "format_id": SAMPLES_FORMAT, "samples": samples})
    )
    if reconstructed.samples_id != row["samples_id"]:
        raise DecimalGridValidationError("Receipt decimal sample identity differs")
    expected_report = inspect_decimal_grid_values(reconstructed, declaration)
    report = {label: row[label] for label in _REPORT_FIELDS}
    # Canonical bytes distinguish JSON bools from integers while checking every outcome.
    if canonical_grid_json(report) != canonical_grid_json(expected_report):
        raise DecimalGridValidationError(
            "Receipt outcomes differ from exact declared-grid arithmetic"
        )
    return row


@dataclass(frozen=True, slots=True)
class DecimalGridInspection:
    canonical_bytes: bytes

    def __post_init__(self) -> None:
        _receipt(self.canonical_bytes)

    @property
    def document(self) -> Row:
        return _receipt(self.canonical_bytes)


def inspect_decimal_grid(declaration_raw: bytes, samples_raw: bytes) -> DecimalGridInspection:
    """Inspect caller literals only; no source, dataset, native or execution factory."""
    try:
        declaration = build_unit_declaration(declaration_raw)
    except UnitInspectionValidationError as error:
        raise DecimalGridValidationError("Invalid unit declaration: " + str(error)) from error
    samples = build_decimal_grid_samples(samples_raw)
    report = inspect_decimal_grid_values(samples, declaration)
    return DecimalGridInspection(
        canonical_grid_json(
            {
                "schema_version": 1,
                "format_id": "tickwitness.decimal-grid-inspection.v1",
                "declaration_id": declaration.declaration_id,
                "declaration": declaration.document,
                "samples_id": samples.samples_id,
                "samples_input_sha256": hashlib.sha256(samples_raw).hexdigest(),
                **report,
                **_SCOPE,
            }
        )
    )
