"""Read-only, bounded accounting of sealed source DTOs; no market/state admission."""

import hashlib
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from math import gcd
from typing import Never, Protocol, cast

type Row = dict[str, object]
type Carrier = tuple[str, str, int, int, int, str]

PROFILE_SHA256 = "db839977113c2da6f7d9e300c6ea5ecd68434bc3561d12f55f248baafb07677c"
CONTRACT_SHA256 = PROFILE_SHA256
SOURCE_MANIFEST_SHA256 = "d5e17d1358926808000ca33305d3931035c3dd6b66d2311eb11b4d2194e1904c"
ACTUAL_PROFILE_ID = "sealed-bitmex-XBT_USDT-source-v2-20260701-0000-0010"
SOURCE_EVENTS_BYTES = 7_199_395
SOURCE_EVENTS_SHA256 = "6bd2ffb03e7c7efde8a7631ee3d6e9960d389a4d0ed5a912f248764857f84cd5"
DISPOSITIONS_BYTES = 15_178_575
DISPOSITIONS_SHA256 = "a8b9992fc4377125fa16c9ff2089c2e1825bb6e578370b01dcd343ab3aab8c15"
MAX_INPUT_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 24 * 1024 * 1024
MAX_RESULT_BYTES = 1024 * 1024
MAX_RECORDS = 100_000
MAX_DEPTH = 32
MAX_CHUNK_BYTES = 65_536
FORMAT_ID = "tickwitness.sealed-spot-dto-audit.v1"

_HEX = r"[0-9a-f]{64}"
_UINT = r"0|[1-9][0-9]*"
_SINT = r"0|-?[1-9][0-9]*"
_UTC = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,9})?Z"
_NUMBER = r"-?(?:0|[1-9][0-9]*)(?:[.][0-9]+)?(?:[eE][+-]?[0-9]+)?"
_INT64_MAX = (1 << 63) - 1
_ORIGIN_FIELDS = {
    "raw_path",
    "raw_sha256",
    "byte_offset",
    "byte_length",
    "line_number",
    "line_sha256",
    "row_index",
}
_NATIVE_FIELDS = {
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
} | _NATIVE_FIELDS
_PRICED = {
    "side",
    "price",
    "native_size",
    "quantity_btc",
    "order_lot_ratio",
    "order_grid_integral",
}
_ADDITIONAL = {
    "book": _PRICED | {"native_id"},
    "trade": _PRICED
    | {
        "trade_id",
        "new_trade",
        "duplicate_trade_id",
        "conflicting_trade_id",
    },
    "instrument": {"observed_fields"},
    "instrument_delete": set(),
}
_ACTIONS = {
    "book": {"partial", "insert", "update", "delete"},
    "trade": {"partial", "insert"},
    "instrument": {"partial", "insert", "update"},
    "instrument_delete": {"delete"},
}
_CODES = frozenset(
    {
        "INVALID_BINDING",
        "INPUT_IDENTITY_MISMATCH",
        "INPUT_LIMIT_EXCEEDED",
        "RECORD_LIMIT_EXCEEDED",
        "INVALID_UTF8",
        "INVALID_JSONL_FRAMING",
        "MALFORMED_JSON",
        "JSON_DEPTH_LIMIT",
        "DUPLICATE_JSON_KEY",
        "UNKNOWN_FIELD_OR_SCHEMA",
        "INVALID_FIELD_TYPE",
        "INVALID_LEXEME_OR_RATIONAL",
        "INVALID_VARIANT_RELATION",
        "ORIGIN_CONFLICT",
        "PARENT_DISPOSITION_MISMATCH",
        "ATOM_ROW_ACCOUNTING_MISMATCH",
        "INPUT_IO_ERROR",
        "INPUT_CHANGED",
        "IMMUTABILITY_UNKNOWN",
        "RESULT_LIMIT_EXCEEDED",
    }
)
_COUNT_NAMES = (
    "events",
    "book",
    "trade_insert",
    "trade_seed",
    "instrument",
    "instrument_delete",
    "dispositions",
    "line_dispositions",
    "row_dispositions",
    "applied_rows",
    "filtered_rows",
    "unsupported_rows",
    "atomic_not_applied_rows",
    "other_reason_rows",
    "joined_events",
    "unmatched_events",
    "ambiguous_events",
    "duplicate_parent_rows",
    "product_records_emitted",
    "crosswalk_records_emitted",
)
_OPAQUE_NAMES = (
    "line_controls",
    "line_disconnects",
    "line_unsupported",
    "line_rejected",
    "parsed_zero_event_carriers",
    "uninterpreted_name_occurrences",
    "native_timestamp_missing",
    "native_transact_time_missing",
    "native_primary_time_missing",
    "other_reason_occurrences",
)
_POINTER_FIELDS: set[str] = (
    _COMMON
    | _ORIGIN_FIELDS
    | _PRICED
    | _NATIVE_FIELDS
    | {component for fields in _ADDITIONAL.values() for component in fields}
    | {
        "input_profile",
        "contract_sha256",
        "request_sha256",
        "inputs",
        "source_events",
        "dispositions",
        "input_immutability",
        "initial_snapshot",
        "final_snapshot",
        "status",
        "device",
        "inode",
        "size_bytes",
        "mtime_ns",
        "numerator",
        "denominator",
        "uninterpreted_fields",
        "reason",
        "observed_fields",
        "tickSize",
        "lotSize",
        "underlyingToPositionMultiplier",
        "timestamp",
        "minNotional",
        "minOrderQty",
        "<unknown>",
    }
)
_GATES: Row = {
    "raw_source_integrity": "EXISTING_SCOPED_V2_PASS_REFERENCE_NOT_REVERIFIED",
    "product_observation_mapping": "NOT_PERFORMED",
    "full_product_crosswalk": "NOT_CREATED",
    "state_reconstruction": "NOT_PERFORMED",
    "unrecorded_control_values_scope_time": "UNKNOWN",
    "PIT_cutoff_or_historical_availability": "NOT_EVALUATED",
    "native_continuous_sequence": "UNKNOWN",
    "capture_completeness": "UNKNOWN",
    "unit_money_cash_or_native_qualification": "NOT_PERFORMED",
    "historical_execution": "NOT_EVALUABLE",
    "hypothetical_execution": "NOT_ADMITTED",
    "research_admission": "NOT_ADMITTED",
    "rights_requalification": "NOT_PERFORMED",
    "data_redistribution_grant": False,
    "DataReady": False,
    "product_spot_ready": False,
    "executable": False,
    "model": "PAUSED",
    "M1": "DISABLED",
    "M2": "unsupported",
    "external_human": "0/0 PENDING",
    "independent_security": "NOT_PERFORMED",
    "release": "ALPHA/HOLD",
    "CURRENT": 132,
}


class SealedDtoAuditValidationError(ValueError):
    """A closed code and structural location; never reflect source material."""

    def __init__(
        self,
        code: str,
        input_role: str = "binding",
        dto_ordinal: int | None = None,
        field_pointer: str = "/",
    ) -> None:
        self.code = code if type(code) is str and code in _CODES else "INVALID_FIELD_TYPE"
        self.input_role = (
            input_role
            if type(input_role) is str
            and input_role in {"binding", "source_events", "dispositions"}
            else "binding"
        )
        self.dto_ordinal = (
            dto_ordinal if type(dto_ordinal) is int and 1 <= dto_ordinal <= MAX_RECORDS else None
        )
        safe_pointer = type(field_pointer) is str and len(field_pointer) <= 256
        if safe_pointer:
            safe_pointer = field_pointer == "/" or (
                field_pointer.startswith("/")
                and all(
                    part in _POINTER_FIELDS or re.fullmatch(r"[0-9]+", part) is not None
                    for part in field_pointer[1:].split("/")
                )
            )
        self.field_pointer = field_pointer if safe_pointer else "/"
        super().__init__(
            f"{self.code} at {self.input_role}:{self.dto_ordinal}:{self.field_pointer}"
        )


def _fail(code: str, pointer: str = "/") -> Never:
    raise SealedDtoAuditValidationError(code, field_pointer=pointer)


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


@dataclass(frozen=True, slots=True)
class SyntheticDtoAuditBinding:
    """Explicit fixture identities, with no path to actual-source qualification."""

    profile_id: str
    source_events_bytes: int
    source_events_sha256: str
    dispositions_bytes: int
    dispositions_sha256: str

    def __post_init__(self) -> None:
        if (
            type(self.profile_id) is not str
            or re.fullmatch(r"synthetic-[A-Za-z0-9_-]{1,80}", self.profile_id) is None
            or self.profile_id == ACTUAL_PROFILE_ID
        ):
            _fail("INVALID_BINDING", "/input_profile")
        sizes = (self.source_events_bytes, self.dispositions_bytes)
        if any(type(n) is not int or not 0 <= n <= MAX_INPUT_BYTES for n in sizes):
            _fail("INVALID_BINDING", "/inputs")
        if sum(sizes) > MAX_TOTAL_BYTES:
            _fail("INVALID_BINDING", "/inputs")
        for digest in (self.source_events_sha256, self.dispositions_sha256):
            if (
                type(digest) is not str
                or re.fullmatch(_HEX, digest) is None
                or digest in {SOURCE_EVENTS_SHA256, DISPOSITIONS_SHA256}
            ):
                _fail("INVALID_BINDING", "/inputs")

    @property
    def manifest_sha256(self) -> str:
        return hashlib.sha256(
            _canonical(
                {
                    "profile_id": self.profile_id,
                    "source_events_bytes": self.source_events_bytes,
                    "source_events_sha256": self.source_events_sha256,
                    "dispositions_bytes": self.dispositions_bytes,
                    "dispositions_sha256": self.dispositions_sha256,
                }
            )
        ).hexdigest()


@dataclass(frozen=True, slots=True)
class _Binding:
    profile_id: str
    source_role: str
    manifest_sha256: str
    sizes: tuple[int, int]
    hashes: tuple[str, str]


class _Digest(Protocol):
    def update(self, data: bytes) -> None: ...

    def hexdigest(self) -> str: ...


@dataclass(slots=True)
class _Input:
    role: str
    file_name: str
    expected_bytes: int
    expected_sha256: str
    observed_bytes: int = 0
    records: int = 0
    eof: bool = False
    digest: _Digest = field(default_factory=hashlib.sha256)

    def view(self) -> Row:
        observed = self.digest.hexdigest() if self.observed_bytes or self.eof else None
        status = "NOT_EVALUATED"
        if self.eof:
            status = (
                "MATCH"
                if self.observed_bytes == self.expected_bytes and observed == self.expected_sha256
                else "MISMATCH"
            )
        return {
            "file_name": self.file_name,
            "expected_bytes": self.expected_bytes,
            "observed_bytes": self.observed_bytes,
            "expected_sha256": self.expected_sha256,
            "observed_sha256": observed,
            "eof_seen": self.eof,
            "records": self.records,
            "hash_status": status,
        }


@dataclass(frozen=True, slots=True)
class _Event:
    carrier: Carrier
    row_index: int
    ordinal: int
    record_sha256: str
    bucket: str
    action: str


@dataclass(slots=True)
class _Audit:
    binding: _Binding
    request_sha256: str
    inputs: list[_Input]
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_COUNT_NAMES, 0))
    opaque: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_OPAQUE_NAMES, 0))
    events: dict[tuple[Carrier, int], _Event] = field(default_factory=dict)
    event_carriers: list[Carrier] = field(default_factory=list)
    event_carrier_seen: set[Carrier] = field(default_factory=set)
    parents: set[Carrier] = field(default_factory=set)
    by_line: dict[tuple[str, int], Carrier] = field(default_factory=dict)
    by_offset: dict[tuple[str, int], Carrier] = field(default_factory=dict)
    raw_hashes: dict[str, str] = field(default_factory=dict)
    joined: set[tuple[Carrier, int]] = field(default_factory=set)
    book_groups: set[tuple[Carrier, str]] = field(default_factory=set)
    carrier_variants: dict[Carrier, tuple[str, str]] = field(default_factory=dict)
    event_parent_cursor: int = 0
    current_parent: Carrier | None = None
    current_status: str | None = None
    next_row: int = 0
    last_event_carrier: Carrier | None = None
    last_event_row: int = -1
    finding: SealedDtoAuditValidationError | None = None
    join_finalized: bool = False

    def carrier(self, value: object, line: bool) -> tuple[Carrier, int | None]:
        origin = _object(value, _ORIGIN_FIELDS, "/origin")
        path = _text(origin["raw_path"], r"raw-0[0-9][.]ndjson", "/origin/raw_path")
        raw_sha = _text(origin["raw_sha256"], _HEX, "/origin/raw_sha256")
        offset = _integer(origin["byte_offset"], 0, "/origin/byte_offset")
        length = _integer(origin["byte_length"], 1, "/origin/byte_length")
        number = _integer(origin["line_number"], 1, "/origin/line_number")
        line_sha = _text(origin["line_sha256"], _HEX, "/origin/line_sha256")
        index = origin["row_index"]
        if line:
            if index is not None:
                _fail("INVALID_VARIANT_RELATION", "/origin/row_index")
        else:
            index = _integer(index, 0, "/origin/row_index")
        carrier: Carrier = (path, raw_sha, offset, length, number, line_sha)
        for mapping, key in ((self.by_line, (path, number)), (self.by_offset, (path, offset))):
            prior = mapping.get(key)
            if prior is not None and prior != carrier:
                _fail("ORIGIN_CONFLICT", "/origin")
        if path in self.raw_hashes and self.raw_hashes[path] != raw_sha:
            _fail("ORIGIN_CONFLICT", "/origin/raw_sha256")
        self.by_line[(path, number)] = carrier
        self.by_offset[(path, offset)] = carrier
        self.raw_hashes[path] = raw_sha
        return carrier, index

    def source(self, value: object, raw: bytes, ordinal: int) -> None:
        row = _mapping(value, "/")
        kind = row.get("kind")
        if type(kind) is not str or kind not in _ADDITIONAL:
            _fail("UNKNOWN_FIELD_OR_SCHEMA", "/kind")
        row = _object(row, _COMMON | _ADDITIONAL[kind], "/")
        if row["schema"] != "tardis-bitmex-offline-source-event/v2":
            _fail("UNKNOWN_FIELD_OR_SCHEMA", "/schema")
        if row["symbol"] != "XBT_USDT" or row["clock_basis"] != "vendor_receive_order":
            _fail("INVALID_VARIANT_RELATION", "/symbol")
        action = _text(row["action"], r"[a-z_]+", "/action")
        if action not in _ACTIONS[kind]:
            _fail("INVALID_VARIANT_RELATION", "/action")
        _text(row["receive_timestamp"], _UTC, "/receive_timestamp")
        _ns(row["receive_timestamp_ns"], "/receive_timestamp_ns")
        _native_times(row)
        if kind in {"book", "trade"}:
            _text(row["side"], r"Buy|Sell", "/side")
            _number(row["price"], "/price")
            _uint63(row["native_size"], "/native_size")
            _rational(row["quantity_btc"], "/quantity_btc")
            denominator = _rational(row["order_lot_ratio"], "/order_lot_ratio")
            flag = _boolean(row["order_grid_integral"], "/order_grid_integral")
            if flag != (denominator == 1):
                _fail("INVALID_VARIANT_RELATION", "/order_grid_integral")
        if kind == "book":
            _uint63(row["native_id"], "/native_id")
        elif kind == "trade":
            trade_id = row["trade_id"]
            if type(trade_id) is not str or not 1 <= len(trade_id) <= 256:
                _fail("INVALID_FIELD_TYPE", "/trade_id")
            new = _boolean(row["new_trade"], "/new_trade")
            duplicate = _boolean(row["duplicate_trade_id"], "/duplicate_trade_id")
            conflict = _boolean(row["conflicting_trade_id"], "/conflicting_trade_id")
            if new != (action == "insert") or (conflict and not duplicate):
                _fail("INVALID_VARIANT_RELATION", "/new_trade")
        elif kind == "instrument":
            _instrument(row["observed_fields"])
        carrier, index_value = self.carrier(row["origin"], False)
        index = cast("int", index_value)
        prior_variant = self.carrier_variants.get(carrier)
        if prior_variant is not None and prior_variant != (kind, action):
            _fail("INVALID_VARIANT_RELATION", "/kind" if prior_variant[0] != kind else "/action")
        self.carrier_variants[carrier] = (kind, action)
        key = (carrier, index)
        if key in self.events:
            self.counts["ambiguous_events"] += 1
            _fail("ATOM_ROW_ACCOUNTING_MISMATCH", "/origin/row_index")
        if carrier != self.last_event_carrier:
            if carrier in self.event_carrier_seen:
                _fail("ORIGIN_CONFLICT", "/origin")
            self.event_carrier_seen.add(carrier)
            self.event_carriers.append(carrier)
            self.last_event_row = -1
        if index <= self.last_event_row:
            _fail("ORIGIN_CONFLICT", "/origin/row_index")
        self.last_event_carrier, self.last_event_row = carrier, index
        bucket = "trade_insert" if kind == "trade" and action == "insert" else kind
        if kind == "trade" and action == "partial":
            bucket = "trade_seed"
        self.events[key] = _Event(
            carrier, index, ordinal, hashlib.sha256(raw + b"\n").hexdigest(), bucket, action
        )
        self.counts["events"] += 1
        self.counts[bucket] += 1
        if kind == "book":
            self.book_groups.add((carrier, action))
        for name, key_name in (
            ("native_timestamp_missing", "exchange_timestamp"),
            ("native_transact_time_missing", "exchange_transact_time"),
            ("native_primary_time_missing", "exchange_primary_time"),
        ):
            self.opaque[name] += int(row[key_name] is None)

    def disposition(self, value: object) -> None:
        row = _mapping(value, "/")
        if row.get("schema") != "tardis-bitmex-offline-disposition/v2":
            _fail("UNKNOWN_FIELD_OR_SCHEMA", "/schema")
        kind = row.get("kind")
        status = _text(row.get("status"), r"[a-z][a-z0-9_]{0,63}", "/status")
        base = {"schema", "kind", "origin", "status"}
        if kind == "line":
            if status in {"parsed", "control", "unsupported"}:
                fields = base | {"uninterpreted_fields"}
            elif status == "disconnect":
                fields = base
            elif status == "rejected":
                fields = base | {"reason"}
                if "uninterpreted_fields" in row:
                    fields |= {"uninterpreted_fields"}
                _text(row.get("reason"), r"[a-z][a-z0-9_]{0,63}", "/reason")
            else:
                _fail("INVALID_VARIANT_RELATION", "/status")
        elif kind == "row":
            fields = base if status == "unsupported" else base | {"uninterpreted_fields"}
        else:
            _fail("UNKNOWN_FIELD_OR_SCHEMA", "/kind")
        row = _object(row, fields, "/")
        names = _names(row["uninterpreted_fields"]) if "uninterpreted_fields" in row else 0
        carrier, index = self.carrier(row["origin"], kind == "line")
        if kind == "line":
            if carrier in self.parents:
                self.counts["duplicate_parent_rows"] += 1
                _fail("PARENT_DISPOSITION_MISMATCH", "/origin")
            if carrier in self.event_carrier_seen:
                if (
                    self.event_parent_cursor >= len(self.event_carriers)
                    or self.event_carriers[self.event_parent_cursor] != carrier
                ):
                    _fail("PARENT_DISPOSITION_MISMATCH", "/origin")
                self.event_parent_cursor += 1
            self.parents.add(carrier)
            self.current_parent, self.current_status, self.next_row = carrier, status, 0
            self.counts["line_dispositions"] += 1
            if status == "parsed" and carrier not in self.event_carrier_seen:
                self.opaque["parsed_zero_event_carriers"] += 1
            opaque_key = {
                "control": "line_controls",
                "disconnect": "line_disconnects",
                "unsupported": "line_unsupported",
                "rejected": "line_rejected",
            }
            if status in opaque_key:
                self.opaque[opaque_key[status]] += 1
            if status == "rejected":
                self.opaque["other_reason_occurrences"] += 1
        else:
            if carrier != self.current_parent or index != self.next_row:
                _fail("PARENT_DISPOSITION_MISMATCH", "/origin/row_index")
            key = (carrier, index)
            if status == "applied":
                if self.current_status != "parsed" or key not in self.events:
                    _fail("ATOM_ROW_ACCOUNTING_MISMATCH", "/status")
                self.joined.add(key)
                self.counts["joined_events"] += 1
                bucket = "applied_rows"
            else:
                if key in self.events:
                    _fail("ATOM_ROW_ACCOUNTING_MISMATCH", "/status")
                bucket = {
                    "filtered_symbol": "filtered_rows",
                    "unsupported": "unsupported_rows",
                    "not_applied_atomic_message": "atomic_not_applied_rows",
                }.get(status, "other_reason_rows")
                if bucket == "other_reason_rows":
                    self.opaque["other_reason_occurrences"] += 1
            self.counts[bucket] += 1
            self.counts["row_dispositions"] += 1
            self.next_row += 1
        self.counts["dispositions"] += 1
        self.opaque["uninterpreted_name_occurrences"] += names

    def report(self) -> Row:
        complete = self.finding is None
        failure = self.finding
        sample: list[Row] = []
        if failure is not None:
            sample.append(
                {
                    "code": failure.code,
                    "input_role": failure.input_role,
                    "dto_ordinal": failure.dto_ordinal,
                    "field_pointer": failure.field_pointer,
                }
            )
        incomplete = failure is not None and failure.code in {
            "INPUT_IO_ERROR",
            "IMMUTABILITY_UNKNOWN",
        }
        status = "INCOMPLETE" if incomplete else "REFUSED"
        report_counts: Row = {name: value for name, value in self.counts.items()}
        if not self.join_finalized:
            report_counts["unmatched_events"] = None
        report: Row = {
            "format_id": FORMAT_ID,
            "schema_version": 1,
            "contract_sha256": PROFILE_SHA256,
            "request_sha256": self.request_sha256,
            "source_manifest_sha256": self.binding.manifest_sha256,
            "input_profile": self.binding.profile_id,
            "source_role": self.binding.source_role,
            "completion": "COMPLETE" if complete else status,
            "count_scope": "COMPLETE_INPUTS" if complete else "VALIDATED_PREFIX",
            "inputs": {item.role: item.view() for item in self.inputs},
            "input_immutability": {
                "status": "NOT_EVALUATED",
                "source_events": {
                    "status": "NOT_EVALUATED",
                    "initial_snapshot": None,
                    "final_snapshot": None,
                },
                "dispositions": {
                    "status": "NOT_EVALUATED",
                    "initial_snapshot": None,
                    "final_snapshot": None,
                },
            },
            "schema_status": "VALIDATED_CLOSED_REPRESENTATION" if complete else "REFUSED",
            "origin_status": "CONSISTENT_RECORDED_DTO" if complete else "NOT_EVALUATED",
            "accounting_status": "COMPLETE_OVER_PINNED_DTO" if complete else "REFUSED",
            "counts": report_counts,
            "carrier_inventory": {
                "parent_carriers": len(self.parents),
                "event_backed_carriers": len(self.event_carrier_seen & self.parents),
                "book_carriers_by_action": {
                    action: sum(action == a for _, a in self.book_groups)
                    for action in ("partial", "insert", "update", "delete")
                },
                "parsed_zero_event_carriers": self.opaque["parsed_zero_event_carriers"],
            },
            "opaque_inventory": dict(self.opaque),
            "findings": {
                "total_observed": len(sample),
                "samples": sample,
                "truncated": False,
                "unexamined_tail": not all(item.eof for item in self.inputs),
            },
            "gates": dict(_GATES),
        }
        if len(_canonical(report)) > MAX_RESULT_BYTES:
            raise SealedDtoAuditValidationError("RESULT_LIMIT_EXCEEDED")
        return report


def _mapping(value: object, pointer: str) -> Row:
    if type(value) is not dict:
        _fail("INVALID_FIELD_TYPE", pointer)
    return cast("Row", value)


def _object(value: object, fields: set[str], pointer: str) -> Row:
    row = _mapping(value, pointer)
    if row.keys() != fields:
        unknown = row.keys() - fields
        part = "<unknown>" if unknown else sorted(fields - row.keys())[0]
        _fail("UNKNOWN_FIELD_OR_SCHEMA", pointer.rstrip("/") + "/" + part)
    return row


def _text(value: object, pattern: str, pointer: str) -> str:
    if type(value) is not str or re.fullmatch(pattern, value) is None:
        _fail("INVALID_LEXEME_OR_RATIONAL", pointer)
    return value


def _integer(value: object, minimum: int, pointer: str) -> int:
    if type(value) is not int or not minimum <= value <= _INT64_MAX:
        _fail("INVALID_FIELD_TYPE", pointer)
    return value


def _boolean(value: object, pointer: str) -> bool:
    if type(value) is not bool:
        _fail("INVALID_FIELD_TYPE", pointer)
    return value


def _uint63(value: object, pointer: str) -> None:
    text = _text(value, _UINT, pointer)
    if len(text) > 19 or int(text) > _INT64_MAX:
        _fail("INVALID_LEXEME_OR_RATIONAL", pointer)


def _ns(value: object, pointer: str) -> None:
    text = _text(value, _SINT, pointer)
    if len(text.lstrip("-")) > 21:
        _fail("INVALID_LEXEME_OR_RATIONAL", pointer)


def _number(value: object, pointer: str) -> None:
    text = _text(value, _NUMBER, pointer)
    if len(text) > 128 or sum(c.isdigit() for c in text) > 80:
        _fail("INVALID_LEXEME_OR_RATIONAL", pointer)
    exponent = re.search(r"[eE]([+-]?[0-9]+)$", text)
    if exponent is not None and abs(int(exponent.group(1))) > 18:
        _fail("INVALID_LEXEME_OR_RATIONAL", pointer)


def _rational(value: object, pointer: str) -> int:
    row = _object(value, {"numerator", "denominator"}, pointer)
    numerator = _text(row["numerator"], _UINT, pointer + "/numerator")
    denominator = _text(row["denominator"], r"[1-9][0-9]*", pointer + "/denominator")
    if len(numerator) > 78 or len(denominator) > 78:
        _fail("INVALID_LEXEME_OR_RATIONAL", pointer)
    n, d = int(numerator), int(denominator)
    if max(n.bit_length(), d.bit_length()) > 256 or gcd(n, d) != 1:
        _fail("INVALID_LEXEME_OR_RATIONAL", pointer)
    return d


def _native_times(row: Row) -> None:
    for raw_name, ns_name in (
        ("exchange_timestamp", "exchange_timestamp_ns"),
        ("exchange_transact_time", "exchange_transact_time_ns"),
        ("exchange_primary_time", "exchange_primary_time_ns"),
    ):
        raw, ns = row[raw_name], row[ns_name]
        if (raw is None) != (ns is None):
            _fail("INVALID_VARIANT_RELATION", "/" + ns_name)
        if raw is not None:
            _text(raw, _UTC, "/" + raw_name)
            _ns(ns, "/" + ns_name)
    selector: str | None = None
    if row["exchange_timestamp"] is not None:
        selector = "timestamp"
    elif row["exchange_transact_time"] is not None:
        selector = "transactTime"
    expected_raw = row[
        "exchange_timestamp" if selector == "timestamp" else "exchange_transact_time"
    ]
    expected_ns = row[
        "exchange_timestamp_ns" if selector == "timestamp" else "exchange_transact_time_ns"
    ]
    if (
        row["exchange_primary_time_field"] != selector
        or row["exchange_primary_time"] != expected_raw
        or row["exchange_primary_time_ns"] != expected_ns
    ):
        _fail("INVALID_VARIANT_RELATION", "/exchange_primary_time_field")


def _instrument(value: object) -> None:
    row = _mapping(value, "/observed_fields")
    allowed = {
        "symbol",
        "tickSize",
        "lotSize",
        "underlyingToPositionMultiplier",
        "timestamp",
        "minNotional",
        "minOrderQty",
    }
    if row.keys() - allowed:
        _fail("UNKNOWN_FIELD_OR_SCHEMA", "/observed_fields/<unknown>")
    if row.get("symbol") != "XBT_USDT":
        _fail("INVALID_VARIANT_RELATION", "/observed_fields/symbol")
    for name in allowed - {"symbol"}:
        if name in row and row[name] is not None:
            if name == "timestamp":
                _text(row[name], _UTC, "/observed_fields/timestamp")
            else:
                _number(row[name], "/observed_fields/" + name)


def _names(value: object) -> int:
    if type(value) is not list:
        _fail("INVALID_FIELD_TYPE", "/uninterpreted_fields")
    names = cast("list[object]", value)
    prior: str | None = None
    for name in names:
        if type(name) is not str or (prior is not None and name <= prior):
            _fail("INVALID_VARIANT_RELATION", "/uninterpreted_fields")
        prior = name
    return len(names)


def _unique(pairs: list[tuple[str, object]]) -> Row:
    result: Row = {}
    for key, value in pairs:
        if key in result:
            _fail("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _json_int(text: str) -> int:
    if len(text) > 19 or not re.fullmatch(_UINT, text):
        _fail("INVALID_FIELD_TYPE")
    value = int(text)
    if value > _INT64_MAX:
        _fail("INVALID_FIELD_TYPE")
    return value


def _reject_number(_text_value: str) -> Never:
    _fail("MALFORMED_JSON")


def _parse(raw: bytes) -> object:
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        _fail("INVALID_UTF8")
    if text.startswith("\ufeff") or not text.strip() or "\r" in text:
        _fail("INVALID_JSONL_FRAMING")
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
            if depth > MAX_DEPTH:
                _fail("JSON_DEPTH_LIMIT")
        elif char in "]}":
            depth -= 1
    try:
        return cast(
            "object",
            json.loads(
                text,
                object_pairs_hook=_unique,
                parse_int=_json_int,
                parse_float=_reject_number,
                parse_constant=_reject_number,
            ),
        )
    except (RecursionError, ValueError) as error:
        if isinstance(error, SealedDtoAuditValidationError):
            raise
        _fail("MALFORMED_JSON")


def _records(chunks: Iterable[bytes], state: _Input, audit: _Audit) -> Iterator[tuple[int, bytes]]:
    try:
        iterator = iter(chunks)
    except Exception:
        raise SealedDtoAuditValidationError("INPUT_IO_ERROR", state.role) from None
    pending = bytearray()
    ordinal = 0
    while True:
        try:
            chunk = next(iterator)
        except StopIteration:
            state.eof = True
            break
        except Exception:
            raise SealedDtoAuditValidationError("INPUT_IO_ERROR", state.role) from None
        if type(chunk) is not bytes or not 1 <= len(chunk) <= MAX_CHUNK_BYTES:
            raise SealedDtoAuditValidationError("INPUT_LIMIT_EXCEEDED", state.role)
        state.observed_bytes += len(chunk)
        state.digest.update(chunk)
        if (
            state.observed_bytes > state.expected_bytes
            or state.observed_bytes > MAX_INPUT_BYTES
            or sum(item.observed_bytes for item in audit.inputs) > MAX_TOTAL_BYTES
        ):
            raise SealedDtoAuditValidationError("INPUT_LIMIT_EXCEEDED", state.role)
        pending.extend(chunk)
        while True:
            newline = pending.find(b"\n")
            if newline < 0:
                break
            if newline + 1 > MAX_INPUT_BYTES:
                raise SealedDtoAuditValidationError("INPUT_LIMIT_EXCEEDED", state.role)
            raw = bytes(pending[:newline])
            del pending[: newline + 1]
            ordinal += 1
            if sum(item.records for item in audit.inputs) >= MAX_RECORDS:
                raise SealedDtoAuditValidationError("RECORD_LIMIT_EXCEEDED", state.role)
            yield ordinal, raw
        if len(pending) >= MAX_INPUT_BYTES:
            raise SealedDtoAuditValidationError("INPUT_LIMIT_EXCEEDED", state.role)
    if pending:
        raise SealedDtoAuditValidationError("INVALID_JSONL_FRAMING", state.role, ordinal + 1)
    if state.observed_bytes != state.expected_bytes or (
        state.digest.hexdigest() != state.expected_sha256
    ):
        raise SealedDtoAuditValidationError("INPUT_IDENTITY_MISMATCH", state.role)


def _binding_args(contract_sha256: str, request_sha256: str) -> None:
    if type(contract_sha256) is not str or contract_sha256 != PROFILE_SHA256:
        _fail("INVALID_BINDING", "/contract_sha256")
    if type(request_sha256) is not str or re.fullmatch(_HEX, request_sha256) is None:
        _fail("INVALID_BINDING", "/request_sha256")


def _audit(
    source_events: Iterable[bytes],
    dispositions: Iterable[bytes],
    binding: _Binding,
    request_sha256: str,
) -> Row:
    audit = _Audit(
        binding,
        request_sha256,
        [
            _Input("source_events", "source-events.jsonl", binding.sizes[0], binding.hashes[0]),
            _Input("dispositions", "dispositions.jsonl", binding.sizes[1], binding.hashes[1]),
        ],
    )
    role = "source_events"
    ordinal: int | None = None
    try:
        for index, chunks in enumerate((source_events, dispositions)):
            state = audit.inputs[index]
            role, ordinal = state.role, None
            for ordinal, raw in _records(chunks, state, audit):
                value = _parse(raw)
                if index == 0:
                    audit.source(value, raw, ordinal)
                else:
                    audit.disposition(value)
                state.records += 1
        missing = audit.events.keys() - audit.joined
        audit.join_finalized = True
        audit.counts["unmatched_events"] = len(missing)
        if missing:
            raise SealedDtoAuditValidationError(
                "ATOM_ROW_ACCOUNTING_MISMATCH", "dispositions", field_pointer="/origin"
            )
    except SealedDtoAuditValidationError as error:
        record_error = error.input_role == "binding"
        audit.finding = SealedDtoAuditValidationError(
            error.code,
            role if record_error else error.input_role,
            ordinal if record_error else error.dto_ordinal,
            error.field_pointer,
        )
    return audit.report()


def audit_sealed_dto_streams(
    source_events: Iterable[bytes],
    dispositions: Iterable[bytes],
    *,
    contract_sha256: str,
    request_sha256: str,
) -> Row:
    """Audit only the exact two sealed members; binding errors consume no input."""
    _binding_args(contract_sha256, request_sha256)
    return _audit(
        source_events,
        dispositions,
        _Binding(
            ACTUAL_PROFILE_ID,
            "development_exposed",
            SOURCE_MANIFEST_SHA256,
            (SOURCE_EVENTS_BYTES, DISPOSITIONS_BYTES),
            (SOURCE_EVENTS_SHA256, DISPOSITIONS_SHA256),
        ),
        request_sha256,
    )


def audit_synthetic_dto_streams(
    source_events: Iterable[bytes],
    dispositions: Iterable[bytes],
    *,
    binding: SyntheticDtoAuditBinding,
    contract_sha256: str,
    request_sha256: str,
) -> Row:
    """Fixture-only entry; no caller can relabel or override actual identities."""
    _binding_args(contract_sha256, request_sha256)
    if type(binding) is not SyntheticDtoAuditBinding:
        _fail("INVALID_BINDING", "/input_profile")
    binding.__post_init__()
    return _audit(
        source_events,
        dispositions,
        _Binding(
            binding.profile_id,
            "synthetic",
            binding.manifest_sha256,
            (binding.source_events_bytes, binding.dispositions_bytes),
            (binding.source_events_sha256, binding.dispositions_sha256),
        ),
        request_sha256,
    )
