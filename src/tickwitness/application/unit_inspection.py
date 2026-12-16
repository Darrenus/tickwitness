"""Read-only, identified unit inspection over the existing sealed dataset port."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from math import gcd
from typing import cast

from tickwitness.application.data_access import DataAccessError, DatasetReader, read_accepted_events
from tickwitness.domain.data_evidence.units import (
    MAX_AMOUNT_ITEMS,
    MAX_FINDING_SAMPLES,
    MAX_INSPECTION_RECORDS,
    MAX_UNIT_COUNT,
    UnitInspectionValidationError,
    build_unit_declaration,
    inspect_unit_representation,
)

type Row = dict[str, object]
MAX_INSPECTION_RESULT_BYTES = 128 * 1024
_SCOPE: Row = {
    "unit_basis": "caller_declared",
    "source_metadata_verified": False,
    "clock_accuracy_verified": False,
    "order_rules_verified": False,
    "funding_verified": False,
    "fees_verified": False,
    "native_conversion_verified": False,
    "replay_qualified": False,
}
_REPORT_FIELDS = {
    "status",
    "record_count",
    "stream_count",
    "amount_item_count",
    "scalar_check_count",
    "finding_count",
    "findings_sample_truncated",
    "findings",
}
_RECEIPT_FIELDS = (
    {
        "schema_version",
        "format_id",
        "dataset_id",
        "data_sha256",
        "declaration_id",
        "declaration",
    }
    | _REPORT_FIELDS
    | _SCOPE.keys()
)
_FINDING_FIELDS = {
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


def _canonical(document: Row) -> bytes:
    try:
        return json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as error:
        raise UnitInspectionValidationError(
            "Unit inspection receipt must contain finite JSON"
        ) from error


def _identity(value: object, label: str) -> str:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", cast("str", value)) is None:
        raise UnitInspectionValidationError(label + " must be a lowercase SHA-256 identity")
    return cast("str", value)


def _integer(value: object, minimum: int, maximum: int, label: str) -> int:
    if type(value) is not int or not minimum <= cast("int", value) <= maximum:
        raise UnitInspectionValidationError(label + " is outside its integer bounds")
    return cast("int", value)


def _object(value: object, fields: set[str], label: str) -> Row:
    if type(value) is not dict or cast("Row", value).keys() != fields:
        raise UnitInspectionValidationError(label + " fields differ")
    return cast("Row", value)


def _finding(row: Row, records: int) -> tuple[int, int, int, int]:
    _object(row, _FINDING_FIELDS, "Finding")
    line = _integer(row["record_line"], 1, records, "Finding record line")
    _integer(row["capture_seq"], 1, MAX_UNIT_COUNT, "Finding capture sequence")
    event_type, field = row["event_type"], row["field"]
    if event_type == "trade" and field == "trade" and row["level_index"] is None:
        side, index = 0, 0
    elif event_type in ("snapshot", "delta") and field in ("bids", "asks"):
        side = 0 if field == "bids" else 1
        index = _integer(row["level_index"], 0, 999, "Finding level index")
    else:
        raise UnitInspectionValidationError("Finding event, field or level binding differs")
    if row["measure"] not in ("base_quantity", "quote_notional"):
        raise UnitInspectionValidationError("Unknown unit measure")
    values: list[int] = []
    for label in ("unit_ratio_numerator", "unit_ratio_denominator"):
        value = row[label]
        if type(value) is not str or re.fullmatch(r"0|[1-9][0-9]*", cast("str", value)) is None:
            raise UnitInspectionValidationError("Unit ratios must be plain integer strings")
        try:
            values.append(int(cast("str", value)))
        except ValueError as error:
            raise UnitInspectionValidationError(
                "Unit ratio exceeds its bounded encoding"
            ) from error
    numerator, denominator = values
    if denominator <= 0 or gcd(numerator, denominator) != 1:
        raise UnitInspectionValidationError("Unit ratios must be reduced with positive denominator")
    if row["reason"] == "non_integral_units":
        valid = numerator % denominator != 0
    elif row["reason"] == "units_out_of_range":
        valid = denominator == 1 and numerator > MAX_UNIT_COUNT
    else:
        valid = False
    if not valid:
        raise UnitInspectionValidationError("Finding reason differs from its exact unit ratio")
    return line, side, index, 0 if row["measure"] == "base_quantity" else 1


def _receipt(raw: bytes) -> Row:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_INSPECTION_RESULT_BYTES:
        raise UnitInspectionValidationError("Unit inspection receipt exceeds 128 KiB")
    try:
        parsed: object = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError) as error:
        raise UnitInspectionValidationError("Invalid unit inspection receipt JSON") from error
    row = _object(parsed, _RECEIPT_FIELDS, "Unit inspection receipt")
    if _canonical(row) != raw:
        raise UnitInspectionValidationError("Unit inspection receipt must be canonical")
    if (
        type(row["schema_version"]) is not int
        or row["schema_version"] != 1
        or row["format_id"] != "tickwitness.dataset-unit-inspection.v1"
    ):
        raise UnitInspectionValidationError("Unsupported unit inspection receipt")
    for label in ("dataset_id", "data_sha256", "declaration_id"):
        _identity(row[label], label)
    if type(row["declaration"]) is not dict:
        raise UnitInspectionValidationError("Receipt requires its closed normalized declaration")
    declaration_bytes = _canonical(cast("Row", row["declaration"]))
    declaration = build_unit_declaration(declaration_bytes)
    if (
        declaration_bytes != declaration.canonical_bytes
        or row["declaration_id"] != declaration.declaration_id
    ):
        raise UnitInspectionValidationError("Receipt declaration identity or normalization differs")
    for label, expected in _SCOPE.items():
        if type(row[label]) is not type(expected) or row[label] != expected:
            raise UnitInspectionValidationError("Unit inspection does not grant " + label)
    records = _integer(row["record_count"], 1, MAX_INSPECTION_RECORDS, "Record count")
    _integer(row["stream_count"], 1, records, "Stream count")
    amounts = _integer(row["amount_item_count"], 0, MAX_AMOUNT_ITEMS, "Amount item count")
    checks = _integer(row["scalar_check_count"], 0, 2 * MAX_AMOUNT_ITEMS, "Scalar count")
    count = _integer(row["finding_count"], 0, checks, "Finding count")
    if checks != 2 * amounts or row["status"] != (
        "representable" if count == 0 else "not_representable"
    ):
        raise UnitInspectionValidationError("Unit inspection counts or status differ")
    if type(row["findings_sample_truncated"]) is not bool or row["findings_sample_truncated"] != (
        count > MAX_FINDING_SAMPLES
    ):
        raise UnitInspectionValidationError("Finding sample truncation differs from the total")
    sample = row["findings"]
    if type(sample) is not list or len(cast("list[object]", sample)) != min(
        count, MAX_FINDING_SAMPLES
    ):
        raise UnitInspectionValidationError("Finding sample must retain the first 64 at most")
    previous: tuple[int, int, int, int] | None = None
    bindings: dict[int, tuple[object, object]] = {}
    for value in cast("list[object]", sample):
        finding = _object(value, _FINDING_FIELDS, "Finding")
        key = _finding(finding, records)
        if previous is not None and key <= previous:
            raise UnitInspectionValidationError("Finding sample is not in scalar traversal order")
        binding = finding["capture_seq"], finding["event_type"]
        if key[0] in bindings and bindings[key[0]] != binding:
            raise UnitInspectionValidationError("Finding record bindings disagree")
        bindings[key[0]] = binding
        previous = key
    return row


@dataclass(frozen=True, slots=True)
class DatasetUnitInspection:
    canonical_bytes: bytes

    def __post_init__(self) -> None:
        _receipt(self.canonical_bytes)

    @property
    def document(self) -> Row:
        return _receipt(self.canonical_bytes)


def inspect_dataset_units(
    dataset_id: str,
    request: bytes,
    *,
    datasets_factory: Callable[[], DatasetReader],
) -> DatasetUnitInspection:
    """Validate declarations before reader construction; do not acquire execution authority."""
    _identity(dataset_id, "dataset_id")
    declaration = build_unit_declaration(request)
    try:
        data = read_accepted_events(dataset_id, datasets_factory())
    except DataAccessError as error:
        raise UnitInspectionValidationError(str(error)) from error
    report = inspect_unit_representation(data, declaration)
    document: Row = {
        "format_id": "tickwitness.dataset-unit-inspection.v1",
        "schema_version": 1,
        "dataset_id": dataset_id,
        "data_sha256": hashlib.sha256(data).hexdigest(),
        "declaration_id": declaration.declaration_id,
        "declaration": declaration.document,
        **report,
        **_SCOPE,
    }
    return DatasetUnitInspection(_canonical(document))
