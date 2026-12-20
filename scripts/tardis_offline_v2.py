"""Bounded offline-v2 interpretation of sealed originals; no acquisition or replay."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import stat
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any


def _legacy_module():
    name = "_tardis_offline_v2_legacy"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, Path(__file__).with_name("tardis_sample_inspection.py")
        )
        if spec is None or spec.loader is None:
            raise ImportError("offline_v2_legacy_module")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


legacy = _legacy_module()
InspectionFailure = legacy.InspectionFailure
SCHEMA = "tardis-bitmex-offline-inspection/v2"
EVENT_SCHEMA = "tardis-bitmex-offline-source-event/v2"
DISPOSITION_SCHEMA = "tardis-bitmex-offline-disposition/v2"
SYMBOL = "XBT_USDT"
ROW_FIELDS = {
    **legacy._ROW_FIELDS,
    "instrument": legacy._ROW_FIELDS["instrument"] | {"transactTime"},
}


def _fail(code: str, origin: dict[str, Any] | None = None) -> Any:
    raise InspectionFailure(code, origin)


def _check_profile(config: dict[str, Any]) -> None:
    if (
        not isinstance(config, dict)
        or config.get("schema") != SCHEMA
        or config.get("exchange") != "bitmex"
        or config.get("symbol") != SYMBOL
        or config.get("market") != "spot"
    ):
        _fail("offline_profile")
    limits = config.get("limits")
    maxima = {
        "read_chunk_bytes": 65536,
        "line_bytes": 2097152,
        "metadata_bytes": 65536,
        "decoded_body_bytes": 8388608,
        "total_decoded_bytes": 33554432,
        "lines": 100000,
        "rows": 100000,
        "levels_per_side": 10000,
        "converted_events": 10000,
        "converted_bytes": 8388608,
        "dispositions_bytes": 16777216,
        "report_bytes": 1048576,
    }
    if not isinstance(limits, dict) or any(
        type(limits.get(key)) is not int or not 0 < limits[key] <= maximum
        for key, maximum in maxima.items()
    ):
        _fail("offline_profile_limits")


class CanonicalSink:
    """One canonical encoder and identical bounds for file and digest-only sinks."""

    def __init__(self, path: Path | None, limit: int) -> None:
        self.limit = limit
        self.bytes = 0
        self.records = 0
        self.digest = hashlib.sha256()
        self.file = path.open("xb", buffering=0) if path is not None else None

    def append(self, value: dict[str, Any]) -> None:
        data = legacy._canonical(value)
        if self.bytes + len(data) > self.limit:
            _fail("output_bytes_limit")
        if self.file is not None and self.file.write(data) != len(data):
            _fail("short_write")
        self.bytes += len(data)
        self.records += 1
        self.digest.update(data)

    def close(self) -> None:
        if self.file is not None:
            try:
                self.file.flush()
            finally:
                self.file.close()


class OfflineInspector(legacy.Inspector):
    def __init__(self, config, events, dispositions) -> None:
        super().__init__(config, events, dispositions)
        self.historical_crosscheck = self.crosscheck.copy()
        self.counts["native_transact_time_missing"] = 0
        self.counts["native_primary_time_missing"] = 0

    def invalidate_instrument(self) -> None:
        self.instrument = None
        self.crosscheck = dict.fromkeys(self.crosscheck, "UNKNOWN")

    def invalidate(self) -> None:
        super().invalidate()
        self.invalidate_instrument()

    def disposition(self, kind, origin, status, **extra) -> None:
        try:
            self.dispositions.append(
                {
                    "schema": DISPOSITION_SCHEMA,
                    "kind": kind,
                    "origin": origin,
                    "status": status,
                    **extra,
                }
            )
        except InspectionFailure as exc:
            raise InspectionFailure(str(exc), exc.origin or origin) from exc
        self.counts[kind + "_dispositions"] += 1

    def event(self, event) -> None:
        origin = event.get("origin")
        if self.counts["converted_events"] >= self.limits["converted_events"]:
            _fail("converted_events_limit", origin)
        try:
            self.events.append({"schema": EVENT_SCHEMA, **event})
        except InspectionFailure as exc:
            raise InspectionFailure(str(exc), exc.origin or origin) from exc
        self.counts["converted_events"] += 1

    def native_time(self, row) -> dict[str, Any]:
        result = super().native_time(row)
        field = (
            "timestamp"
            if row.get("timestamp") is not None
            else "transactTime"
            if row.get("transactTime") is not None
            else None
        )
        result.update(
            exchange_primary_time=row[field] if field is not None else None,
            exchange_primary_time_ns=(
                result["exchange_timestamp_ns"]
                if field == "timestamp"
                else result["exchange_transact_time_ns"]
                if field == "transactTime"
                else None
            ),
            exchange_primary_time_field=field,
        )
        return result

    def _current_crosscheck(self) -> None:
        self.crosscheck = {
            field: ("MATCH" if field != "minNotional" else "OBSERVED_UNQUALIFIED")
            if self.instrument is not None and field in self.instrument
            else "UNKNOWN"
            for field in self.crosscheck
        }
        for field, value in self.crosscheck.items():
            if value != "UNKNOWN":
                self.historical_crosscheck[field] = value

    def message(self, message, origin, receive) -> None:
        table, action = message.get("table"), message.get("action")
        rows = message.get("data")
        extras = sorted(set(message) - legacy._TOP_FIELDS)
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
            self.disposition("line", origin, "rejected", reason="rows_limit")
            _fail("rows_limit", origin)
        supported = (
            type(table) is str
            and table in ROW_FIELDS
            and type(action) is str
            and action in ("partial", "insert", "update", "delete")
            and (table != "trade" or action in ("partial", "insert"))
        )
        if not supported:
            self.disposition("line", origin, "unsupported", uninterpreted_fields=extras)
            for index, _row in enumerate(rows):
                self.disposition("row", {**origin, "row_index": index}, "unsupported")
                self.counts["unsupported_rows"] += 1
            self.error("unsupported_table_or_action", origin)
            self.invalidate()
            return

        target_rows = sum(isinstance(row, dict) and row.get("symbol") == SYMBOL for row in rows)
        filter_value = message.get("filter")
        filter_target = filter_value == {"symbol": SYMBOL}
        explicit_other = (
            isinstance(filter_value, dict)
            and type(filter_value.get("symbol")) is str
            and filter_value["symbol"] != SYMBOL
        )
        target_book = table == "orderBookL2" and (
            target_rows > 0 or (action == "partial" and not rows and filter_target)
        )
        partial_book = target_book and action == "partial"
        instrument_partial = table == "instrument" and action == "partial"
        global_instrument_absence = instrument_partial and not target_rows and not explicit_other
        shadow = {} if partial_book else self.book.copy()
        side_counts = {side: sum(key[2] == side for key in shadow) for side in ("Buy", "Sell")}
        instrument_shadow = {} if instrument_partial else (self.instrument or {}).copy()
        trade_shadow = self.trade_ids.copy()
        pending = []
        error = None
        if partial_book:
            keys = message.get("keys")
            if (
                not isinstance(keys, list)
                or any(type(key) is not str for key in keys)
                or len(keys) != len(set(keys))
                or set(keys) != legacy._BASE_KEYS
            ):
                error = "book_partial_keys"
        if target_book and action != "partial" and not self.book_valid:
            error = error or "book_before_partial"
        if instrument_partial and (target_rows or global_instrument_absence):
            if message.get("keys") != ["symbol"]:
                error = error or "instrument_partial_keys"
            if target_rows > 1:
                error = error or "instrument_duplicate_symbol"
        if (
            table == "instrument"
            and target_rows
            and action != "partial"
            and self.instrument is None
        ):
            error = error or "instrument_before_partial"

        for index, row in enumerate(rows):
            row_origin = {**origin, "row_index": index}
            if not isinstance(row, dict):
                pending.append((row_origin, "row_not_object", None, []))
                error = error or "row_not_object"
                continue
            unknown = sorted(set(row) - ROW_FIELDS[table])
            self.counts["unsupported_fields"] += len(unknown)
            if type(row.get("symbol")) is not str:
                pending.append((row_origin, "row_symbol_required", None, unknown))
                error = error or "row_symbol_required"
                continue
            if row["symbol"] != SYMBOL:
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
                        "symbol": SYMBOL,
                        "trade_id": identifier,
                        "side": row["side"],
                        "price": price,
                        "native_size": str(size),
                        "quantity_btc": quantity,
                        "order_lot_ratio": order_ratio,
                        "order_grid_integral": order_ratio["denominator"] == "1",
                        "new_trade": action == "insert",
                        "duplicate_trade_id": duplicate,
                        "conflicting_trade_id": conflict,
                        **self.native_time(row),
                    }
                elif action == "delete":
                    event = {
                        "kind": "instrument_delete",
                        "action": action,
                        "symbol": SYMBOL,
                        **self.native_time(row),
                    }
                else:
                    event = {**self.instrument_row(row, instrument_shadow), "action": action}
                pending.append((row_origin, "applied", event, unknown))
            except InspectionFailure as exc:
                pending.append((row_origin, str(exc), None, unknown))
                error = error or str(exc)

        if error:
            self.disposition("line", origin, "rejected", reason=error, uninterpreted_fields=extras)
            for row_origin, status, _event, unknown in pending:
                if status == "filtered_symbol":
                    self.counts["filtered_rows"] += 1
                self.disposition(
                    "row",
                    row_origin,
                    "not_applied_atomic_message" if status == "applied" else status,
                    uninterpreted_fields=unknown,
                )
            self.error(error, origin)
            self.invalidate()
            return

        if table == "trade":
            self.trade_ids = trade_shadow
        if target_book:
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
        elif table == "instrument" and target_rows:
            self.instrument = None if action == "delete" else instrument_shadow
            if instrument_partial:
                self.instrument_seen = True
            self.counts["instrument_partials" if instrument_partial else "instrument_updates"] += 1
            self._current_crosscheck()
        elif global_instrument_absence:
            self.invalidate_instrument()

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
                self.counts["order_grid_remainders"] += int(
                    event.get("order_grid_integral") is False
                )
                self.counts["native_timestamp_missing"] += int(
                    event.get("exchange_timestamp") is None
                )
                self.counts["native_transact_time_missing"] += int(
                    event.get("exchange_transact_time") is None
                )
                self.counts["native_primary_time_missing"] += int(
                    event.get("exchange_primary_time") is None
                )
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

    def _overlong(self, prefix, path, raw_hash, byte_offset, physical_line) -> None:
        self.counts["lines"] += 1
        origin = {
            "raw_path": path.name,
            "raw_sha256": raw_hash,
            "byte_offset": byte_offset,
            "byte_length": "UNKNOWN",
            "line_number": physical_line,
            "line_sha256": "UNKNOWN",
            "row_index": None,
            "line_complete": False,
            "observed_prefix_bytes": len(prefix),
            "observed_prefix_sha256": hashlib.sha256(prefix).hexdigest(),
            "full_line_length": "UNKNOWN",
            "full_line_sha256": "UNKNOWN",
            "unread_line_remainder": "NOT_EVALUATED",
            "subsequent_input": "NOT_EVALUATED",
        }
        self.disposition("line", origin, "rejected", reason="line_bytes_limit")
        _fail("line_bytes_limit", origin)

    def _line(self, line, path, raw_hash, byte_offset, physical_line) -> None:
        self.counts["lines"] += 1
        origin = {
            "raw_path": path.name,
            "raw_sha256": raw_hash,
            "byte_offset": byte_offset,
            "byte_length": len(line),
            "line_number": physical_line,
            "line_sha256": hashlib.sha256(line).hexdigest(),
            "row_index": None,
        }
        if self.counts["lines"] > self.limits["lines"]:
            self.disposition("line", origin, "rejected", reason="lines_limit")
            _fail("lines_limit", origin)
        if line in (b"\n", b"\r\n"):
            self.counts["disconnects"] += 1
            self.invalidate()
            self.disposition("line", origin, "disconnect")
            return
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
            receive = legacy.timestamp_ns(self.receive_literal)
            minute_start = self.start + int(path.stem[-2:]) * 60 * 10**9
            if not minute_start <= receive < minute_start + 60 * 10**9:
                _fail("receive_outside_minute")
            if self.previous_receive is not None and receive < self.previous_receive:
                _fail("receive_order_regression")
            self.previous_receive = receive
            message = legacy._json(body)
            if not isinstance(message, dict):
                _fail("message_not_object")
        except InspectionFailure as exc:
            self.disposition("line", origin, "rejected", reason=str(exc))
            raise InspectionFailure(str(exc), origin) from exc
        try:
            self.message(message, origin, receive)
        except InspectionFailure as exc:
            raise InspectionFailure(str(exc), exc.origin or origin) from exc

    def inspect_file(self, path, offset) -> None:
        if path.name != f"raw-{offset:02d}.ndjson":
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
            chunk_limit = self.limits["read_chunk_bytes"]
            while chunk := file.read(chunk_limit):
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
            pending = bytearray()
            byte_offset = 0
            physical_line = 0
            read_bytes = 0
            limit = self.limits["line_bytes"]
            while True:
                chunk = file.read(min(chunk_limit, limit + 1 - len(pending)))
                if not chunk:
                    if pending:
                        physical_line += 1
                        self._line(bytes(pending), path, raw_hash, byte_offset, physical_line)
                        byte_offset += len(pending)
                    break
                read_bytes += len(chunk)
                if read_bytes > initial.st_size:
                    _fail("raw_mutated")
                check.update(chunk)
                pending.extend(chunk)
                while (newline := pending.find(b"\n")) != -1:
                    end = newline + 1
                    line = bytes(pending[:end])
                    if len(line) > limit:
                        self._overlong(
                            line[: limit + 1], path, raw_hash, byte_offset, physical_line + 1
                        )
                    physical_line += 1
                    self._line(line, path, raw_hash, byte_offset, physical_line)
                    byte_offset += end
                    del pending[:end]
                if len(pending) > limit:
                    self._overlong(bytes(pending), path, raw_hash, byte_offset, physical_line + 1)
            final = os.fstat(file.fileno())
            if (
                (initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns)
                != (final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns)
                or check.hexdigest() != raw_hash
                or byte_offset != initial.st_size
            ):
                _fail("raw_mutated")
            self.counts["raw_files"] += 1

    def report(self, failure) -> dict[str, Any]:
        report = super().report(failure)
        complete = report["all_ten_files_parsed"]
        accounting = report["all_raw_lines_accounted"] and report["all_message_rows_accounted"]
        if report["status"] == "PASS" and not (
            complete
            and accounting
            and self.book_valid
            and self.instrument_seen
            and self.instrument is not None
        ):
            report["status"] = "PARTIAL"
        report.update(
            schema=SCHEMA,
            source_event_records=self.events.records,
            disposition_records=self.dispositions.records,
            instrument_segment_valid=self.instrument is not None,
            current_target_instrument_valid=self.instrument is not None,
            instrument_historical_crosscheck=self.historical_crosscheck,
            primary_native_time_policy="timestamp_then_transactTime",
            original_source_run=self.config.get("original_source_run"),
            original_result=self.config.get("original_result"),
            new_market_requests=0,
        )
        return report


def deterministic_projection(report: dict[str, Any]) -> dict[str, Any]:
    """Stable source, semantic verdict and output facts, excluding execution clocks."""
    keys = (
        "schema",
        "status",
        "failure",
        "errors",
        "counts",
        "all_ten_files_parsed",
        "all_raw_lines_accounted",
        "all_message_rows_accounted",
        "raw_inputs",
        "metadata_sha256",
        "bootstrap_observed",
        "first_valid_book_receive_ns",
        "final_book_valid",
        "final_book_levels",
        "trade_mapping",
        "instrument_observed",
        "instrument_crosscheck",
        "instrument_segment_valid",
        "current_target_instrument_valid",
        "instrument_historical_crosscheck",
        "source_event_bytes",
        "source_event_records",
        "source_events_sha256",
        "disposition_bytes",
        "disposition_records",
        "dispositions_sha256",
        "clock_basis",
        "historical_monotonic",
        "clock_offset",
        "clock_accuracy",
        "native_sequence",
        "capture_completeness",
        "min_notional_as_of",
        "metadata_changes_complete",
        "actual_account_fees",
        "history_role",
        "primary_native_time_policy",
        "original_source_run",
        "original_result",
        "new_market_requests",
    )
    return {key: report[key] for key in keys}


def inspect_offline_v2(
    paths: list[Path],
    metadata: bytes,
    output: Path,
    config: dict[str, Any],
    *,
    digest_only: bool = False,
) -> dict[str, Any]:
    """Interpret supplied read-only originals; digest mode never opens an output path."""
    _check_profile(config)
    if type(digest_only) is not bool:
        _fail("offline_digest_mode")
    if not digest_only:
        output.mkdir(parents=True, exist_ok=True)
    events = CanonicalSink(
        None if digest_only else output / "source-events.jsonl", config["limits"]["converted_bytes"]
    )
    try:
        dispositions = CanonicalSink(
            None if digest_only else output / "dispositions.jsonl",
            config["limits"]["dispositions_bytes"],
        )
    except BaseException:
        events.close()
        raise
    inspector = OfflineInspector(config, events, dispositions)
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
        for sink in (events, dispositions):
            try:
                sink.close()
            except OSError:
                if failure is None:
                    failure = "inspection_io_or_shape"
                    inspector.error(failure)
                    inspector.invalidate()
    report = inspector.report(failure)
    encoded = legacy._canonical(report)
    if len(encoded) > config["limits"]["report_bytes"]:
        _fail("report_bytes_limit")
    if not digest_only:
        with (output / "inspection.json").open("xb") as file:
            if file.write(encoded) != len(encoded):
                _fail("short_write")
    return report
