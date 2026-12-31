"""Pure, local carrier drafts; no whole-source qualification or execution authority."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction
from math import gcd
from typing import Literal, Never, cast

type Row = dict[str, object]

_INT64_MAX = (1 << 63) - 1
_RECORD_BYTES = 2 * 1024 * 1024
_SOURCE_BYTES = 8 * 1024 * 1024
_PARENT_BYTES = 16 * 1024 * 1024
_OUTPUT_BYTES = 16 * 1024 * 1024
_SOURCE_RECORDS = 10_000
_PARENT_RECORDS = 100_000
_UINT = r"0|[1-9][0-9]*"
_SINT = r"0|-?[1-9][0-9]*"
_UTC = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,9})?Z"
_NUMBER = r"(-?)(0|[1-9][0-9]*)(?:[.]([0-9]+))?(?:[eE]([+-]?[0-9]+))?"
_IDENTIFIER = r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}"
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
_EXTRA = {
    "book": _PRICED | {"native_id"},
    "trade": _PRICED | {"trade_id", "new_trade", "duplicate_trade_id", "conflicting_trade_id"},
    "instrument": {"observed_fields"},
    "instrument_delete": set(),
}
_ACTIONS = {
    "book": {"partial", "insert", "update", "delete"},
    "trade": {"partial", "insert"},
    "instrument": {"partial", "insert", "update"},
    "instrument_delete": {"delete"},
}
_RULE_ORDER = (
    "tickSize",
    "lotSize",
    "minOrderQty",
    "underlyingToPositionMultiplier",
    "minNotional",
    "timestamp",
)
_STRUCTURAL_CODES = frozenset(
    {
        "INVALID_CONTEXT",
        "SOURCE_SCHEMA_FAILURE",
        "SOURCE_TOPOLOGY_FAILURE",
        "SOURCE_JOIN_FAILURE",
        "SOURCE_LIMIT",
    }
)
_CARRIER_CODES = frozenset(
    {
        "MIXED_SOURCE_CARRIER",
        "INVALID_PUBLISHED_UTC",
        "CARRIER_RECEIVE_TIME_MISMATCH",
        "NONPOSITIVE_PRICE",
        "NONPOSITIVE_TRADE_QUANTITY",
        "SOURCE_QUANTITY_MISMATCH",
        "SOURCE_ORDER_LOT_MISMATCH",
        "CARRIER_RATIONAL_LIMIT",
        "CARRIER_ARITHMETIC_LIMIT",
        "RULE_PROFILE_VALUE_MISMATCH",
        "UNQUALIFIED_SOURCE_RULE_UNITS",
        "CARRIER_PRODUCT_LIMIT",
        "CONTROL_RECORD_LIMIT",
    }
)


class ActualCarrierValidationError(ValueError):
    """Closed structural refusal without source text, names or values."""

    def __init__(self, code: str) -> None:
        self.code = code if type(code) is str and code in _STRUCTURAL_CODES else "INVALID_CONTEXT"
        super().__init__(self.code)


def _fail(code: str = "SOURCE_SCHEMA_FAILURE") -> Never:
    raise ActualCarrierValidationError(code)


@dataclass(frozen=True, slots=True)
class DtoLine:
    """An original zero-based file coordinate and its complete immutable LF line."""

    ordinal: int
    raw: bytes

    def __post_init__(self) -> None:
        if type(self.ordinal) is not int or self.ordinal < 0 or type(self.raw) is not bytes:
            _fail("INVALID_CONTEXT")


@dataclass(frozen=True, slots=True)
class ActualCarrierResult:
    """Local drafts and links, never an accepted observation bundle or manifest."""

    status: Literal["MAPPED_CARRIER", "REJECTED_CARRIER"]
    draft_records: tuple[bytes, ...]
    carrier_link: bytes
    atom_links: tuple[bytes, ...]
    reason_code: str | None
    causal_source_row_index: int | None
    next_segment: int

    def __post_init__(self) -> None:
        if (
            type(self.status) is not str
            or self.status not in {"MAPPED_CARRIER", "REJECTED_CARRIER"}
            or type(self.draft_records) is not tuple
            or type(self.atom_links) is not tuple
            or any(type(item) is not bytes for item in self.draft_records + self.atom_links)
            or type(self.carrier_link) is not bytes
            or (self.reason_code is not None and type(self.reason_code) is not str)
            or type(self.next_segment) is not int
            or not 0 <= self.next_segment <= _INT64_MAX
            or (
                self.causal_source_row_index is not None
                and (
                    type(self.causal_source_row_index) is not int
                    or not 0 <= self.causal_source_row_index <= _INT64_MAX
                )
            )
        ):
            _fail("INVALID_CONTEXT")
        if self.status == "REJECTED_CARRIER":
            if self.draft_records or self.reason_code not in _CARRIER_CODES:
                _fail("INVALID_CONTEXT")
        elif self.reason_code is not None or self.causal_source_row_index is not None:
            _fail("INVALID_CONTEXT")


@dataclass(frozen=True, slots=True)
class _Carrier:
    raw_path: str
    raw_sha256: str
    byte_offset: int
    byte_length: int
    line_number: int
    line_sha256: str

    def document(self) -> Row:
        return {
            "raw_path": self.raw_path,
            "raw_sha256": self.raw_sha256,
            "byte_offset": self.byte_offset,
            "byte_length": self.byte_length,
            "line_number": self.line_number,
            "line_sha256": self.line_sha256,
        }


@dataclass(frozen=True, slots=True)
class _Origin:
    carrier: _Carrier
    row_index: int | None


@dataclass(frozen=True, slots=True)
class _Time:
    lexeme: str
    ns: str


@dataclass(frozen=True, slots=True)
class _Native:
    timestamp: _Time | None
    transact_time: _Time | None
    primary_field: str | None


@dataclass(frozen=True, slots=True)
class _Priced:
    side: str
    price: Fraction
    native_size: int
    quantity: Fraction
    order_lot: Fraction
    native_id: str | None


@dataclass(frozen=True, slots=True)
class _Trade:
    trade_id: str
    duplicate: bool
    conflicting: bool


@dataclass(frozen=True, slots=True)
class _Event:
    line: DtoLine
    kind: str
    action: str
    origin: _Origin
    receive: _Time
    native: _Native
    priced: _Priced | None
    trade: _Trade | None
    observed: tuple[tuple[str, str | None], ...]


@dataclass(frozen=True, slots=True)
class _Parent:
    line: DtoLine
    kind: str
    status: str
    origin: _Origin
    names: tuple[str, ...]


class _RepresentationFailure(ValueError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _object(value: object, fields: set[str] | None = None) -> Row:
    if type(value) is not dict:
        _fail()
    row = cast("Row", value)
    if fields is not None and row.keys() != fields:
        _fail()
    return row


def _text(value: object, pattern: str) -> str:
    if type(value) is not str or re.fullmatch(pattern, value) is None:
        _fail()
    return value


def _integer(value: object, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= _INT64_MAX:
        _fail()
    return value


def _boolean(value: object) -> bool:
    if type(value) is not bool:
        _fail()
    return value


def _unique(pairs: list[tuple[str, object]]) -> Row:
    row: Row = {}
    for key, value in pairs:
        if key in row:
            _fail()
        row[key] = value
    return row


def _json_integer(value: str) -> int:
    if len(value) > 19 or re.fullmatch(_UINT, value) is None:
        _fail()
    return _integer(int(value))


def _reject_number(_value: str) -> Never:
    _fail()


def _unicode(value: object) -> None:
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
    elif isinstance(value, dict):
        for key, item in value.items():
            _unicode(key)
            _unicode(item)
    elif isinstance(value, list):
        for item in value:
            _unicode(item)


def _parse(line: DtoLine) -> Row:
    raw = line.raw
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1 or b"\r" in raw:
        _fail()
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        _fail()
    if text.startswith("\ufeff") or not text.strip():
        _fail()
    depth, quoted, escaped = 0, False, False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > 16:
                _fail()
        elif char in "]}":
            depth -= 1
    try:
        value: object = json.loads(
            text,
            object_pairs_hook=_unique,
            parse_int=_json_integer,
            parse_float=_reject_number,
            parse_constant=_reject_number,
        )
        _unicode(value)
    except ActualCarrierValidationError:
        raise
    except (ValueError, RecursionError, UnicodeError):
        _fail()
    return _object(value)


def _native_integer(value: object) -> str:
    text = _text(value, _UINT)
    if len(text) > 19 or int(text) > _INT64_MAX:
        _fail()
    return text


def _ns(value: object) -> str:
    text = _text(value, _SINT)
    if len(text.lstrip("-")) > 21:
        _fail()
    return text


def _decimal(value: object) -> Fraction:
    if type(value) is not str or len(value) > 128:
        _fail()
    match = re.fullmatch(_NUMBER, value)
    if match is None or sum(char.isdigit() for char in value) > 80:
        _fail()
    sign, integer, fraction, exponent = match.groups()
    fraction = fraction or ""
    power = int(exponent) if exponent else 0
    if abs(power) > 18:
        _fail()
    numerator = int(integer + fraction) * (-1 if sign else 1)
    scale = len(fraction) - power
    if scale < 0:
        return Fraction(numerator * 10 ** (-scale), 1)
    return Fraction(numerator, 10**scale)


def _source_rational(value: object) -> Fraction:
    row = _object(value, {"numerator", "denominator"})
    numerator = _text(row["numerator"], _UINT)
    denominator = _text(row["denominator"], r"[1-9][0-9]*")
    if len(numerator) > 78 or len(denominator) > 78:
        _fail()
    n, d = int(numerator), int(denominator)
    if max(n.bit_length(), d.bit_length()) > 256 or gcd(n, d) != 1:
        _fail()
    return Fraction(n, d)


def _origin(value: object, *, line: bool) -> _Origin:
    row = _object(value, _ORIGIN)
    carrier = _Carrier(
        _text(row["raw_path"], r"raw-0[0-9][.]ndjson"),
        _text(row["raw_sha256"], r"[0-9a-f]{64}"),
        _integer(row["byte_offset"]),
        _integer(row["byte_length"], 1),
        _integer(row["line_number"], 1),
        _text(row["line_sha256"], r"[0-9a-f]{64}"),
    )
    if line:
        if row["row_index"] is not None:
            _fail()
        return _Origin(carrier, None)
    return _Origin(carrier, _integer(row["row_index"]))


def _time(lexeme: object, ns: object) -> _Time:
    return _Time(_text(lexeme, _UTC), _ns(ns))


def _optional_time(lexeme: object, ns: object) -> _Time | None:
    if lexeme is None and ns is None:
        return None
    return _time(lexeme, ns)


def _native(row: Row) -> _Native:
    timestamp = _optional_time(row["exchange_timestamp"], row["exchange_timestamp_ns"])
    transact = _optional_time(row["exchange_transact_time"], row["exchange_transact_time_ns"])
    primary = _optional_time(row["exchange_primary_time"], row["exchange_primary_time_ns"])
    expected = timestamp if timestamp is not None else transact
    field = "timestamp" if timestamp is not None else "transactTime" if transact else None
    if row["exchange_primary_time_field"] != field or primary != expected:
        _fail()
    return _Native(timestamp, transact, field)


def _observed(value: object) -> tuple[tuple[str, str | None], ...]:
    row = _object(value)
    if row.keys() - {"symbol", *_RULE_ORDER} or row.get("symbol") != "XBT_USDT":
        _fail()
    fields: list[tuple[str, str | None]] = []
    for name in _RULE_ORDER:
        if name not in row:
            continue
        value = row[name]
        if value is None:
            fields.append((name, None))
        elif name == "timestamp":
            fields.append((name, _text(value, _UTC)))
        else:
            _decimal(value)
            fields.append((name, cast("str", value)))
    return tuple(fields)


def _event(line: DtoLine) -> _Event:
    row = _parse(line)
    kind = _text(row.get("kind"), r"book|trade|instrument|instrument_delete")
    row = _object(row, _COMMON | _EXTRA[kind])
    if (
        row["schema"] != "tardis-bitmex-offline-source-event/v2"
        or row["symbol"] != "XBT_USDT"
        or row["clock_basis"] != "vendor_receive_order"
    ):
        _fail()
    action = _text(row["action"], r"partial|insert|update|delete")
    if action not in _ACTIONS[kind]:
        _fail()
    receive = _time(row["receive_timestamp"], row["receive_timestamp_ns"])
    native = _native(row)
    priced = None
    trade = None
    observed: tuple[tuple[str, str | None], ...] = ()
    if kind in {"book", "trade"}:
        quantity = _source_rational(row["quantity_btc"])
        lot = _source_rational(row["order_lot_ratio"])
        if _boolean(row["order_grid_integral"]) != (lot.denominator == 1):
            _fail()
        priced = _Priced(
            _text(row["side"], r"Buy|Sell"),
            _decimal(row["price"]),
            int(_native_integer(row["native_size"])),
            quantity,
            lot,
            _native_integer(row["native_id"]) if kind == "book" else None,
        )
    if kind == "trade":
        trade_id = row["trade_id"]
        if type(trade_id) is not str or not 1 <= len(trade_id) <= 256:
            _fail()
        new = _boolean(row["new_trade"])
        duplicate = _boolean(row["duplicate_trade_id"])
        conflict = _boolean(row["conflicting_trade_id"])
        if new != (action == "insert") or (conflict and not duplicate):
            _fail()
        trade = _Trade(trade_id, duplicate, conflict)
    elif kind == "instrument":
        observed = _observed(row["observed_fields"])
    return _Event(
        line,
        kind,
        action,
        _origin(row["origin"], line=False),
        receive,
        native,
        priced,
        trade,
        observed,
    )


def _names(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        _fail()
    result: list[str] = []
    for name in cast("list[object]", value):
        if type(name) is not str or (result and name <= result[-1]):
            _fail()
        result.append(name)
    return tuple(result)


def _parent(line: DtoLine) -> _Parent:
    row = _parse(line)
    kind = _text(row.get("kind"), r"line|row")
    status = _text(row.get("status"), r"[a-z][a-z0-9_]{0,63}")
    fields = {"schema", "kind", "origin", "status"}
    if kind == "line":
        if status in {"parsed", "control", "unsupported"}:
            fields |= {"uninterpreted_fields"}
        elif status == "rejected":
            fields |= {"reason"}
            _text(row.get("reason"), r"[a-z][a-z0-9_]{0,63}")
            if "uninterpreted_fields" in row:
                fields |= {"uninterpreted_fields"}
        elif status != "disconnect":
            _fail()
    elif status != "unsupported":
        fields |= {"uninterpreted_fields"}
    row = _object(row, fields)
    if row["schema"] != "tardis-bitmex-offline-disposition/v2":
        _fail()
    names = _names(row["uninterpreted_fields"]) if "uninterpreted_fields" in row else ()
    return _Parent(line, kind, status, _origin(row["origin"], line=kind == "line"), names)


def _input_limits(events: tuple[DtoLine, ...], parents: tuple[DtoLine, ...]) -> None:
    if type(events) is not tuple or type(parents) is not tuple:
        _fail("INVALID_CONTEXT")
    for lines, count, maximum in (
        (events, _SOURCE_RECORDS, _SOURCE_BYTES),
        (parents, _PARENT_RECORDS, _PARENT_BYTES),
    ):
        if len(lines) > count:
            _fail("SOURCE_LIMIT")
        total = 0
        previous: int | None = None
        for line in lines:
            if type(line) is not DtoLine:
                _fail("INVALID_CONTEXT")
            if type(line.ordinal) is not int or line.ordinal < 0 or type(line.raw) is not bytes:
                _fail("INVALID_CONTEXT")
            if line.ordinal >= count or len(line.raw) > _RECORD_BYTES:
                _fail("SOURCE_LIMIT")
            if previous is not None and line.ordinal != previous + 1:
                _fail("SOURCE_TOPOLOGY_FAILURE")
            previous = line.ordinal
            total += len(line.raw)
        if total > maximum:
            _fail("SOURCE_LIMIT")


def _joins(events: tuple[_Event, ...], parents: tuple[_Parent, ...]) -> None:
    if not parents or parents[0].kind != "line":
        _fail("SOURCE_TOPOLOGY_FAILURE")
    carrier = parents[0].origin.carrier
    for index, parent in enumerate(parents[1:]):
        if (
            parent.kind != "row"
            or parent.origin.carrier != carrier
            or parent.origin.row_index != index
        ):
            _fail("SOURCE_TOPOLOGY_FAILURE")
    previous = -1
    for event in events:
        row = event.origin.row_index
        if event.origin.carrier != carrier or row is None or row <= previous:
            _fail("SOURCE_TOPOLOGY_FAILURE")
        previous = row
    source_rows = {event.origin.row_index for event in events}
    applied = {parent.origin.row_index for parent in parents[1:] if parent.status == "applied"}
    if source_rows != applied or (applied and parents[0].status != "parsed"):
        _fail("SOURCE_JOIN_FAILURE")


def _utc_value(value: _Time, *, compare_ns: bool = True) -> int:
    raw = value.lexeme
    try:
        instant = datetime(
            int(raw[:4]),
            int(raw[5:7]),
            int(raw[8:10]),
            int(raw[11:13]),
            int(raw[14:16]),
            int(raw[17:19]),
            tzinfo=UTC,
        )
    except ValueError:
        raise _RepresentationFailure("INVALID_PUBLISHED_UTC") from None
    remainder = raw[19:-1]
    fraction = int(remainder[1:].ljust(9, "0")) if remainder else 0
    delta = instant - datetime(1970, 1, 1, tzinfo=UTC)
    computed = (delta.days * 86400 + delta.seconds) * 1_000_000_000 + fraction
    if not -(1 << 63) <= computed <= _INT64_MAX or (compare_ns and int(value.ns) != computed):
        raise _RepresentationFailure("INVALID_PUBLISHED_UTC")
    return computed


def _bounded(value: Fraction) -> None:
    if max(abs(value.numerator).bit_length(), value.denominator.bit_length()) > 1024:
        raise _RepresentationFailure("CARRIER_ARITHMETIC_LIMIT")
    if max(abs(value.numerator).bit_length(), value.denominator.bit_length()) > 256:
        raise _RepresentationFailure("CARRIER_RATIONAL_LIMIT")


def _rule_values(event: _Event) -> None:
    expected = {
        "tickSize": Fraction(1, 2),
        "lotSize": Fraction(10_000),
        "minOrderQty": Fraction(10_000),
        "underlyingToPositionMultiplier": Fraction(100_000_000),
    }
    for name, raw in event.observed:
        if raw is None:
            continue
        if name == "timestamp":
            _utc_value(_Time(raw, "0"), compare_ns=False)
        elif name == "minNotional":
            raise _RepresentationFailure("UNQUALIFIED_SOURCE_RULE_UNITS")
        else:
            value = _decimal(raw)
            _bounded(value)
            if value != expected[name]:
                raise _RepresentationFailure("RULE_PROFILE_VALUE_MISMATCH")


def _represent(event: _Event, first: _Event) -> None:
    if (event.kind, event.action) != (first.kind, first.action):
        raise _RepresentationFailure("MIXED_SOURCE_CARRIER")
    _utc_value(event.receive)
    if event.receive != first.receive:
        raise _RepresentationFailure("CARRIER_RECEIVE_TIME_MISMATCH")
    for value in (event.native.timestamp, event.native.transact_time):
        if value is not None:
            _utc_value(value)
    priced = event.priced
    if priced is not None:
        _bounded(priced.price)
        if priced.price <= 0:
            raise _RepresentationFailure("NONPOSITIVE_PRICE")
        _bounded(priced.quantity)
        if event.kind == "trade" and priced.quantity <= 0:
            raise _RepresentationFailure("NONPOSITIVE_TRADE_QUANTITY")
        if priced.quantity != Fraction(priced.native_size, 100_000_000):
            raise _RepresentationFailure("SOURCE_QUANTITY_MISMATCH")
        if priced.order_lot != Fraction(priced.native_size, 10_000):
            raise _RepresentationFailure("SOURCE_ORDER_LOT_MISMATCH")
    _rule_values(event)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        + "\n"
    ).encode("ascii")


def _source_ref(event: _Event) -> Row:
    return {
        "source_event_ordinal": event.line.ordinal,
        "row_index": event.origin.row_index,
        "event_sha256": hashlib.sha256(event.line.raw).hexdigest(),
    }


def _parent_ref(parent: _Parent) -> Row:
    return {
        "file": "dispositions.jsonl",
        "record_ordinal": parent.line.ordinal,
        "record_sha256": hashlib.sha256(parent.line.raw).hexdigest(),
    }


def _rational(value: Fraction) -> Row:
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def _native_row(event: _Event) -> Row:
    native = event.native
    primary = native.timestamp if native.timestamp is not None else native.transact_time
    return {
        "row_index": event.origin.row_index,
        "timestamp_lexeme": native.timestamp.lexeme if native.timestamp else None,
        "timestamp_ns": native.timestamp.ns if native.timestamp else None,
        "transact_time_lexeme": native.transact_time.lexeme if native.transact_time else None,
        "transact_time_ns": native.transact_time.ns if native.transact_time else None,
        "primary_field": native.primary_field,
        "primary_ns": primary.ns if primary else None,
    }


def _clocks(events: tuple[_Event, ...]) -> Row:
    receive = events[0].receive if events else None
    return {
        "policy_id": "spot.vendor-receive-order-uncalibrated.v1",
        "receive_utc_ns": receive.ns if receive else None,
        "receive_utc_lexeme": receive.lexeme if receive else None,
        "receive_time_state": "RECORDED_VENDOR_PROXY" if receive else "UNKNOWN",
        "receive_monotonic_ns": None,
        "native_rows": [_native_row(event) for event in events],
        "clock_offset_ns": None,
        "clock_accuracy": "UNKNOWN",
    }


def _draft(
    payload: Row,
    events: tuple[_Event, ...],
    refs: list[Row],
    carrier: _Carrier,
    profile: str,
) -> bytes:
    return _canonical(
        {
            "format_id": "tickwitness.internal.actual-carrier-draft.v1",
            "source_profile_semantics_id": profile,
            "payload": payload,
            "source_group": carrier.document(),
            "source_rows": [_source_ref(event) for event in events],
            "parent_disposition_refs": refs,
            "clocks": _clocks(events),
        }
    )


def _book(events: tuple[_Event, ...]) -> Row:
    rows: list[Row] = []
    sides = {"Buy": 0, "Sell": 0}
    for event in events:
        priced = event.priced
        if priced is None or priced.native_id is None:
            _fail()
        sides[priced.side] += 1
        if sides[priced.side] > 10_000:
            raise _RepresentationFailure("CARRIER_PRODUCT_LIMIT")
        rows.append(
            {
                "source_row_index": event.origin.row_index,
                "level_id": priced.native_id,
                "side": priced.side,
                "price": _rational(priced.price),
                "price_state": "RECORDED_OR_SOURCE_RESOLVED",
                "quantity_btc": _rational(priced.quantity),
                "quantity_state": "RECORDED_OR_SOURCE_RESOLVED",
            }
        )
    return {
        "variant": "book_batch",
        "action": events[0].action,
        "target_symbol": "XBT_USDT",
        "completeness": "COMPLETE_CARRIER",
        "rows": rows,
    }


def _instrument(event: _Event) -> Row:
    mapping = {
        "tickSize": ("price_tick_USDT_per_BTC", Fraction(1)),
        "lotSize": ("order_lot_BTC", Fraction(1, 100_000_000)),
        "minOrderQty": ("order_minimum_BTC", Fraction(1, 100_000_000)),
        "underlyingToPositionMultiplier": (
            "native_amount_BTC_multiplier",
            Fraction(1, 100_000_000),
        ),
        "minNotional": ("min_notional_USDT", Fraction(1)),
    }
    rules: list[Row] = []
    for name, raw in event.observed:
        if name == "timestamp":
            continue
        product_name, scale = mapping[name]
        value = None
        if raw is not None:
            value = scale if name == "underlyingToPositionMultiplier" else _decimal(raw) * scale
        rules.append(
            {
                "name": product_name,
                "value": _rational(value) if value is not None else None,
                "knowledge": "OBSERVED_ONLY" if value is not None else "UNKNOWN",
                "effective_at_ns": None,
                "effective_coverage": "UNKNOWN",
                "evidence_refs": [_source_ref(event)],
            }
        )
    return {
        "variant": "instrument_rule",
        "source_row_index": event.origin.row_index,
        "source_action": event.action,
        "action_state": "RECORDED",
        "rules": rules,
        "current_scope_validity": "UNKNOWN",
        "asof_qualification": "UNKNOWN",
    }


def _scalar(event: _Event, profile: str) -> Row:
    if event.kind in {"instrument", "instrument_delete"}:
        return _instrument(event)
    priced, trade = event.priced, event.trade
    if priced is None or trade is None:
        _fail()
    insert = event.action == "insert"
    scope = profile + "/" + hashlib.sha256(_canonical(event.origin.carrier.document())).hexdigest()
    return {
        "variant": "new_trade" if insert else "historical_trade_seed",
        "source_row_index": event.origin.row_index,
        "side": priced.side,
        "price": _rational(priced.price),
        "quantity_btc": _rational(priced.quantity),
        "trade_id": trade.trade_id,
        "trade_id_scope": scope,
        "trade_role": "INSERT" if insert else "PARTIAL_SEED",
    }


def _control(parents: tuple[_Parent, ...], segment: int) -> Row:
    parent = parents[0]
    if parent.status == "disconnect":
        return {
            "variant": "segment_boundary",
            "reason": "DISCONNECT",
            "scope": "BOOK_AND_INSTRUMENT",
            "boundary_time_state": "UNKNOWN",
            "state_effect": "INVALIDATE",
            "observed_from": "PARENT_DISPOSITION",
            "new_segment_ordinal": segment,
            "requires_actual_partial": True,
        }
    return {
        "variant": "source_control",
        "parent_status": parent.status,
        "scope": "UNKNOWN",
        "recorded_table": None,
        "recorded_action": None,
        "uninterpreted_field_names": sorted({name for row in parents for name in row.names}),
        "native_payload_state": "NOT_RECORDED",
        "state_effect": "UNKNOWN",
    }


def _links(
    events: tuple[_Event, ...],
    parents: tuple[_Parent, ...],
    draft_count: int,
    reason: str | None,
    causal: int | None,
) -> tuple[bytes, tuple[bytes, ...]]:
    line = parents[0]
    carrier = line.origin.carrier.document()
    rejected = reason is not None
    if rejected:
        disposition = "REJECTED_CARRIER"
    elif events:
        disposition = "SOURCE_BACKED_CARRIER"
    elif line.status == "disconnect":
        disposition = "DISCONNECT_BOUNDARY"
    else:
        disposition = "OPAQUE_SOURCE_CONTROL"
    accounting = {
        "rows": len(parents) - 1,
        "applied": 0,
        "filtered_symbol": 0,
        "unsupported": 0,
        "atomic_not_applied": 0,
        "other_reason": 0,
    }
    classes = {
        "applied": "applied",
        "filtered_symbol": "filtered_symbol",
        "unsupported": "unsupported",
        "not_applied_atomic_message": "atomic_not_applied",
    }
    joined: dict[int, _Parent] = {}
    for parent in parents[1:]:
        accounting[classes.get(parent.status, "other_reason")] += 1
        if parent.status == "applied":
            if parent.origin.row_index is None:
                _fail("SOURCE_JOIN_FAILURE")
            joined[parent.origin.row_index] = parent
    carrier_link = _canonical(
        {
            "format_id": "tickwitness.internal.actual-carrier-link.v1",
            "entry_kind": "PARENT_CARRIER",
            "source_group": carrier,
            "parent_ref": _parent_ref(line),
            "line_status": line.status,
            "disposition": disposition,
            "reason_code": reason,
            "causal_source_row_index": causal,
            "draft_record_indices": list(range(draft_count)),
            "parent_rows": {
                "first_ordinal": parents[1].line.ordinal if len(parents) > 1 else None,
                "count": len(parents) - 1,
            },
            "row_accounting": accounting,
        }
    )
    atoms: list[bytes] = []
    for index, event in enumerate(events):
        row = event.origin.row_index
        if row is None:
            _fail("SOURCE_JOIN_FAILURE")
        if rejected:
            atom_disposition = "REJECTED_WITH_REASON"
        elif event.kind == "book":
            atom_disposition = "MAPPED_BOOK_BATCH"
        elif event.kind == "trade":
            atom_disposition = (
                "MAPPED_NEW_TRADE" if event.action == "insert" else "RETAINED_HISTORICAL_TRADE_SEED"
            )
        else:
            atom_disposition = "RETAINED_INSTRUMENT_RULE"
        flags: Row | None = None
        if event.trade is not None:
            flags = {
                "duplicate_trade_id": event.trade.duplicate,
                "conflicting_trade_id": event.trade.conflicting,
            }
        atoms.append(
            _canonical(
                {
                    "format_id": "tickwitness.internal.actual-carrier-link.v1",
                    "entry_kind": "SOURCE_ATOM",
                    "source_group": carrier,
                    "source_event_ref": _source_ref(event),
                    "parent_row_ref": _parent_ref(joined[row]),
                    "disposition": atom_disposition,
                    "reason_code": reason,
                    "causal_source_row_index": causal,
                    "draft_record_index": (
                        None if rejected else 0 if event.kind == "book" else index
                    ),
                    "source_flags": flags,
                }
            )
        )
    return carrier_link, tuple(atoms)


def _outputs_fit(drafts: tuple[bytes, ...], link: bytes, atoms: tuple[bytes, ...]) -> bool:
    return (
        all(len(item) <= _RECORD_BYTES for item in (*drafts, link, *atoms))
        and sum(map(len, drafts)) <= _OUTPUT_BYTES
        and len(link) + sum(map(len, atoms)) <= _OUTPUT_BYTES
    )


def _rejected(
    events: tuple[_Event, ...],
    parents: tuple[_Parent, ...],
    reason: str,
    causal: int | None,
    segment: int,
) -> ActualCarrierResult:
    link, atoms = _links(events, parents, 0, reason, causal)
    if not _outputs_fit((), link, atoms):
        _fail("SOURCE_LIMIT")
    return ActualCarrierResult("REJECTED_CARRIER", (), link, atoms, reason, causal, segment)


def map_actual_carrier(
    events: tuple[DtoLine, ...],
    parents: tuple[DtoLine, ...],
    *,
    source_profile_semantics_id: str,
    segment_before: int = 0,
) -> ActualCarrierResult:
    """Map one caller-grouped carrier locally, without reading or authorizing a source."""
    if (
        type(source_profile_semantics_id) is not str
        or re.fullmatch(_IDENTIFIER, source_profile_semantics_id) is None
        or type(segment_before) is not int
        or not 0 <= segment_before <= _INT64_MAX
    ):
        _fail("INVALID_CONTEXT")
    _input_limits(events, parents)
    source = tuple(_event(line) for line in events)
    dispositions = tuple(_parent(line) for line in parents)
    _joins(source, dispositions)
    line = dispositions[0]
    next_segment = segment_before
    if line.status == "disconnect":
        if segment_before == _INT64_MAX:
            _fail("SOURCE_LIMIT")
        next_segment += 1
    for event in source:
        try:
            _represent(event, source[0])
        except _RepresentationFailure as failure:
            return _rejected(
                source, dispositions, failure.code, event.origin.row_index, segment_before
            )
    profile = source_profile_semantics_id
    drafts: tuple[bytes, ...]
    try:
        if not source:
            drafts = (
                _draft(
                    _control(dispositions, next_segment),
                    (),
                    [_parent_ref(line)],
                    line.origin.carrier,
                    profile,
                ),
            )
        elif source[0].kind == "book":
            refs = [_parent_ref(parent) for parent in dispositions if parent.status == "applied"]
            drafts = (
                _draft(
                    _book(source),
                    source,
                    [_parent_ref(line), *refs],
                    line.origin.carrier,
                    profile,
                ),
            )
        else:
            joined = {parent.origin.row_index: parent for parent in dispositions[1:]}
            drafts = tuple(
                _draft(
                    _scalar(event, profile),
                    (event,),
                    [_parent_ref(line), _parent_ref(joined[event.origin.row_index])],
                    line.origin.carrier,
                    profile,
                )
                for event in source
            )
    except _RepresentationFailure as failure:
        return _rejected(
            source,
            dispositions,
            failure.code,
            source[0].origin.row_index if source else None,
            segment_before,
        )
    link, atoms = _links(source, dispositions, len(drafts), None, None)
    if not _outputs_fit(drafts, link, atoms):
        return _rejected(
            source,
            dispositions,
            "CARRIER_PRODUCT_LIMIT" if source else "CONTROL_RECORD_LIMIT",
            source[0].origin.row_index if source else None,
            segment_before,
        )
    return ActualCarrierResult("MAPPED_CARRIER", drafts, link, atoms, None, None, next_segment)
