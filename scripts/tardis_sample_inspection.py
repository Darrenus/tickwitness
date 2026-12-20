"""Bounded, private source inspection; deliberately independent of product replay."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any, NamedTuple


class InspectionFailure(ValueError):
    """An enum-only diagnostic, never an exception containing source payloads."""

    def __init__(self, code: str, origin: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.origin = origin


class Number(str):
    """An exact source JSON number lexeme, not a binary floating point value."""


_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\Z")
_INTEGER = re.compile(r"(?:0|[1-9][0-9]*)\Z")
_UTC = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})"
    r"(?:\.([0-9]{1,9}))?Z\Z"
)
_EPOCH = date(1970, 1, 1).toordinal()
_SYMBOL = "XBT_USDT"
_BASE_KEYS = {"symbol", "id", "side"}
_TOP_FIELDS = {"table", "action", "data", "keys", "types", "filter", "foreignKeys", "attributes"}
_ROW_FIELDS = {
    "orderBookL2": {"symbol", "id", "side", "size", "price", "timestamp", "transactTime"},
    "trade": {
        "symbol",
        "side",
        "size",
        "price",
        "timestamp",
        "trdMatchID",
        "transactTime",
    },
    "instrument": {
        "symbol",
        "tickSize",
        "lotSize",
        "underlyingToPositionMultiplier",
        "timestamp",
        "minNotional",
        "minOrderQty",
    },
}


def _fail(code: str) -> Any:
    raise InspectionFailure(code)


def _number(value: str) -> Number:
    if len(value) > 128 or not _NUMBER.fullmatch(value):
        _fail("numeric_literal")
    if sum(c.isdigit() for c in value) > 80:
        _fail("numeric_literal")
    exponent = re.split("[eE]", value)
    if len(exponent) == 2 and abs(int(exponent[1])) > 18:
        _fail("numeric_exponent")
    return Number(value)


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("duplicate_json_key")
        result[key] = value
    return result


def _json(data: bytes) -> Any:
    try:
        text = data.decode("utf-8", errors="strict")
        depth = 0
        quoted = False
        escaped = False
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
                if depth > 32:
                    _fail("json_depth")
            elif char in "]}":
                depth -= 1
        return json.loads(
            text,
            parse_float=_number,
            parse_int=_number,
            parse_constant=lambda _: _fail("nonfinite_json"),
            object_pairs_hook=_pairs,
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InspectionFailure("malformed_json") from exc


def timestamp_ns(value: str) -> int:
    """Parse UTC at nanosecond precision using integer date arithmetic only."""
    if type(value) is not str:
        _fail("timestamp_type")
    match = _UTC.fullmatch(value)
    if match is None:
        _fail("timestamp_format")
    year, month, day, hour, minute, second = (int(v) for v in match.groups()[:6])
    try:
        days = date(year, month, day).toordinal() - _EPOCH
    except ValueError as exc:
        raise InspectionFailure("timestamp_date") from exc
    if hour > 23 or minute > 59 or second > 59:
        _fail("timestamp_range")
    fraction = int((match.group(7) or "").ljust(9, "0"))
    return ((days * 86400 + hour * 3600 + minute * 60 + second) * 10**9) + fraction


def _fraction(value: Any, *, positive: bool = False) -> Fraction:
    if not isinstance(value, Number):
        _fail("numeric_type")
    result = Fraction(value)
    if result < 0 or (positive and result == 0):
        _fail("numeric_range")
    return result


def _integer(value: Any) -> int:
    if not isinstance(value, Number) or not _INTEGER.fullmatch(value):
        _fail("native_integer")
    result = int(value)
    if result > 2**63 - 1:
        _fail("native_integer_range")
    return result


def _ratio(value: Fraction) -> dict[str, str]:
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def _canonical(value: Any) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode()


class Writer:
    def __init__(self, path: Path, limit: int) -> None:
        self.path = path
        self.limit = limit
        self.bytes = 0
        self.records = 0
        self.digest = hashlib.sha256()
        self.file = path.open("xb", buffering=0)

    def append(self, value: dict[str, Any]) -> None:
        data = _canonical(value)
        if self.bytes + len(data) > self.limit:
            _fail("output_bytes_limit")
        written = self.file.write(data)
        if written != len(data):
            _fail("short_write")
        self.bytes += written
        self.records += 1
        self.digest.update(data)

    def close(self) -> None:
        self.file.flush()
        self.file.close()


class Level(NamedTuple):
    price: Number
    size: int


class Inspector:
    def __init__(self, config: dict[str, Any], events: Writer, dispositions: Writer) -> None:
        self.config = config
        self.limits = config["limits"]
        self.start = timestamp_ns(config["from"])
        self.end = timestamp_ns(config["to_exclusive"])
        self.events = events
        self.dispositions = dispositions
        self.counts = dict.fromkeys(
            (
                "raw_files",
                "lines",
                "rows",
                "line_dispositions",
                "row_dispositions",
                "converted_events",
                "book_partials",
                "book_inserts",
                "book_updates",
                "book_deletes",
                "trade_seed_rows",
                "trade_insert_rows",
                "instrument_partials",
                "instrument_updates",
                "filtered_rows",
                "unsupported_rows",
                "unsupported_fields",
                "disconnects",
                "invalid_segments",
                "order_grid_remainders",
                "native_timestamp_missing",
                "overlapping_book_messages",
                "semantic_errors",
                "duplicate_trade_ids",
                "conflicting_trade_ids",
            ),
            0,
        )
        self.book: dict[tuple[str, str, str], Level] = {}
        self.book_valid = False
        self.book_keys: list[str] = []
        self.instrument: dict[str, Any] | None = None
        self.instrument_seen = False
        self.bootstrap_ns: int | None = None
        self.previous_receive: int | None = None
        self.errors: list[dict[str, Any]] = []
        self.crosscheck: dict[str, str] = dict.fromkeys(
            ("tickSize", "lotSize", "underlyingToPositionMultiplier", "minNotional"), "UNKNOWN"
        )
        self.raw_inputs: list[dict[str, Any]] = []
        self.total_decoded = 0
        self.trade_ids: dict[str, tuple[str, str, str]] = {}

    def error(self, code: str, origin: dict[str, Any] | None = None) -> None:
        self.counts["semantic_errors"] += 1
        if len(self.errors) < 32:
            self.errors.append({"code": code, "origin": origin})

    def invalidate(self) -> None:
        if self.book_valid:
            self.counts["invalid_segments"] += 1
        self.book_valid = False
        self.book = {}
        self.instrument = None

    def disposition(self, kind: str, origin: dict[str, Any], status: str, **extra: Any) -> None:
        self.dispositions.append({"kind": kind, "origin": origin, "status": status, **extra})
        self.counts[kind + "_dispositions"] += 1

    def event(self, event: dict[str, Any]) -> None:
        if self.counts["converted_events"] >= self.limits["converted_events"]:
            _fail("converted_events_limit")
        self.events.append({"schema": "tardis-bitmex-source-event/v1", **event})
        self.counts["converted_events"] += 1

    def native_time(self, row: dict[str, Any]) -> dict[str, Any]:
        native = row.get("timestamp")
        transaction = row.get("transactTime")
        return {
            "exchange_timestamp": native,
            "exchange_timestamp_ns": str(timestamp_ns(native)) if native is not None else None,
            "exchange_transact_time": transaction,
            "exchange_transact_time_ns": (
                str(timestamp_ns(transaction)) if transaction is not None else None
            ),
        }

    def metadata(self, raw: bytes) -> None:
        if len(raw) > self.limits["metadata_bytes"]:
            _fail("metadata_bytes_limit")
        value = _json(raw)
        if not isinstance(value, dict):
            _fail("metadata_shape")
        expected = {
            "id": _SYMBOL,
            "exchange": "bitmex",
            "type": "spot",
            "baseCurrency": "BTC",
            "quoteCurrency": "USDT",
        }
        if any(value.get(key) != item for key, item in expected.items()):
            _fail("metadata_identity")
        since = timestamp_ns(value["availableSince"])
        until = timestamp_ns(value["availableTo"]) if "availableTo" in value else self.end
        if not (since <= self.start < self.end <= until):
            _fail("metadata_coverage")
        changes = value.get("changes", [])
        if not isinstance(changes, list) or len(changes) > 128:
            _fail("metadata_changes")
        prior = -1
        for change in changes:
            if not isinstance(change, dict) or "until" not in change:
                _fail("metadata_changes")
            effective_end = timestamp_ns(change["until"])
            if effective_end <= prior:
                _fail("metadata_changes_order")
            if self.start < effective_end < self.end and any(
                field in change
                for field in (
                    "priceIncrement",
                    "amountIncrement",
                    "minTradeAmount",
                    "contractMultiplier",
                )
            ):
                _fail("metadata_rule_change_inside_window")
            prior = effective_end
        recorded: dict[str, Fraction] = {}
        for field in ("priceIncrement", "amountIncrement", "minTradeAmount", "contractMultiplier"):
            selected = value.get(field)
            for change in changes:
                if timestamp_ns(change["until"]) > self.start and field in change:
                    selected = change[field]
                    break
            recorded[field] = _fraction(selected, positive=True)
        if (
            recorded["priceIncrement"] != Fraction(self.config["recorded_price_increment"])
            or recorded["amountIncrement"]
            != Fraction(self.config["recorded_order_amount_increment"])
            or recorded["minTradeAmount"] != 10000
            or recorded["contractMultiplier"] != Fraction(self.config["quantity_multiplier"])
        ):
            _fail("metadata_recorded_rules")
        self.metadata_sha256 = hashlib.sha256(raw).hexdigest()
        self.multiplier = recorded["contractMultiplier"]
        self.price_tick = recorded["priceIncrement"]
        self.order_lot = recorded["amountIncrement"]

    def key(self, row: dict[str, Any]) -> tuple[str, str, str]:
        if row.get("symbol") != _SYMBOL or row.get("side") not in ("Buy", "Sell"):
            _fail("book_key")
        identifier = _integer(row.get("id"))
        return (_SYMBOL, str(identifier), row["side"])

    def amount(self, row: dict[str, Any]) -> tuple[int, dict[str, str], dict[str, str]]:
        size = _integer(row.get("size"))
        return size, _ratio(size * self.multiplier), _ratio(Fraction(size) / self.order_lot)

    def price(self, value: Any) -> Number:
        price = _fraction(value, positive=True)
        if (price / self.price_tick).denominator != 1:
            _fail("price_off_recorded_tick")
        return value

    def book_row(
        self,
        row: dict[str, Any],
        action: str,
        state: dict[tuple[str, str, str], Level],
        side_counts: dict[str, int],
    ) -> dict[str, Any]:
        key = self.key(row)
        if action in ("partial", "insert"):
            if key in state:
                _fail("book_duplicate_key")
            if side_counts[key[2]] >= self.limits["levels_per_side"]:
                _fail("book_levels_limit")
            price = self.price(row.get("price"))
            size, quantity, order_ratio = self.amount(row)
            state[key] = Level(price, size)
            side_counts[key[2]] += 1
        elif action == "update":
            if key not in state:
                _fail("book_unknown_update")
            prior = state[key]
            price = self.price(row["price"]) if "price" in row else prior.price
            if Fraction(price) != Fraction(prior.price):
                _fail("book_key_price_change")
            size, quantity, order_ratio = self.amount(row)
            state[key] = Level(price, size)
        else:
            if key not in state:
                _fail("book_unknown_delete")
            prior = state.pop(key)
            side_counts[key[2]] -= 1
            price = prior.price
            if "price" in row and Fraction(self.price(row["price"])) != Fraction(price):
                _fail("book_key_price_change")
            if "size" in row:
                _integer(row["size"])
            size, quantity, order_ratio = 0, _ratio(Fraction(0)), _ratio(Fraction(0))
        return {
            "kind": "book",
            "action": action,
            "symbol": _SYMBOL,
            "side": row["side"],
            "native_id": key[1],
            "price": price,
            "native_size": str(size),
            "quantity_btc": quantity,
            "order_lot_ratio": order_ratio,
            "order_grid_integral": order_ratio["denominator"] == "1",
            **self.native_time(row),
        }

    def instrument_row(self, row: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
        for field, expected in (
            ("tickSize", self.price_tick),
            ("lotSize", self.order_lot),
            ("underlyingToPositionMultiplier", 1 / self.multiplier),
        ):
            if field in row:
                if row[field] is None:
                    state.pop(field, None)
                    continue
                observed = _fraction(row[field], positive=True)
                if observed != expected:
                    _fail("instrument_rule_mismatch")
                state[field] = row[field]
        for field in ("minNotional", "minOrderQty"):
            if field in row:
                if row[field] is None:
                    state.pop(field, None)
                    continue
                _fraction(row[field])
                state[field] = row[field]
        return {
            "kind": "instrument",
            "symbol": _SYMBOL,
            "observed_fields": {k: row[k] for k in _ROW_FIELDS["instrument"] if k in row},
            **self.native_time(row),
        }

    def message(self, message: dict[str, Any], origin: dict[str, Any], receive: int) -> None:
        table, action = message.get("table"), message.get("action")
        rows = message.get("data")
        extras = sorted(set(message) - _TOP_FIELDS)
        self.counts["unsupported_fields"] += len(extras)
        if "data" not in message:
            self.disposition("line", origin, "control", uninterpreted_fields=sorted(message))
            return
        if not isinstance(rows, list):
            self.disposition("line", origin, "rejected", reason="data_not_array")
            self.error("data_not_array", origin)
            self.invalidate()
            return
        self.counts["rows"] += len(rows)
        if self.counts["rows"] > self.limits["rows"]:
            _fail("rows_limit")
        supported = table in _ROW_FIELDS and action in ("partial", "insert", "update", "delete")
        if table == "trade" and action not in ("partial", "insert"):
            supported = False
        if table == "instrument" and action not in ("partial", "update", "insert", "delete"):
            supported = False
        if not supported:
            self.disposition("line", origin, "unsupported", uninterpreted_fields=extras)
            for index, _row in enumerate(rows):
                row_origin = {**origin, "row_index": index}
                self.disposition("row", row_origin, "unsupported")
                self.counts["unsupported_rows"] += 1
            self.error("unsupported_table_or_action", origin)
            self.invalidate()
            return
        partial_book = table == "orderBookL2" and action == "partial"
        shadow = {} if partial_book else self.book.copy()
        side_counts = {side: sum(key[2] == side for key in shadow) for side in ("Buy", "Sell")}
        instrument_shadow = {} if action == "partial" else (self.instrument or {}).copy()
        trade_shadow = self.trade_ids.copy()
        pending: list[tuple[dict[str, Any], str, dict[str, Any] | None, list[str]]] = []
        error: str | None = None
        if partial_book:
            keys = message.get("keys")
            if (
                not isinstance(keys, list)
                or any(type(k) is not str for k in keys)
                or len(keys) != len(set(keys))
                or set(keys) != _BASE_KEYS
            ):
                error = "book_partial_keys"
        if table == "orderBookL2" and action != "partial" and not self.book_valid:
            error = "book_before_partial"
        if table == "instrument" and action != "partial" and self.instrument is None:
            error = "instrument_before_partial"
        for index, row in enumerate(rows):
            row_origin = {**origin, "row_index": index}
            if not isinstance(row, dict):
                pending.append((row_origin, "row_not_object", None, []))
                error = error or "row_not_object"
                continue
            unknown = sorted(set(row) - _ROW_FIELDS[table])
            self.counts["unsupported_fields"] += len(unknown)
            if type(row.get("symbol")) is not str:
                pending.append((row_origin, "row_symbol_required", None, unknown))
                error = error or "row_symbol_required"
                continue
            if row.get("symbol") != _SYMBOL:
                pending.append((row_origin, "filtered_symbol", None, unknown))
                continue
            try:
                if table == "orderBookL2":
                    event = self.book_row(row, action, shadow, side_counts)
                elif table == "trade":
                    size, quantity, order_ratio = self.amount(row)
                    if size == 0 or row.get("side") not in ("Buy", "Sell"):
                        _fail("trade_required_fields")
                    identifier = row.get("trdMatchID")
                    if type(identifier) is not str or not identifier or len(identifier) > 256:
                        _fail("trade_id")
                    price = self.price(row.get("price"))
                    signature = (row["side"], str(Fraction(price)), str(size))
                    duplicate = identifier in trade_shadow
                    conflict = duplicate and trade_shadow[identifier] != signature
                    trade_shadow[identifier] = signature
                    event = {
                        "kind": "trade",
                        "action": action,
                        "symbol": _SYMBOL,
                        "trade_id": identifier,
                        "side": row["side"],
                        "price": price,
                        "native_size": str(size),
                        "quantity_btc": quantity,
                        "order_lot_ratio": order_ratio,
                        "order_grid_integral": order_ratio["denominator"] == "1",
                        "new_trade": action == "insert",
                        **self.native_time(row),
                        "duplicate_trade_id": duplicate,
                        "conflicting_trade_id": conflict,
                    }
                elif action == "delete":
                    event = {"kind": "instrument_delete", "symbol": _SYMBOL}
                else:
                    event = self.instrument_row(row, instrument_shadow)
                pending.append((row_origin, "applied", event, unknown))
            except InspectionFailure as exc:
                code = str(exc)
                pending.append((row_origin, code, None, unknown))
                error = error or code
        if table == "orderBookL2":
            for side in ("Buy", "Sell"):
                if sum(key[2] == side for key in shadow) > self.limits["levels_per_side"]:
                    error = error or "book_levels_limit"
        has_target = any(row.get("symbol") == _SYMBOL for row in rows if isinstance(row, dict))
        filter_target = message.get("filter") == {"symbol": _SYMBOL}
        if error:
            self.disposition("line", origin, "rejected", reason=error, uninterpreted_fields=extras)
            for row_origin, status, _event, unknown in pending:
                disposition = "not_applied_atomic_message" if status == "applied" else status
                self.disposition("row", row_origin, disposition, uninterpreted_fields=unknown)
            self.error(error, origin)
            self.invalidate()
            return
        if table == "trade":
            self.trade_ids = trade_shadow
        if table == "orderBookL2" and (has_target or (partial_book and filter_target)):
            self.book = shadow
            if partial_book:
                self.book_valid = True
                self.book_keys = message["keys"]
                self.counts["book_partials"] += 1
                if self.bootstrap_ns is None:
                    self.bootstrap_ns = receive
            else:
                self.counts[
                    "book_"
                    + {"insert": "inserts", "update": "updates", "delete": "deletes"}[action]
                ] += 1
            bids = [Fraction(level.price) for key, level in self.book.items() if key[2] == "Buy"]
            asks = [Fraction(level.price) for key, level in self.book.items() if key[2] == "Sell"]
            if bids and asks and max(bids) >= min(asks):
                self.counts["overlapping_book_messages"] += 1
        elif table == "instrument" and has_target:
            self.instrument_seen = True
            self.instrument = None if action == "delete" else instrument_shadow
            self.counts["instrument_partials" if action == "partial" else "instrument_updates"] += 1
            for field in self.crosscheck:
                if field in instrument_shadow:
                    self.crosscheck[field] = (
                        "MATCH" if field != "minNotional" else "OBSERVED_UNQUALIFIED"
                    )
                else:
                    self.crosscheck[field] = "UNKNOWN"
        self.disposition("line", origin, "parsed", uninterpreted_fields=extras)
        for row_origin, status, event, unknown in pending:
            if status == "filtered_symbol":
                self.counts["filtered_rows"] += 1
            if event is not None:
                if event["kind"] == "trade":
                    self.counts[
                        "trade_insert_rows" if event["new_trade"] else "trade_seed_rows"
                    ] += 1
                    self.counts["duplicate_trade_ids"] += int(event["duplicate_trade_id"])
                    self.counts["conflicting_trade_ids"] += int(event["conflicting_trade_id"])
                    if event["conflicting_trade_id"]:
                        self.error("conflicting_trade_id", row_origin)
                if event.get("order_grid_integral") is False:
                    self.counts["order_grid_remainders"] += 1
                if event.get("exchange_timestamp") is None:
                    self.counts["native_timestamp_missing"] += 1
                self.event(
                    {
                        **event,
                        "origin": row_origin,
                        "receive_timestamp": self.receive_literal,
                        "receive_timestamp_ns": str(receive),
                        "clock_basis": "vendor_receive_order",
                    }
                )
            self.disposition("row", row_origin, status, uninterpreted_fields=unknown)

    def inspect_file(self, path: Path, offset: int) -> None:
        expected_name = f"raw-{offset:02d}.ndjson"
        if path.name != expected_name:
            _fail("raw_file_order")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as file:
            initial = os.fstat(file.fileno())
            if not stat.S_ISREG(initial.st_mode):
                _fail("raw_not_regular")
            if initial.st_size > self.limits["decoded_body_bytes"]:
                _fail("decoded_body_bytes_limit")
            self.total_decoded += initial.st_size
            if self.total_decoded > self.limits["total_decoded_bytes"]:
                _fail("total_decoded_bytes_limit")
            digest = hashlib.sha256()
            hashed_bytes = 0
            while chunk := file.read(65536):
                hashed_bytes += len(chunk)
                if hashed_bytes > initial.st_size:
                    _fail("raw_mutated")
                digest.update(chunk)
            raw_hash = digest.hexdigest()
            self.raw_inputs.append(
                {"path": path.name, "sha256": raw_hash, "bytes": initial.st_size}
            )
            file.seek(0)
            check = hashlib.sha256()
            byte_offset = 0
            physical_line = 0
            while line := file.readline(self.limits["line_bytes"] + 1):
                physical_line += 1
                self.counts["lines"] += 1
                if len(line) > self.limits["line_bytes"]:
                    origin = {
                        "raw_path": path.name,
                        "raw_sha256": raw_hash,
                        "byte_offset": byte_offset,
                        "byte_length": "UNKNOWN",
                        "line_number": physical_line,
                        "line_sha256": "UNKNOWN",
                        "row_index": None,
                        "line_complete": False,
                        "observed_prefix_bytes": len(line),
                        "observed_prefix_sha256": hashlib.sha256(line).hexdigest(),
                        "full_line_length": "UNKNOWN",
                        "full_line_sha256": "UNKNOWN",
                        "unread_line_remainder": "NOT_EVALUATED",
                        "subsequent_input": "NOT_EVALUATED",
                    }
                    self.disposition("line", origin, "rejected", reason="line_bytes_limit")
                    raise InspectionFailure("line_bytes_limit", origin)
                if self.counts["lines"] > self.limits["lines"]:
                    _fail("lines_limit")
                check.update(line)
                origin = {
                    "raw_path": path.name,
                    "raw_sha256": raw_hash,
                    "byte_offset": byte_offset,
                    "byte_length": len(line),
                    "line_number": physical_line,
                    "line_sha256": hashlib.sha256(line).hexdigest(),
                    "row_index": None,
                }
                byte_offset += len(line)
                if byte_offset > initial.st_size:
                    _fail("raw_mutated")
                if line in (b"\n", b"\r\n"):
                    self.counts["disconnects"] += 1
                    self.invalidate()
                    self.disposition("line", origin, "disconnect")
                    continue
                try:
                    content = line[:-1] if line.endswith(b"\n") else line
                    if content.endswith(b"\r"):
                        content = content[:-1]
                    prefix, separator, body = content.partition(b" ")
                    if not separator:
                        _fail("raw_prefix")
                    try:
                        self.receive_literal = prefix.decode("ascii", errors="strict")
                    except UnicodeError as exc:
                        raise InspectionFailure("receive_timestamp_ascii") from exc
                    receive = timestamp_ns(self.receive_literal)
                    minute_start = self.start + offset * 60 * 10**9
                    if not minute_start <= receive < minute_start + 60 * 10**9:
                        _fail("receive_outside_minute")
                    if self.previous_receive is not None and receive < self.previous_receive:
                        _fail("receive_order_regression")
                    self.previous_receive = receive
                    message = _json(body)
                    if not isinstance(message, dict):
                        _fail("message_not_object")
                except InspectionFailure as exc:
                    self.disposition("line", origin, "rejected", reason=str(exc))
                    raise
                self.message(message, origin, receive)
            final = os.fstat(file.fileno())
            if (initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns) != (
                final.st_dev,
                final.st_ino,
                final.st_size,
                final.st_mtime_ns,
            ) or check.hexdigest() != raw_hash:
                _fail("raw_mutated")
            self.counts["raw_files"] += 1

    def report(self, failure: str | None) -> dict[str, Any]:
        complete = self.counts["raw_files"] == 10 and failure is None
        status = "FAIL" if failure or self.counts["semantic_errors"] else "PASS"
        if status == "PASS" and (not complete or self.bootstrap_ns is None):
            status = "PARTIAL"
        return {
            "schema": "tardis-bitmex-source-inspection/v1",
            "status": status,
            "failure": failure,
            "errors": self.errors,
            "counts": self.counts,
            "all_ten_files_parsed": complete,
            "all_raw_lines_accounted": complete
            and self.counts["line_dispositions"] == self.counts["lines"],
            "all_message_rows_accounted": complete
            and self.counts["row_dispositions"] == self.counts["rows"],
            "raw_inputs": self.raw_inputs,
            "metadata_sha256": getattr(self, "metadata_sha256", None),
            "bootstrap_observed": self.bootstrap_ns is not None,
            "first_valid_book_receive_ns": str(self.bootstrap_ns)
            if self.bootstrap_ns is not None
            else None,
            "final_book_valid": self.book_valid,
            "final_book_levels": {
                side: sum(key[2] == side for key in self.book) for side in ("Buy", "Sell")
            },
            "trade_mapping": "PASS" if self.counts["trade_insert_rows"] else "NOT_EVALUATED",
            "instrument_observed": self.instrument_seen,
            "instrument_crosscheck": self.crosscheck,
            "source_event_bytes": self.events.bytes,
            "source_events_sha256": self.events.digest.hexdigest(),
            "disposition_bytes": self.dispositions.bytes,
            "dispositions_sha256": self.dispositions.digest.hexdigest(),
            "clock_basis": "vendor_receive_order",
            "historical_monotonic": "UNKNOWN",
            "clock_offset": "UNKNOWN",
            "clock_accuracy": "UNKNOWN",
            "native_sequence": "UNKNOWN",
            "capture_completeness": "UNKNOWN",
            "min_notional_as_of": "UNKNOWN",
            "metadata_changes_complete": "UNKNOWN",
            "actual_account_fees": "UNKNOWN",
            "history_role": "development_exposed",
            "data_ready": False,
            "product_spot_profile_ready": False,
            "replay_qualified": False,
            "protocol_admitted": False,
            "model_access": False,
            "M1_enabled": False,
            "external_human_complete": False,
        }


def inspect_sample(
    paths: list[Path], metadata: bytes, output: Path, config: dict[str, Any]
) -> dict[str, Any]:
    """Inspect private decoded originals, retaining explicit bounded partial output."""
    output.mkdir(parents=True, exist_ok=True)
    events = Writer(output / "source-events.jsonl", config["limits"]["converted_bytes"])
    try:
        dispositions = Writer(output / "dispositions.jsonl", config["limits"]["dispositions_bytes"])
    except BaseException:
        events.close()
        raise
    inspector = Inspector(config, events, dispositions)
    failure = None
    try:
        if len(paths) > 10 or len(set(paths)) != len(paths):
            _fail("raw_paths")
        inspector.metadata(metadata)
        for offset, path in enumerate(paths):
            inspector.inspect_file(path, offset)
    except InspectionFailure as exc:
        failure = str(exc)
        inspector.error(failure, exc.origin)
        inspector.invalidate()
    except (OSError, KeyError, TypeError, ValueError):
        failure = "inspection_io_or_shape"
        inspector.error(failure)
        inspector.invalidate()
    finally:
        events.close()
        dispositions.close()
    report = inspector.report(failure)
    encoded = _canonical(report)
    if len(encoded) > config["limits"]["report_bytes"]:
        raise InspectionFailure("report_bytes_limit")
    with (output / "inspection.json").open("xb") as file:
        if file.write(encoded) != len(encoded):
            raise InspectionFailure("short_write")
    return report
