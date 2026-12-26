"""Bounded synthetic fixture consistency and exact units; no source or execution admission."""

import hashlib
import json
import re
from dataclasses import dataclass
from fractions import Fraction
from math import gcd
from typing import Never, cast

type Row = dict[str, object]
type Carrier = tuple[str, str, int, int, int, str]

MAX_REQUEST_BYTES = 262_144
MAX_RESULT_BYTES = 131_072
CONTRACT_SHA256 = "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61"
PREFLIGHT_CONTRACT_SHA256 = "25d950241ab0cf5129c2a457eb85ffa56ddadee3de97b0bc722fdfb8032605c1"
REQUEST_FORMAT_ID = "tickwitness.spot-synthetic-preflight.v1"
RECEIPT_FORMAT_ID = "tickwitness.spot-synthetic-preflight-receipt.v1"

_MAX_ITEMS = 256
_MAX_METADATA = (1 << 63) - 1
_MIN_TIMESTAMP = -(1 << 63)
_MAX_INTERMEDIATE = (1 << 1024) - 1
_MAX_SAMPLES = 32
_MULTIPLIER = Fraction(1, 100_000_000)
_PRICE_TICK = Fraction(1, 2)
_ORDER_LOT = Fraction(1, 10_000)
_KINDS = ("book", "new_trade", "historical_trade_seed", "instrument_rule")
_CLASSES = ("book_batch", "new_trade", "historical_trade_seed", "instrument_rule", "rejected")
_CHECKS = (
    "native_multiplier_once",
    "price_tick",
    "market_quantity_quantum",
    "order_quantity_lot_observation",
    "quote_money_quantum",
)
_REASONS = (
    "NATIVE_MULTIPLIER_MISMATCH",
    "PRICE_TICK_REMAINDER",
    "MARKET_QUANTUM_REMAINDER",
    "ORDER_LOT_REMAINDER_OBSERVATION",
    "QUOTE_QUANTUM_REMAINDER",
)
_CLASSIFICATIONS = (
    "UNIT_CONFORMANCE",
    "UNIT_CONFORMANCE",
    "UNIT_CONFORMANCE",
    "ORDER_GRID_OBSERVATION_ONLY",
    "CANDIDATE_MONEY_REPRESENTATION",
)
_ERROR_CODES = frozenset(
    {
        "INVALID_INPUT_BYTES",
        "INPUT_TOO_LARGE",
        "INVALID_UTF8",
        "BOM_NOT_ALLOWED",
        "INVALID_JSON",
        "DUPLICATE_FIELD",
        "JSON_FLOAT_NOT_ALLOWED",
        "JSON_INTEGER_LIMIT",
        "JSON_DEPTH_LIMIT",
        "UNKNOWN_OR_MISSING_FIELD",
        "UNSUPPORTED_VERSION_OR_CONTRACT",
        "INVALID_IDENTIFIER",
        "INVALID_TYPE_OR_VALUE",
        "INVALID_RATIONAL",
        "INVALID_TIMESTAMP",
        "INVALID_CARRIER",
        "CARRIER_CONFLICT_OR_ORDER",
        "INVALID_ATOM",
        "NON_ATOMIC_GROUP",
        "PARTITION_MISMATCH",
        "INVALID_CONTROL",
        "ARITHMETIC_LIMIT",
        "OUTPUT_TOO_LARGE",
    }
)
_REQUEST_FIELDS = {
    "schema_version",
    "format_id",
    "contract_sha256",
    "preflight_contract_sha256",
    "source_role",
    "case_id",
    "atoms",
    "groups",
    "opaque_controls",
}
_CARRIER_FIELDS = {
    "raw_sha256",
    "raw_path",
    "byte_offset",
    "byte_length",
    "line_number",
    "line_sha256",
}
_ATOM_FIELDS = {
    "ordinal",
    "event_sha256",
    "carrier",
    "row_index",
    "kind",
    "action",
    "vendor_utc_ns",
    "price",
    "base_quantity",
    "native_amount",
}


class SpotPreflightValidationError(ValueError):
    """A sanitized whole-fixture refusal; no input values are reflected."""

    def __init__(self, code: str, field_pointer: str = "/") -> None:
        self.code = code if code in _ERROR_CODES else "INVALID_TYPE_OR_VALUE"
        self.field_pointer = (
            field_pointer
            if len(field_pointer) <= 256
            and re.fullmatch(r"/(?:[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)*)?", field_pointer)
            else "/"
        )
        super().__init__(self.code + " at " + self.field_pointer)


def _fail(code: str, pointer: str = "/") -> Never:
    raise SpotPreflightValidationError(code, pointer)


def _object(value: object, fields: set[str], pointer: str) -> Row:
    if type(value) is not dict:
        _fail("INVALID_TYPE_OR_VALUE", pointer)
    row = cast("Row", value)
    if row.keys() != fields:
        _fail("UNKNOWN_OR_MISSING_FIELD", pointer)
    return row


def _array(value: object, minimum: int, pointer: str) -> list[object]:
    if type(value) is not list:
        _fail("INVALID_TYPE_OR_VALUE", pointer)
    rows = cast("list[object]", value)
    if not minimum <= len(rows) <= _MAX_ITEMS:
        _fail("INVALID_TYPE_OR_VALUE", pointer)
    return rows


def _integer(value: object, minimum: int, maximum: int, pointer: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        _fail("INVALID_TYPE_OR_VALUE", pointer)
    return value


def _text(value: object, pattern: str, pointer: str) -> str:
    if type(value) is not str or re.fullmatch(pattern, value) is None:
        _fail("INVALID_IDENTIFIER", pointer)
    return value


def _unique(pairs: list[tuple[str, object]]) -> Row:
    result: Row = {}
    for key, value in pairs:
        if key in result:
            _fail("DUPLICATE_FIELD")
        result[key] = value
    return result


def _json_integer(value: str) -> int:
    if re.fullmatch(r"0|[1-9][0-9]{0,18}", value) is None:
        _fail("JSON_INTEGER_LIMIT")
    return int(value)


def _reject_float(_value: str) -> Never:
    _fail("JSON_FLOAT_NOT_ALLOWED")


def _parse(request: bytes) -> Row:
    if type(request) is not bytes or not request:
        _fail("INVALID_INPUT_BYTES")
    if len(request) > MAX_REQUEST_BYTES:
        _fail("INPUT_TOO_LARGE")
    try:
        text = request.decode("utf-8")
    except UnicodeError as error:
        raise SpotPreflightValidationError("INVALID_UTF8") from error
    if text.startswith("\ufeff"):
        _fail("BOM_NOT_ALLOWED")
    try:
        value: object = json.loads(
            text,
            object_pairs_hook=_unique,
            parse_int=_json_integer,
            parse_float=_reject_float,
            parse_constant=_reject_float,
        )
    except SpotPreflightValidationError:
        raise
    except RecursionError as error:
        raise SpotPreflightValidationError("JSON_DEPTH_LIMIT") from error
    except ValueError as error:
        raise SpotPreflightValidationError("INVALID_JSON") from error
    stack: list[tuple[object, int]] = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > 16:
            _fail("JSON_DEPTH_LIMIT")
        if type(item) is dict:
            row = cast("Row", item)
            for key, child in row.items():
                try:
                    key.encode("utf-8")
                except UnicodeError as error:
                    raise SpotPreflightValidationError("INVALID_UTF8") from error
                stack.append((child, depth + 1))
        elif type(item) is list:
            stack.extend((child, depth + 1) for child in cast("list[object]", item))
        elif type(item) is str:
            try:
                item.encode("utf-8")
            except UnicodeError as error:
                raise SpotPreflightValidationError("INVALID_UTF8") from error
    return _object(value, _REQUEST_FIELDS, "/")


def _rational(value: object, pointer: str) -> Fraction:
    row = _object(value, {"numerator", "denominator"}, pointer)
    parts: list[int] = []
    for name, pattern in (("numerator", r"0|-?[1-9][0-9]*"), ("denominator", r"[1-9][0-9]*")):
        literal = row[name]
        path = pointer + "/" + name
        if (
            type(literal) is not str
            or len(literal.removeprefix("-")) > 78
            or re.fullmatch(pattern, literal) is None
        ):
            _fail("INVALID_RATIONAL", path)
        number = int(literal)
        if abs(number).bit_length() > 256:
            _fail("INVALID_RATIONAL", path)
        parts.append(number)
    numerator, denominator = parts
    if gcd(abs(numerator), denominator) != 1:
        _fail("INVALID_RATIONAL", pointer)
    return Fraction(numerator, denominator)


def _timestamp(value: object, pointer: str) -> str:
    if (
        type(value) is not str
        or len(value.removeprefix("-")) > 19
        or re.fullmatch(r"0|-?[1-9][0-9]*", value) is None
    ):
        _fail("INVALID_TIMESTAMP", pointer)
    if not _MIN_TIMESTAMP <= int(value) <= _MAX_METADATA:
        _fail("INVALID_TIMESTAMP", pointer)
    return value


def _carrier(value: object, pointer: str) -> Carrier:
    row = _object(value, _CARRIER_FIELDS, pointer)
    raw_hash = _text(row["raw_sha256"], r"[0-9a-f]{64}", pointer + "/raw_sha256")
    line_hash = _text(row["line_sha256"], r"[0-9a-f]{64}", pointer + "/line_sha256")
    if row["raw_path"] != "synthetic-fixture.ndjson":
        _fail("INVALID_CARRIER", pointer + "/raw_path")
    offset = _integer(row["byte_offset"], 0, _MAX_METADATA, pointer + "/byte_offset")
    length = _integer(row["byte_length"], 1, _MAX_METADATA, pointer + "/byte_length")
    line = _integer(row["line_number"], 1, _MAX_METADATA, pointer + "/line_number")
    if offset + length > _MAX_METADATA:
        _fail("INVALID_CARRIER", pointer)
    return raw_hash, "synthetic-fixture.ndjson", offset, length, line, line_hash


@dataclass(frozen=True, slots=True)
class _Atom:
    ordinal: int
    carrier: Carrier
    row_index: int
    kind: str
    action: str
    utc: str
    price: Fraction | None
    quantity: Fraction | None
    native: Fraction | None


def _atoms(value: object) -> list[_Atom]:
    result: list[_Atom] = []
    for index, item in enumerate(_array(value, 1, "/atoms")):
        pointer = f"/atoms/{index}"
        row = _object(item, _ATOM_FIELDS, pointer)
        ordinal = _integer(row["ordinal"], 1, _MAX_ITEMS, pointer + "/ordinal")
        if ordinal != index + 1:
            _fail("INVALID_ATOM", pointer + "/ordinal")
        _text(row["event_sha256"], r"[0-9a-f]{64}", pointer + "/event_sha256")
        carrier = _carrier(row["carrier"], pointer + "/carrier")
        row_index = _integer(row["row_index"], 0, _MAX_METADATA, pointer + "/row_index")
        kind = _text(row["kind"], r"book|new_trade|historical_trade_seed|instrument_rule", pointer)
        action = _text(row["action"], r"partial|insert|update|delete", pointer + "/action")
        if (kind == "new_trade" and action != "insert") or (
            kind == "historical_trade_seed" and action != "partial"
        ):
            _fail("INVALID_ATOM", pointer + "/action")
        utc = _timestamp(row["vendor_utc_ns"], pointer + "/vendor_utc_ns")
        price: Fraction | None
        quantity: Fraction | None
        native: Fraction | None
        if kind == "instrument_rule":
            if any(row[name] is not None for name in ("price", "base_quantity", "native_amount")):
                _fail("INVALID_ATOM", pointer)
            price = quantity = native = None
        else:
            price = _rational(row["price"], pointer + "/price")
            quantity = _rational(row["base_quantity"], pointer + "/base_quantity")
            native = _rational(row["native_amount"], pointer + "/native_amount")
            if price <= 0:
                _fail("INVALID_ATOM", pointer + "/price")
            if quantity < 0 or (kind != "book" and quantity == 0):
                _fail("INVALID_ATOM", pointer + "/base_quantity")
            if native < 0 or native.denominator != 1:
                _fail("INVALID_ATOM", pointer + "/native_amount")
        result.append(
            _Atom(ordinal, carrier, row_index, kind, action, utc, price, quantity, native)
        )
    return result


@dataclass(frozen=True, slots=True)
class _Control:
    carrier: Carrier
    utc: str | None


def _controls(value: object) -> list[_Control]:
    result: list[_Control] = []
    previous = -1
    for index, item in enumerate(_array(value, 0, "/opaque_controls")):
        pointer = f"/opaque_controls/{index}"
        row = _object(item, {"parent_index", "carrier", "vendor_utc_ns"}, pointer)
        parent = _integer(row["parent_index"], 0, _MAX_METADATA, pointer + "/parent_index")
        if parent <= previous:
            _fail("INVALID_CONTROL", pointer + "/parent_index")
        previous = parent
        carrier = _carrier(row["carrier"], pointer + "/carrier")
        utc_value = row["vendor_utc_ns"]
        utc = None if utc_value is None else _timestamp(utc_value, pointer + "/vendor_utc_ns")
        result.append(_Control(carrier, utc))
    return result


def _stream_order(carriers: list[Carrier], pointer: str) -> None:
    seen: set[Carrier] = set()
    previous: Carrier | None = None
    for carrier in carriers:
        if carrier == previous:
            continue
        if carrier in seen or (
            previous is not None
            and (carrier[2] < previous[2] + previous[3] or carrier[4] <= previous[4])
        ):
            _fail("CARRIER_CONFLICT_OR_ORDER", pointer)
        seen.add(carrier)
        previous = carrier


def _geometry(atoms: list[_Atom], controls: list[_Control]) -> int:
    by_offset: dict[int, Carrier] = {}
    times: dict[Carrier, str] = {}
    raw_identity = atoms[0].carrier[:2]
    items: list[_Atom | _Control] = [*atoms, *controls]
    for item in items:
        carrier = item.carrier
        if carrier[:2] != raw_identity:
            _fail("CARRIER_CONFLICT_OR_ORDER")
        if carrier[2] in by_offset and by_offset[carrier[2]] != carrier:
            _fail("CARRIER_CONFLICT_OR_ORDER")
        by_offset[carrier[2]] = carrier
        if item.utc is not None:
            if carrier in times and times[carrier] != item.utc:
                _fail("CARRIER_CONFLICT_OR_ORDER")
            times[carrier] = item.utc
    _stream_order([atom.carrier for atom in atoms], "/atoms")
    _stream_order([control.carrier for control in controls], "/opaque_controls")
    _stream_order([by_offset[offset] for offset in sorted(by_offset)], "/")
    previous: _Atom | None = None
    for atom in atoms:
        if previous is not None and atom.carrier == previous.carrier:
            if (atom.kind, atom.action) != (previous.kind, previous.action):
                _fail("INVALID_ATOM", f"/atoms/{atom.ordinal - 1}")
            if atom.row_index < previous.row_index or (
                atom.kind != "instrument_rule" and atom.row_index == previous.row_index
            ):
                _fail("INVALID_ATOM", f"/atoms/{atom.ordinal - 1}/row_index")
        previous = atom
    return len(by_offset)


def _partition(value: object, atoms: list[_Atom]) -> tuple[dict[str, int], int, int]:
    counts = dict.fromkeys(_CLASSES, 0)
    book_runs: dict[Carrier, list[int]] = {}
    for atom in atoms:
        if atom.kind == "book":
            book_runs.setdefault(atom.carrier, []).append(atom.ordinal)
    cursor, rejected, proposed = 1, 0, 0
    for index, item in enumerate(_array(value, 1, "/groups")):
        pointer = f"/groups/{index}"
        row = _object(item, {"class", "source_ordinals", "rejection_reason"}, pointer)
        group_class = _text(
            row["class"],
            r"book_batch|new_trade|historical_trade_seed|instrument_rule|rejected",
            pointer,
        )
        values = _array(row["source_ordinals"], 1, pointer + "/source_ordinals")
        ordinals = [
            _integer(value, 1, len(atoms), pointer + "/source_ordinals") for value in values
        ]
        if ordinals != list(range(cursor, cursor + len(ordinals))):
            _fail("PARTITION_MISMATCH", pointer + "/source_ordinals")
        if group_class == "rejected":
            _text(row["rejection_reason"], r"[A-Z][A-Z0-9_]{0,63}", pointer + "/rejection_reason")
        elif row["rejection_reason"] is not None:
            _fail("INVALID_TYPE_OR_VALUE", pointer + "/rejection_reason")
        members = atoms[cursor - 1 : cursor - 1 + len(ordinals)]
        if len(members) != len(ordinals):
            _fail("PARTITION_MISMATCH", pointer)
        first = members[0]
        if any(
            (atom.carrier, atom.kind, atom.action) != (first.carrier, first.kind, first.action)
            for atom in members
        ):
            _fail("NON_ATOMIC_GROUP", pointer)
        if first.kind == "book":
            if (
                group_class not in ("book_batch", "rejected")
                or ordinals != book_runs[first.carrier]
            ):
                _fail("NON_ATOMIC_GROUP", pointer)
        elif len(members) != 1 or group_class not in (first.kind, "rejected"):
            _fail("NON_ATOMIC_GROUP", pointer)
        counts[group_class] += 1
        if group_class == "rejected":
            rejected += len(members)
        else:
            proposed += 1
        cursor += len(members)
    if cursor != len(atoms) + 1:
        _fail("PARTITION_MISMATCH", "/groups")
    return counts, rejected, proposed


def _multiply(left: int, right: int, pointer: str) -> int:
    if left and abs(right) > _MAX_INTERMEDIATE // abs(left):
        _fail("ARITHMETIC_LIMIT", pointer)
    return left * right


def _add(left: int, right: int, pointer: str) -> int:
    if (right > 0 and left > _MAX_INTERMEDIATE - right) or (
        right < 0 and left < -_MAX_INTERMEDIATE - right
    ):
        _fail("ARITHMETIC_LIMIT", pointer)
    return left + right


def _times(left: Fraction, right: Fraction, pointer: str) -> Fraction:
    return Fraction(
        _multiply(left.numerator, right.numerator, pointer),
        _multiply(left.denominator, right.denominator, pointer),
    )


def _minus(left: Fraction, right: Fraction, pointer: str) -> Fraction:
    first = _multiply(left.numerator, right.denominator, pointer)
    second = _multiply(right.numerator, left.denominator, pointer)
    return Fraction(
        _add(first, -second, pointer),
        _multiply(left.denominator, right.denominator, pointer),
    )


def _over(value: Fraction, quantum: Fraction, pointer: str) -> Fraction:
    return _times(value, Fraction(quantum.denominator, quantum.numerator), pointer)


def _units(atoms: list[_Atom]) -> Row:
    samples: list[Row] = []
    failures = dict.fromkeys(_CHECKS, 0)
    priced = 0
    for atom in atoms:
        if atom.kind == "instrument_rule":
            continue
        pointer = f"/atoms/{atom.ordinal - 1}"
        if atom.price is None or atom.quantity is None or atom.native is None:
            _fail("INVALID_ATOM", pointer)
        priced += 1
        ratios = (
            _over(
                _minus(_times(atom.native, _MULTIPLIER, pointer), atom.quantity, pointer),
                _MULTIPLIER,
                pointer,
            ),
            _over(atom.price, _PRICE_TICK, pointer),
            _over(atom.quantity, _MULTIPLIER, pointer),
            _over(atom.quantity, _ORDER_LOT, pointer),
            _over(_times(atom.price, atom.quantity, pointer), _MULTIPLIER, pointer),
        )
        for index, (predicate, ratio) in enumerate(zip(_CHECKS, ratios, strict=True)):
            passed = ratio.numerator == 0 if index == 0 else ratio.denominator == 1
            if passed:
                continue
            failures[predicate] += 1
            if len(samples) < _MAX_SAMPLES:
                samples.append(
                    {
                        "atom_ordinal": atom.ordinal,
                        "predicate": predicate,
                        "reason": _REASONS[index],
                        "classification": _CLASSIFICATIONS[index],
                        "ratio_numerator": str(ratio.numerator),
                        "ratio_denominator": str(ratio.denominator),
                    }
                )
    total = sum(failures.values())
    if priced == 0:
        status = "NO_APPLICABLE_PRICED_ATOMS"
    elif total == 0:
        status = "NO_FINDINGS"
    else:
        status = "FINDINGS_PRESENT"
    return {
        "status": status,
        "predicate_checks": 5 * priced,
        "findings_total": total,
        "findings_sample_truncated": total > _MAX_SAMPLES,
        "predicate_failure_counts": failures,
        "findings": samples,
    }


def _gates() -> Row:
    return {
        "source_integrity": "NOT_CHECKED",
        "source_rights": "NOT_CHECKED",
        "state_reconstruction": "NOT_EVALUABLE",
        "utc_knowledge": "NOT_EVALUABLE",
        "native_roundtrip": "NOT_PERFORMED",
        "historical_execution": "NOT_EVALUABLE",
        "hypothetical_execution": "NOT_ADMITTED",
        "research_execution": "NOT_ADMITTED",
        "executable": False,
        "data_ready": False,
        "product_spot_supported": False,
        "dataset_store_opened": False,
        "worker_started": False,
        "native_called": False,
        "cutoff_query_implemented": False,
        "clock_translation_implemented": False,
        "budget_reset": False,
        "M1": "DISABLED",
        "M2": "unsupported",
        "model": "PAUSED",
        "external_human": "PENDING",
        "release": "ALPHA/HOLD",
    }


def inspect_spot_fixture(request: bytes) -> Row:
    """Check the entire synthetic fixture before returning any bounded non-executable result."""
    row = _parse(request)
    header: tuple[tuple[str, object], ...] = (
        ("schema_version", 1),
        ("format_id", REQUEST_FORMAT_ID),
        ("contract_sha256", CONTRACT_SHA256),
        ("preflight_contract_sha256", PREFLIGHT_CONTRACT_SHA256),
        ("source_role", "synthetic"),
    )
    for field, expected in header:
        value = row[field]
        if type(value) is not type(expected) or value != expected:
            _fail("UNSUPPORTED_VERSION_OR_CONTRACT", "/" + field)
    case_id = _text(row["case_id"], r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", "/case_id")
    atoms = _atoms(row["atoms"])
    controls = _controls(row["opaque_controls"])
    carriers = _geometry(atoms, controls)
    group_counts, rejected, proposed = _partition(row["groups"], atoms)
    kinds = dict.fromkeys(_KINDS, 0)
    for atom in atoms:
        kinds[atom.kind] += 1
    units = _units(atoms)
    result: Row = {
        "schema_version": 1,
        "format_id": RECEIPT_FORMAT_ID,
        "status": "COMPLETED",
        "contract_sha256": CONTRACT_SHA256,
        "preflight_contract_sha256": PREFLIGHT_CONTRACT_SHA256,
        "request_sha256": hashlib.sha256(request).hexdigest(),
        "source_role": "synthetic",
        "case_id": case_id,
        "scope": "synthetic_fixture_consistency_and_exact_units_only",
        "counts": {
            "atoms": len(atoms),
            "priced_atoms": len(atoms) - kinds["instrument_rule"],
            "groups": sum(group_counts.values()),
            "opaque_controls": len(controls),
            "unique_carriers": carriers,
            "accounted_atoms": len(atoms),
            "rejected_atoms": rejected,
            "proposed_records": proposed,
            "source_atom_kind_counts": kinds,
            "group_class_counts": group_counts,
        },
        "partition_status": (
            "COMPLETE_MAPPING" if rejected == 0 else "COMPLETE_ACCOUNTING_WITH_REJECTIONS"
        ),
        "unit_inspection": units,
        "gates": _gates(),
    }
    encoded = json.dumps(
        result, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    if len(encoded) > MAX_RESULT_BYTES:
        _fail("OUTPUT_TOO_LARGE", "/receipt")
    return result
