"""Frozen synthetic source grammar and exact values, without mapping or I/O."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from math import gcd
from typing import Never, cast

type Row = dict[str, object]

CONTRACT_SHA256 = "3dc298dd5601d47bee21f48b2eb21e0a6d0240d0a44b34b23e8b00b1a36aeb31"
PRODUCT_SPOT_CONTRACT_SHA256 = "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61"
MAX_REQUEST_BYTES = 262_144
MAX_TRANSPORT_BYTES = 2_101_248
MAX_EMBEDDED_BYTES = 196_608
MAX_SOURCE_ATOMS = 256
MAX_PARENT_DISPOSITIONS = 1024
MAX_DERIVED_BYTES = 1_048_576
SOURCE_SCHEMA = "tickwitness.synthetic-spot-source-event.v2"
PARENT_SCHEMA = "tickwitness.synthetic-spot-source-disposition.v2"
REQUEST_FORMAT = "tickwitness.synthetic-spot-source-mapping.v1"

_UINT = r"0|[1-9][0-9]*"
_SINT = r"0|-?[1-9][0-9]*"
_UTC = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,9})?Z"
_DECIMAL = r"(-?)(0|[1-9][0-9]*)(?:[.]([0-9]+))?(?:[eE]([+-]?[0-9]+))?"
_INT64_MAX = (1 << 63) - 1
_ORIGIN = {
    "raw_path",
    "raw_sha256",
    "byte_offset",
    "byte_length",
    "line_number",
    "line_sha256",
    "row_index",
}
_NATIVE = {
    "exchange_timestamp",
    "exchange_timestamp_ns",
    "exchange_transact_time",
    "exchange_transact_time_ns",
    "exchange_primary_time",
    "exchange_primary_time_ns",
    "exchange_primary_time_field",
}
_COMMON = {
    "schema",
    "kind",
    "action",
    "symbol",
    "origin",
    "receive_timestamp",
    "receive_timestamp_ns",
    "clock_basis",
} | _NATIVE
_PRICED = {"side", "price", "native_size", "quantity_btc", "order_lot_ratio", "order_grid_integral"}
_TRADE = {"trade_id", "new_trade", "duplicate_trade_id", "conflicting_trade_id"}
_REQUEST = {
    "format_id",
    "schema_version",
    "contract_sha256",
    "product_spot_contract_sha256",
    "source_role",
    "case_id",
    "source_events_jsonl",
    "parent_dispositions_jsonl",
}
_OBSERVED = {
    "symbol",
    "tickSize",
    "lotSize",
    "underlyingToPositionMultiplier",
    "minNotional",
    "minOrderQty",
    "timestamp",
}
_CODES = frozenset(
    {
        "INVALID_REQUEST",
        "INVALID_UTF8",
        "INVALID_JSON",
        "JSON_DEPTH_LIMIT",
        "DUPLICATE_JSON_KEY",
        "UNKNOWN_FIELD_OR_SCHEMA",
        "INVALID_FIELD_TYPE",
        "INVALID_SOURCE_LEXEME",
        "INVALID_JSONL_FRAMING",
        "INPUT_LIMIT",
        "SOURCE_RECORD_LIMIT",
        "ORIGIN_CONFLICT",
        "SOURCE_ORDER",
        "PARENT_ORDER",
        "ROW_JOIN_MISMATCH",
        "OUTPUT_LIMIT",
        "INVALID_BUNDLE",
        "SOURCE_RELATION",
    }
)
_PRODUCT_CODES = frozenset(
    {
        "INVALID_UTC_CALENDAR",
        "UTC_NS_MISMATCH",
        "UTC_OUT_OF_RANGE",
        "CARRIER_RECEIVE_TIME_MISMATCH",
        "PRIMARY_TIME_MISMATCH",
        "PRODUCT_RATIONAL_LIMIT",
        "NONPOSITIVE_TRADE_PRICE",
        "NONPOSITIVE_TRADE_QUANTITY",
    }
)
_POINTER_FIELDS = (
    _REQUEST
    | _ORIGIN
    | _COMMON
    | _PRICED
    | _TRADE
    | _OBSERVED
    | {
        "numerator",
        "denominator",
        "observed_fields",
        "status",
        "reason",
        "uninterpreted_fields",
        "observations",
        "crosswalk",
        "manifest",
        "<unknown>",
        "request",
        "source_events",
        "parent_dispositions",
        "record",
        "payload",
    }
)


class SpotSourceMappingValidationError(ValueError):
    """Whole-input refusal with bounded fixed diagnostics, never source values."""

    def __init__(self, code: str, field_pointer: str = "/") -> None:
        self.code = code if code in _CODES else "INVALID_REQUEST"
        parts = field_pointer.split("/")[1:] if field_pointer.startswith("/") else []
        if (
            len(field_pointer) > 256
            or len(parts) > 16
            or any(
                p not in _POINTER_FIELDS and not re.fullmatch(r"[0-9]{1,6}", p) for p in parts if p
            )
        ):
            field_pointer = "/"
        self.field_pointer = field_pointer if field_pointer.startswith("/") else "/"
        super().__init__(f"{self.code} at {self.field_pointer}")


class ProductRepresentationError(ValueError):
    """A complete carrier cannot be represented; this is not a source exception."""

    def __init__(self, code: str) -> None:
        self.code = code if code in _PRODUCT_CODES else "PRODUCT_RATIONAL_LIMIT"
        super().__init__(self.code)


@dataclass(frozen=True, slots=True)
class ExactRational:
    numerator: int
    denominator: int


@dataclass(frozen=True, slots=True)
class UtcTime:
    lexeme: str | None
    ns: str | None


@dataclass(frozen=True, slots=True)
class Carrier:
    raw_path: str
    raw_sha256: str
    byte_offset: int
    byte_length: int
    line_number: int
    line_sha256: str


@dataclass(frozen=True, slots=True)
class Origin:
    carrier: Carrier
    row_index: int | None


@dataclass(frozen=True, slots=True)
class NativeTimes:
    timestamp: UtcTime | None
    transact_time: UtcTime | None
    primary: UtcTime | None
    primary_field: str | None


@dataclass(frozen=True, slots=True)
class PricedFields:
    side: str
    price: ExactRational
    price_lexeme: str
    native_size: int
    quantity_btc: ExactRational
    order_lot_ratio: ExactRational
    order_grid_integral: bool
    native_id: str | None


@dataclass(frozen=True, slots=True)
class TradeFields:
    trade_id: str
    new_trade: bool
    duplicate_trade_id: bool
    conflicting_trade_id: bool


@dataclass(frozen=True, slots=True)
class ObservedField:
    name: str
    lexeme: str | None
    value: ExactRational | UtcTime | None


@dataclass(frozen=True, slots=True)
class SourceEvent:
    ordinal: int
    line_sha256: str
    kind: str
    action: str
    origin: Origin
    receive: UtcTime
    native_times: NativeTimes
    priced: PricedFields | None
    trade: TradeFields | None
    observed_fields: tuple[ObservedField, ...]


@dataclass(frozen=True, slots=True)
class ParentDisposition:
    ordinal: int
    line_sha256: str
    kind: str
    status: str
    origin: Origin
    uninterpreted_fields: tuple[str, ...]
    reason: str | None


@dataclass(frozen=True, slots=True)
class ParsedSyntheticSpotSource:
    request_sha256: str
    case_id: str
    source_events_bytes: bytes
    dispositions_bytes: bytes
    events: tuple[SourceEvent, ...]
    parents: tuple[ParentDisposition, ...]


def _fail(code: str, pointer: str = "/") -> Never:
    raise SpotSourceMappingValidationError(code, pointer)


def _object(value: object, fields: set[str], pointer: str) -> Row:
    if type(value) is not dict:
        _fail("INVALID_FIELD_TYPE", pointer)
    row = cast("Row", value)
    if row.keys() != fields:
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer.rstrip("/") + "/<unknown>")
    return row


def _text(value: object, pattern: str, pointer: str) -> str:
    if type(value) is not str or re.fullmatch(pattern, value) is None:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    return value


def _integer(value: object, minimum: int, pointer: str) -> int:
    if type(value) is not int or not minimum <= value <= _INT64_MAX:
        _fail("INVALID_FIELD_TYPE", pointer)
    return value


def _bool(value: object, pointer: str) -> bool:
    if type(value) is not bool:
        _fail("INVALID_FIELD_TYPE", pointer)
    return value


def _unique(pairs: list[tuple[str, object]]) -> Row:
    result: Row = {}
    for key, value in pairs:
        if key in result:
            _fail("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _json_integer(value: str) -> int:
    if len(value) > 21:
        _fail("INVALID_SOURCE_LEXEME")
    return int(value)


def _reject_number(_value: str) -> Never:
    _fail("INVALID_JSON")


def _depth(text: str) -> None:
    depth = 0
    quoted = False
    escaped = False
    for character in text:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in "[{":
            depth += 1
            if depth > 16:
                _fail("JSON_DEPTH_LIMIT")
        elif character in "]}":
            depth -= 1


def _unicode(value: object, depth: int = 1) -> None:
    if depth > 16:
        _fail("JSON_DEPTH_LIMIT")
    if isinstance(value, str):
        if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
            _fail("INVALID_UTF8")
    elif isinstance(value, list):
        for item in value:
            _unicode(item, depth + 1)
    elif isinstance(value, dict):
        for key, item in value.items():
            _unicode(key, depth + 1)
            _unicode(item, depth + 1)


def _parse(raw: bytes) -> object:
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        _fail("INVALID_UTF8")
    if text.startswith("\ufeff"):
        _fail("INVALID_UTF8")
    _depth(text)
    try:
        result: object = json.loads(
            text,
            object_pairs_hook=_unique,
            parse_int=_json_integer,
            parse_float=_reject_number,
            parse_constant=_reject_number,
        )
    except (json.JSONDecodeError, RecursionError):
        _fail("INVALID_JSON")
    _unicode(result)
    return result


def _ns(value: object, pointer: str) -> str:
    text = _text(value, _SINT, pointer)
    if len(text) > 21:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    return text


def _uint63(value: object, pointer: str) -> str:
    text = _text(value, _UINT, pointer)
    if len(text) > 19 or int(text) > _INT64_MAX:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    return text


def exact_decimal(value: object, pointer: str = "/") -> ExactRational:
    """Interpret a source decimal exactly; product256-bit eligibility is later."""
    if type(value) is not str or len(value) > 128:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    match = re.fullmatch(_DECIMAL, value)
    if match is None or sum(character.isdigit() for character in value) > 80:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    sign, integer, fraction, exponent = match.groups()
    fraction = fraction or ""
    exponent_value = int(exponent) if exponent else 0
    if abs(exponent_value) > 18:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    numerator = int(integer + fraction)
    if sign:
        numerator = -numerator
    scale = len(fraction) - exponent_value
    denominator = 10**scale if scale > 0 else 1
    if scale < 0:
        numerator *= 10 ** (-scale)
    if max(abs(numerator).bit_length(), denominator.bit_length()) > 1024:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    divisor = gcd(numerator, denominator)
    return ExactRational(numerator // divisor, denominator // divisor)


def _rational(value: object, pointer: str) -> ExactRational:
    row = _object(value, {"numerator", "denominator"}, pointer)
    numerator = _text(row["numerator"], _UINT, pointer + "/numerator")
    denominator = _text(row["denominator"], r"[1-9][0-9]*", pointer + "/denominator")
    if len(numerator) > 78 or len(denominator) > 78:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    n, d = int(numerator), int(denominator)
    if max(n.bit_length(), d.bit_length()) > 256 or gcd(n, d) != 1:
        _fail("INVALID_SOURCE_LEXEME", pointer)
    return ExactRational(n, d)


def _utc_pair(raw: object, ns: object, pointer: str) -> UtcTime | None:
    if raw is None and ns is None:
        return None
    lexeme = None if raw is None else _text(raw, _UTC, pointer)
    published = None if ns is None else _ns(ns, pointer + "_ns")
    return UtcTime(lexeme, published)


def exact_utc_ns(value: UtcTime, *, published_ns_required: bool = True) -> int:
    """Validate product UTC without float, imputation or source-type relabeling."""
    raw = value.lexeme
    if raw is None:
        raise ProductRepresentationError("UTC_NS_MISMATCH")
    if re.fullmatch(_UTC, raw) is None:
        raise ProductRepresentationError("INVALID_UTC_CALENDAR")
    try:
        instant = datetime(
            int(raw[0:4]),
            int(raw[5:7]),
            int(raw[8:10]),
            int(raw[11:13]),
            int(raw[14:16]),
            int(raw[17:19]),
            tzinfo=UTC,
        )
    except ValueError:
        raise ProductRepresentationError("INVALID_UTC_CALENDAR") from None
    remainder = raw[19:-1]
    fraction = int(remainder[1:].ljust(9, "0")) if remainder else 0
    delta = instant - datetime(1970, 1, 1, tzinfo=UTC)
    computed = (delta.days * 86400 + delta.seconds) * 1_000_000_000 + fraction
    if published_ns_required and (
        value.ns is None
        or len(value.ns) > 21
        or re.fullmatch(_SINT, value.ns) is None
        or int(value.ns) != computed
    ):
        raise ProductRepresentationError("UTC_NS_MISMATCH")
    if not -(1 << 63) <= computed <= _INT64_MAX:
        raise ProductRepresentationError("UTC_OUT_OF_RANGE")
    return computed


def _origin(value: object, *, line: bool, pointer: str) -> Origin:
    row = _object(value, _ORIGIN, pointer)
    if row["raw_path"] != "synthetic-fixture.ndjson":
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/raw_path")
    raw_sha = _text(row["raw_sha256"], r"[0-9a-f]{64}", pointer + "/raw_sha256")
    line_sha = _text(row["line_sha256"], r"[0-9a-f]{64}", pointer + "/line_sha256")
    offset = _integer(row["byte_offset"], 0, pointer + "/byte_offset")
    length = _integer(row["byte_length"], 1, pointer + "/byte_length")
    number = _integer(row["line_number"], 1, pointer + "/line_number")
    if offset + length > _INT64_MAX:
        _fail("INVALID_SOURCE_LEXEME", pointer + "/byte_length")
    index = row["row_index"]
    if line:
        if index is not None:
            _fail("SOURCE_RELATION", pointer + "/row_index")
    else:
        index = _integer(index, 0, pointer + "/row_index")
    return Origin(
        Carrier("synthetic-fixture.ndjson", raw_sha, offset, length, number, line_sha),
        index,
    )


def _observed(value: object, pointer: str) -> tuple[ObservedField, ...]:
    if type(value) is not dict:
        _fail("INVALID_FIELD_TYPE", pointer)
    row = cast("Row", value)
    if row.keys() - _OBSERVED or row.get("symbol") != "XBT_USDT":
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/<unknown>")
    fields: list[ObservedField] = []
    for key, raw in row.items():
        if key == "symbol":
            fields.append(ObservedField(key, "XBT_USDT", None))
        elif raw is None:
            fields.append(ObservedField(key, None, None))
        elif key == "timestamp":
            text = _text(raw, _UTC, pointer + "/timestamp")
            fields.append(ObservedField(key, text, UtcTime(text, None)))
        else:
            number = exact_decimal(raw, pointer + "/" + key)
            fields.append(ObservedField(key, cast("str", raw), number))
    return tuple(fields)


def _event(value: object, raw: bytes, ordinal: int) -> SourceEvent:
    pointer = "/source_events_jsonl/" + str(ordinal)
    if type(value) is not dict:
        _fail("INVALID_FIELD_TYPE", pointer)
    kind = value.get("kind")
    additions = {
        "book": _PRICED | {"native_id"},
        "trade": _PRICED | _TRADE,
        "instrument": {"observed_fields"},
        "instrument_delete": set(),
    }
    if type(kind) is not str or kind not in additions:
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/kind")
    row = _object(value, _COMMON | additions[kind], pointer)
    if row["schema"] != SOURCE_SCHEMA or row["symbol"] != "XBT_USDT":
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/schema")
    if row["clock_basis"] != "vendor_receive_order":
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/clock_basis")
    actions = {
        "book": {"partial", "insert", "update", "delete"},
        "trade": {"partial", "insert"},
        "instrument": {"partial", "insert", "update"},
        "instrument_delete": {"delete"},
    }
    action = row["action"]
    if type(action) is not str or action not in actions[kind]:
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/action")
    receive = UtcTime(
        _text(row["receive_timestamp"], _UTC, pointer + "/receive_timestamp"),
        _ns(row["receive_timestamp_ns"], pointer + "/receive_timestamp_ns"),
    )
    native = NativeTimes(
        _utc_pair(
            row["exchange_timestamp"], row["exchange_timestamp_ns"], pointer + "/exchange_timestamp"
        ),
        _utc_pair(
            row["exchange_transact_time"],
            row["exchange_transact_time_ns"],
            pointer + "/exchange_transact_time",
        ),
        _utc_pair(
            row["exchange_primary_time"],
            row["exchange_primary_time_ns"],
            pointer + "/exchange_primary_time",
        ),
        cast("str | None", row["exchange_primary_time_field"]),
    )
    if row["exchange_primary_time_field"] is not None and row[
        "exchange_primary_time_field"
    ] not in ("timestamp", "transactTime"):
        _fail("INVALID_SOURCE_LEXEME", pointer + "/exchange_primary_time_field")
    priced: PricedFields | None = None
    trade: TradeFields | None = None
    observed: tuple[ObservedField, ...] = ()
    if kind in {"book", "trade"}:
        side = _text(row["side"], r"Buy|Sell", pointer + "/side")
        price = exact_decimal(row["price"], pointer + "/price")
        size = int(_uint63(row["native_size"], pointer + "/native_size"))
        quantity = _rational(row["quantity_btc"], pointer + "/quantity_btc")
        lot = _rational(row["order_lot_ratio"], pointer + "/order_lot_ratio")
        grid = _bool(row["order_grid_integral"], pointer + "/order_grid_integral")
        if grid != (lot.denominator == 1):
            _fail("SOURCE_RELATION", pointer + "/order_grid_integral")
        native_id = _uint63(row["native_id"], pointer + "/native_id") if kind == "book" else None
        priced = PricedFields(
            side, price, cast("str", row["price"]), size, quantity, lot, grid, native_id
        )
    if kind == "trade":
        trade_id = row["trade_id"]
        if type(trade_id) is not str or not 1 <= len(trade_id) <= 256:
            _fail("INVALID_FIELD_TYPE", pointer + "/trade_id")
        new = _bool(row["new_trade"], pointer + "/new_trade")
        duplicate = _bool(row["duplicate_trade_id"], pointer + "/duplicate_trade_id")
        conflict = _bool(row["conflicting_trade_id"], pointer + "/conflicting_trade_id")
        if new != (action == "insert") or (conflict and not duplicate):
            _fail("SOURCE_RELATION", pointer + "/new_trade")
        trade = TradeFields(trade_id, new, duplicate, conflict)
    if kind == "instrument":
        observed = _observed(row["observed_fields"], pointer + "/observed_fields")
    return SourceEvent(
        ordinal,
        hashlib.sha256(raw).hexdigest(),
        kind,
        action,
        _origin(row["origin"], line=False, pointer=pointer + "/origin"),
        receive,
        native,
        priced,
        trade,
        observed,
    )


def _disposition(value: object, raw: bytes, ordinal: int) -> ParentDisposition:
    pointer = "/parent_dispositions_jsonl/" + str(ordinal)
    if type(value) is not dict:
        _fail("INVALID_FIELD_TYPE", pointer)
    row = cast("Row", value)
    status = _text(row.get("status"), r"[a-z][a-z0-9_]{0,63}", pointer + "/status")
    base = {"schema", "kind", "origin", "status"}
    kind = row.get("kind")
    if kind == "line":
        if status in {"parsed", "control", "unsupported"}:
            fields = base | {"uninterpreted_fields"}
        elif status == "disconnect":
            fields = base
        elif status == "rejected":
            fields = base | {"reason"}
            if "uninterpreted_fields" in row:
                fields |= {"uninterpreted_fields"}
        else:
            _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/status")
    elif kind == "row":
        fields = base if status == "unsupported" else base | {"uninterpreted_fields"}
    else:
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/kind")
    row = _object(row, fields, pointer)
    if row["schema"] != PARENT_SCHEMA:
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer + "/schema")
    names: tuple[str, ...] = ()
    if "uninterpreted_fields" in row:
        values = row["uninterpreted_fields"]
        if type(values) is not list or len(values) > 256:
            _fail("INVALID_FIELD_TYPE", pointer + "/uninterpreted_fields")
        texts: list[str] = []
        for name in values:
            if type(name) is not str or not 1 <= len(name) <= 256:
                _fail("INVALID_FIELD_TYPE", pointer + "/uninterpreted_fields")
            texts.append(name)
        if texts != sorted(set(texts)):
            _fail("SOURCE_RELATION", pointer + "/uninterpreted_fields")
        names = tuple(texts)
    reason = (
        None
        if "reason" not in row
        else _text(row["reason"], r"[a-z][a-z0-9_]{0,63}", pointer + "/reason")
    )
    return ParentDisposition(
        ordinal,
        hashlib.sha256(raw).hexdigest(),
        kind,
        status,
        _origin(row["origin"], line=kind == "line", pointer=pointer + "/origin"),
        names,
        reason,
    )


def _lines(raw: bytes, maximum: int, pointer: str) -> list[bytes]:
    if not raw or not raw.endswith(b"\n") or b"\r" in raw or raw.startswith(b"\xef\xbb\xbf"):
        _fail("INVALID_JSONL_FRAMING", pointer)
    parts = raw.split(b"\n")[:-1]
    if any(not part.strip() for part in parts):
        _fail("INVALID_JSONL_FRAMING", pointer)
    if len(parts) > maximum:
        _fail("SOURCE_RECORD_LIMIT", pointer)
    return [part + b"\n" for part in parts]


def parse_synthetic_source_mapping(request: bytes) -> ParsedSyntheticSpotSource:
    """Parse only source grammar/types; no cross-record mapping or actual input."""
    if type(request) is not bytes:
        _fail("INVALID_REQUEST")
    if len(request) > MAX_REQUEST_BYTES:
        _fail("INPUT_LIMIT")
    row = _object(_parse(request), _REQUEST, "/")
    if (
        row["format_id"] != REQUEST_FORMAT
        or type(row["schema_version"]) is not int
        or row["schema_version"] != 1
        or row["contract_sha256"] != CONTRACT_SHA256
        or row["product_spot_contract_sha256"] != PRODUCT_SPOT_CONTRACT_SHA256
        or row["source_role"] != "ORIGINAL_SYNTHETIC"
    ):
        _fail("INVALID_REQUEST")
    case_id = _text(row["case_id"], r"[A-Za-z][A-Za-z0-9_-]{0,63}", "/case_id")
    streams: list[bytes] = []
    for field in ("source_events_jsonl", "parent_dispositions_jsonl"):
        value = row[field]
        if type(value) is not str:
            _fail("INVALID_FIELD_TYPE", "/" + field)
        streams.append(value.encode("utf-8", errors="strict"))
    if sum(map(len, streams)) > MAX_EMBEDDED_BYTES:
        _fail("INPUT_LIMIT")
    source, parents = streams
    events = tuple(
        _event(_parse(raw), raw, ordinal)
        for ordinal, raw in enumerate(_lines(source, MAX_SOURCE_ATOMS, "/source_events_jsonl"))
    )
    dispositions = tuple(
        _disposition(_parse(raw), raw, ordinal)
        for ordinal, raw in enumerate(
            _lines(parents, MAX_PARENT_DISPOSITIONS, "/parent_dispositions_jsonl")
        )
    )
    return ParsedSyntheticSpotSource(
        hashlib.sha256(request).hexdigest(), case_id, source, parents, events, dispositions
    )
