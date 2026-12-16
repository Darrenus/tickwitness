"""Exact caller-declared decimal-to-grid arithmetic, without source or replay admission."""

import hashlib
import json
import re
from dataclasses import dataclass
from math import gcd
from typing import Never, cast

from tickwitness.domain.data_evidence.units import (
    UnitDeclaration,
    UnitInspectionValidationError,
)

type Row = dict[str, object]
MAX_SAMPLES_BYTES = 32_768
MAX_GRID_SAMPLES = 128
MAX_GRID_COUNT = (1 << 63) - 1
SAMPLES_FORMAT = "tickwitness.decimal-grid-samples.v1"
_SAMPLE_FIELDS = {"schema_version", "format_id", "samples"}


class DecimalGridValidationError(ValueError):
    """Malformed declarations, decimal samples or complete grid inspection receipts."""


def canonical_grid_json(document: Row) -> bytes:
    """Encode bounded closed documents; this does not assert their semantic validity."""
    try:
        return json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as error:
        raise DecimalGridValidationError(
            "Decimal-grid document must be finite UTF-8 JSON"
        ) from error


def _reject_number(_value: str) -> Never:
    raise DecimalGridValidationError("JSON floats and non-finite numbers are not permitted")


def _unique(pairs: list[tuple[str, object]]) -> Row:
    document: Row = {}
    for key, value in pairs:
        if key in document:
            raise DecimalGridValidationError("Duplicate decimal-grid field: " + key)
        document[key] = value
    return document


def parse_grid_json(raw: bytes, limit: int, label: str) -> Row:
    """Parse bounded JSON with duplicate/float/depth rejection before schema validation."""
    if type(raw) is not bytes or not 0 < len(raw) <= limit:
        raise DecimalGridValidationError(label + " must be nonempty bytes within its size limit")
    try:
        value: object = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_float=_reject_number,
            parse_constant=_reject_number,
        )
    except (ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, DecimalGridValidationError):
            raise
        raise DecimalGridValidationError(label + " must be valid bounded UTF-8 JSON") from error
    if type(value) is not dict:
        raise DecimalGridValidationError(label + " must be an object")

    def depth(item: object, level: int) -> None:
        if level > 8:
            raise DecimalGridValidationError(label + " exceeds the JSON nesting limit")
        if type(item) is dict:
            for child in cast("Row", item).values():
                depth(child, level + 1)
        elif type(item) is list:
            for child in cast("list[object]", item):
                depth(child, level + 1)

    depth(value, 0)
    return cast("Row", value)


def decimal_ratio(value: object, label: str, *, allow_zero: bool) -> tuple[str, int, int]:
    """Validate the original literal before computing its exact unsigned rational."""
    if type(value) is not str or re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value) is None:
        raise DecimalGridValidationError(label + " must be an unsigned ASCII plain decimal string")
    whole, _point, fraction = value.partition(".")
    if len(whole) + len(fraction) > 28 or len(fraction) > 18:
        raise DecimalGridValidationError(label + " exceeds 28 digits or 18 fractional digits")
    numerator = int(whole + fraction)
    denominator = 10 ** len(fraction)
    if not allow_zero and numerator == 0:
        raise DecimalGridValidationError(label + " must be strictly positive")
    return value, numerator, denominator


def _samples_document(raw: bytes) -> Row:
    document = parse_grid_json(raw, MAX_SAMPLES_BYTES, "Decimal samples")
    if document.keys() != _SAMPLE_FIELDS:
        raise DecimalGridValidationError("Decimal samples have missing or unknown fields")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise DecimalGridValidationError("Sample schema_version must be integer 1")
    if document["format_id"] != SAMPLES_FORMAT:
        raise DecimalGridValidationError("Unsupported decimal samples format")
    values = document["samples"]
    if type(values) is not list or not 1 <= len(cast("list[object]", values)) <= MAX_GRID_SAMPLES:
        raise DecimalGridValidationError("Decimal samples require 1 through 128 pairs")
    for value in cast("list[object]", values):
        if type(value) is not dict or cast("Row", value).keys() != {"price", "quantity"}:
            raise DecimalGridValidationError("Each decimal sample requires only price and quantity")
        sample = cast("Row", value)
        decimal_ratio(sample["price"], "price", allow_zero=False)
        decimal_ratio(sample["quantity"], "quantity", allow_zero=True)
    return document


@dataclass(frozen=True, slots=True)
class DecimalGridSamples:
    samples_id: str
    canonical_bytes: bytes

    def __post_init__(self) -> None:
        document = _samples_document(self.canonical_bytes)
        if (
            type(self.samples_id) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.samples_id) is None
            or canonical_grid_json(document) != self.canonical_bytes
            or hashlib.sha256(self.canonical_bytes).hexdigest() != self.samples_id
        ):
            raise DecimalGridValidationError("Decimal sample identity or canonical bytes differ")

    @property
    def document(self) -> Row:
        return _samples_document(self.canonical_bytes)


def build_decimal_grid_samples(raw: bytes) -> DecimalGridSamples:
    canonical = canonical_grid_json(_samples_document(raw))
    return DecimalGridSamples(hashlib.sha256(canonical).hexdigest(), canonical)


def _scalar(value: object, increment: object, label: str, *, allow_zero: bool) -> Row:
    literal, numerator, denominator = decimal_ratio(value, label, allow_zero=allow_zero)
    _, increment_n, increment_d = decimal_ratio(increment, label + " increment", allow_zero=False)
    numerator *= increment_d
    denominator *= increment_n
    divisor = gcd(numerator, denominator)
    numerator //= divisor
    denominator //= divisor
    count, remainder = divmod(numerator, denominator)
    if remainder:
        status = "non_integral_grid"
    elif count > MAX_GRID_COUNT:
        status = "grid_count_out_of_range"
    else:
        status = "representable"
    return {
        "value": literal,
        "status": status,
        "integer_count": str(count) if status == "representable" else None,
        "ratio_numerator": str(numerator),
        "ratio_denominator": str(denominator),
    }


def inspect_decimal_grid_values(samples: DecimalGridSamples, declaration: UnitDeclaration) -> Row:
    """Check complete bounded pairs; never round or grant an execution capability."""
    if type(samples) is not DecimalGridSamples or type(declaration) is not UnitDeclaration:
        raise DecimalGridValidationError(
            "Validated decimal samples and UnitDeclaration are required"
        )
    checked_samples = DecimalGridSamples(samples.samples_id, samples.canonical_bytes)
    try:
        checked_declaration = UnitDeclaration(
            declaration.declaration_id, declaration.canonical_bytes
        )
    except UnitInspectionValidationError as error:
        raise DecimalGridValidationError("Invalid unit declaration: " + str(error)) from error
    spec = checked_declaration.document
    results: list[Row] = []
    findings = 0
    for index, value in enumerate(cast("list[Row]", checked_samples.document["samples"])):
        price = _scalar(value["price"], spec["price_increment"], "price", allow_zero=False)
        quantity = _scalar(
            value["quantity"], spec["quantity_increment"], "quantity", allow_zero=True
        )
        findings += int(price["status"] != "representable")
        findings += int(quantity["status"] != "representable")
        results.append({"sample_index": index, "price": price, "quantity": quantity})
    return {
        "status": "representable" if findings == 0 else "not_representable",
        "sample_count": len(results),
        "scalar_check_count": 2 * len(results),
        "finding_count": findings,
        "results": results,
    }
