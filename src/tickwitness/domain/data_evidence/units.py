"""Exact representation of captured amounts under explicit caller-declared units.

This module does not infer exchange rules, round amounts, or admit replay.
"""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from math import gcd
from typing import Never, cast

from tickwitness.domain.data_evidence.events import (
    DataValidationError,
    ValidationLimits,
    normalize_events,
)

type Row = dict[str, object]
MAX_DECLARATION_BYTES = 32_768
MAX_INSPECTION_DATA_BYTES = 8 * 1024 * 1024
MAX_INSPECTION_RECORDS = 10_000
MAX_AMOUNT_ITEMS = 100_000
MAX_FINDING_SAMPLES = 64
MAX_UNIT_COUNT = (1 << 63) - 1
_DECLARATION_FIELDS = {
    "schema_version",
    "format_id",
    "instrument",
    "base_currency",
    "quote_currency",
    "price_increment",
    "quantity_increment",
    "base_unit",
    "quote_unit",
}
_DECIMALS = ("price_increment", "quantity_increment", "base_unit", "quote_unit")
_LIMITS = ValidationLimits(
    max_bytes=MAX_INSPECTION_DATA_BYTES,
    max_records=MAX_INSPECTION_RECORDS,
    max_line_bytes=65_536,
    max_levels_per_side=1_000,
)


class UnitInspectionValidationError(ValueError):
    """The declaration or dataset cannot support a complete unit inspection."""


def _canonical(document: Row) -> bytes:
    try:
        return json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as error:
        raise UnitInspectionValidationError(
            "Unit declaration must contain finite UTF-8 JSON"
        ) from error


def _reject_number(_value: str) -> Never:
    raise UnitInspectionValidationError("JSON floats and non-finite values are not permitted")


def _unique(pairs: list[tuple[str, object]]) -> Row:
    row: Row = {}
    for key, value in pairs:
        if key in row:
            raise UnitInspectionValidationError("Duplicate unit declaration field")
        row[key] = value
    return row


def _parse(raw: bytes) -> Row:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_DECLARATION_BYTES:
        raise UnitInspectionValidationError("Declaration must be nonempty bytes within 32768 bytes")
    try:
        value: object = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_float=_reject_number,
            parse_constant=_reject_number,
        )
    except (ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, UnitInspectionValidationError):
            raise
        raise UnitInspectionValidationError(
            "Declaration must contain valid bounded UTF-8 JSON"
        ) from error
    if type(value) is not dict:
        raise UnitInspectionValidationError("Declaration must be a JSON object")
    return cast("Row", value)


def _decimal(value: object, label: str) -> tuple[str, int, int]:
    if type(value) is not str:
        raise UnitInspectionValidationError(label + " must be a plain decimal string")
    text = cast("str", value)
    if re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", text) is None:
        raise UnitInspectionValidationError(label + " must be an unsigned plain decimal")
    whole, point, fraction = text.partition(".")
    if len(whole) + len(fraction) > 28 or len(fraction) > 18:
        raise UnitInspectionValidationError(label + " exceeds 28 digits or 18 fractional digits")
    normalized = text
    # Only fractional trailing zeroes may disappear: integer 10 remains 10.
    if point:
        stripped = fraction.rstrip("0")
        normalized = whole + ("." + stripped if stripped else "")
    integer, _, fractional = normalized.partition(".")
    numerator = int(integer + fractional)
    denominator = 10 ** len(fractional)
    if numerator == 0:
        raise UnitInspectionValidationError(label + " must be positive")
    return normalized, numerator, denominator


def _validated(document: Row) -> Row:
    if document.keys() != _DECLARATION_FIELDS:
        raise UnitInspectionValidationError("Declaration has missing or unknown fields")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise UnitInspectionValidationError("Declaration schema_version must be integer 1")
    if document["format_id"] != "tickwitness.unit-declaration.v1":
        raise UnitInspectionValidationError("Unsupported unit declaration format")
    instrument = document["instrument"]
    if type(instrument) is not str:
        raise UnitInspectionValidationError("Instrument must be a UTF-8 identifier")
    instrument = cast("str", instrument)
    try:
        size = len(instrument.encode("utf-8"))
    except UnicodeError as error:
        raise UnitInspectionValidationError("Instrument contains invalid Unicode") from error
    if (
        not 1 <= size <= 128
        or instrument != instrument.strip()
        or any(unicodedata.category(character) == "Cc" for character in instrument)
    ):
        raise UnitInspectionValidationError("Instrument exceeds its identifier bounds")
    for label in ("base_currency", "quote_currency"):
        value = document[label]
        if (
            type(value) is not str
            or re.fullmatch(r"[A-Z][A-Z0-9]{0,11}", cast("str", value)) is None
        ):
            raise UnitInspectionValidationError(
                label + " must be an uppercase ASCII currency label"
            )
    if document["base_currency"] == document["quote_currency"]:
        raise UnitInspectionValidationError("Base and quote currency labels must differ")
    normalized = dict(document)
    for label in _DECIMALS:
        text, numerator, _denominator = _decimal(document[label], label)
        if label in ("base_unit", "quote_unit") and numerator != 1:
            raise UnitInspectionValidationError(label + " must be a quantum from 1 through 10^-18")
        normalized[label] = text
    return normalized


@dataclass(frozen=True, slots=True)
class UnitDeclaration:
    declaration_id: str
    canonical_bytes: bytes

    def __post_init__(self) -> None:
        document = _validated(_parse(self.canonical_bytes))
        if (
            type(self.declaration_id) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.declaration_id) is None
            or _canonical(document) != self.canonical_bytes
            or hashlib.sha256(self.canonical_bytes).hexdigest() != self.declaration_id
        ):
            raise UnitInspectionValidationError("Declaration identity or canonical bytes differ")

    @property
    def document(self) -> Row:
        return _parse(self.canonical_bytes)


def build_unit_declaration(raw: bytes) -> UnitDeclaration:
    encoded = _canonical(_validated(_parse(raw)))
    return UnitDeclaration(hashlib.sha256(encoded).hexdigest(), encoded)


def inspect_unit_representation(data: bytes, declaration: UnitDeclaration) -> Row:
    """Inspect every captured amount, never an order or a rounded native substitute."""
    if type(declaration) is not UnitDeclaration:
        raise UnitInspectionValidationError("A validated UnitDeclaration is required")
    checked = UnitDeclaration(declaration.declaration_id, declaration.canonical_bytes)
    spec = checked.document
    if type(data) is not bytes or not 0 < len(data) <= MAX_INSPECTION_DATA_BYTES:
        raise UnitInspectionValidationError("Dataset must be nonempty bytes within 8 MiB")
    try:
        validated = normalize_events(data, _LIMITS)
    except DataValidationError as error:
        raise UnitInspectionValidationError("Invalid normalized dataset: " + str(error)) from error
    if data != validated.normalized_bytes or validated.report["quality_status"] != "accepted":
        raise UnitInspectionValidationError(
            "Dataset must be canonical accepted normalized-events-v1"
        )
    _, price_n, price_d = _decimal(spec["price_increment"], "price_increment")
    _, quantity_n, quantity_d = _decimal(spec["quantity_increment"], "quantity_increment")
    _, base_n, base_d = _decimal(spec["base_unit"], "base_unit")
    _, quote_n, quote_d = _decimal(spec["quote_unit"], "quote_unit")
    samples: list[Row] = []
    finding_count = 0
    amount_count = 0

    def scalar(
        numerator: int,
        denominator: int,
        measure: str,
        binding: Row,
    ) -> None:
        nonlocal finding_count
        units, remainder = divmod(numerator, denominator)
        if remainder:
            reason = "non_integral_units"
        elif units > MAX_UNIT_COUNT:
            reason = "units_out_of_range"
        else:
            return
        finding_count += 1
        if len(samples) < MAX_FINDING_SAMPLES:
            divisor = gcd(numerator, denominator)
            samples.append(
                {
                    **binding,
                    "measure": measure,
                    "reason": reason,
                    "unit_ratio_numerator": str(numerator // divisor),
                    "unit_ratio_denominator": str(denominator // divisor),
                }
            )

    for line, raw_line in enumerate(data.split(b"\n")[:-1], start=1):
        record = cast("Row", json.loads(raw_line))
        if record["instrument"] != spec["instrument"]:
            raise UnitInspectionValidationError("Every record must match the declared instrument")
        event_type = cast("str", record["type"])
        fields = ("trade",) if event_type == "trade" else ("bids", "asks")
        for field in fields:
            if field == "trade":
                items = [(cast("int", record["price_ticks"]), cast("int", record["quantity_lots"]))]
            else:
                items = [(level[0], level[1]) for level in cast("list[list[int]]", record[field])]
            amount_count += len(items)
            if amount_count > MAX_AMOUNT_ITEMS:
                raise UnitInspectionValidationError("Dataset exceeds 100000 amount items")
            for index, (price, quantity) in enumerate(items):
                binding: Row = {
                    "record_line": line,
                    "capture_seq": record["capture_seq"],
                    "event_type": event_type,
                    "field": field,
                    "level_index": None if field == "trade" else index,
                }
                scalar(
                    quantity * quantity_n * base_d, quantity_d * base_n, "base_quantity", binding
                )
                scalar(
                    price * price_n * quantity * quantity_n * quote_d,
                    price_d * quantity_d * quote_n,
                    "quote_notional",
                    binding,
                )
    return {
        "status": "representable" if finding_count == 0 else "not_representable",
        "record_count": validated.report["record_count"],
        "stream_count": validated.report["stream_count"],
        "amount_item_count": amount_count,
        "scalar_check_count": 2 * amount_count,
        "finding_count": finding_count,
        "findings_sample_truncated": finding_count > MAX_FINDING_SAMPLES,
        "findings": samples,
    }
