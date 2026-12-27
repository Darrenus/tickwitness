"""Map bounded, explicitly synthetic source occurrences into exact observations."""

import hashlib
import json
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Never, cast

from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    CONTRACT_SHA256,
    MAX_REQUEST_BYTES,
    MAX_TRANSPORT_BYTES,
    PRODUCT_SPOT_CONTRACT_SHA256,
    Carrier,
    ExactRational,
    ParentDisposition,
    ParsedSyntheticSpotSource,
    ProductRepresentationError,
    SourceEvent,
    SpotSourceMappingValidationError,
    UtcTime,
    exact_utc_ns,
    parse_synthetic_source_mapping,
)

type Row = dict[str, object]

__all__ = [
    "CONTRACT_SHA256",
    "MAX_REQUEST_BYTES",
    "MAX_TRANSPORT_BYTES",
    "PRODUCT_SPOT_CONTRACT_SHA256",
    "SyntheticSpotDerivation",
    "map_synthetic_spot_transcript",
]

_MAX_ARTIFACT_BYTES = 1_048_576
_PRIORITY = (
    "INVALID_UTC_CALENDAR",
    "UTC_NS_MISMATCH",
    "UTC_OUT_OF_RANGE",
    "CARRIER_RECEIVE_TIME_MISMATCH",
    "PRIMARY_TIME_MISMATCH",
    "PRODUCT_RATIONAL_LIMIT",
    "NONPOSITIVE_TRADE_PRICE",
    "NONPOSITIVE_TRADE_QUANTITY",
)
_KINDS = (
    "book_batch",
    "new_trade",
    "historical_trade_seed",
    "instrument_rule",
    "source_control",
    "segment_boundary",
)
_RULES = (
    ("tickSize", "price_tick_USDT_per_BTC", 1),
    ("lotSize", "order_lot_BTC", 100_000_000),
    ("minOrderQty", "order_minimum_BTC", 100_000_000),
    ("underlyingToPositionMultiplier", "source_underlying_to_position_multiplier", 1),
    ("minNotional", "min_notional_USDT", 1),
)


def _fail(code: str, pointer: str = "/") -> Never:
    raise SpotSourceMappingValidationError(code, pointer)


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _carrier(value: Carrier) -> Row:
    return {
        "raw_path": value.raw_path,
        "raw_sha256": value.raw_sha256,
        "byte_offset": value.byte_offset,
        "byte_length": value.byte_length,
        "line_number": value.line_number,
        "line_sha256": value.line_sha256,
    }


def _parent(value: ParentDisposition) -> Row:
    return {
        "file": "dispositions.jsonl",
        "record_ordinal": value.ordinal,
        "record_sha256": value.line_sha256,
    }


def _source(value: SourceEvent) -> Row:
    return {
        "source_event_ordinal": value.ordinal,
        "row_index": value.origin.row_index,
        "event_sha256": value.line_sha256,
    }


def _fraction(value: ExactRational) -> Fraction:
    return Fraction(value.numerator, value.denominator)


def _rational(value: Fraction) -> Row:
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def _fits(value: Fraction) -> bool:
    return max(abs(value.numerator).bit_length(), value.denominator.bit_length()) <= 256


@dataclass(slots=True)
class _Group:
    carrier: Carrier
    line: ParentDisposition
    rows: list[ParentDisposition] = field(default_factory=list)
    events: list[SourceEvent] = field(default_factory=list)


def _groups(packet: ParsedSyntheticSpotSource) -> list[_Group]:
    """Establish the complete source topology before emitting any artifacts."""
    groups: list[_Group] = []
    indexed: dict[Carrier, int] = {}
    raw_hash: str | None = None
    previous: Carrier | None = None
    for ordinal, parent in enumerate(packet.parents):
        if parent.ordinal != ordinal:
            _fail("PARENT_ORDER", "/parent_dispositions_jsonl")
        carrier = parent.origin.carrier
        if raw_hash is not None and carrier.raw_sha256 != raw_hash:
            _fail("ORIGIN_CONFLICT", "/origin")
        raw_hash = carrier.raw_sha256
        if parent.kind == "line":
            if carrier in indexed or (
                previous is not None
                and (
                    carrier.line_number <= previous.line_number
                    or carrier.byte_offset < previous.byte_offset + previous.byte_length
                )
            ):
                _fail("ORIGIN_CONFLICT", "/origin")
            if len(groups) >= 256:
                _fail("SOURCE_RECORD_LIMIT", "/parent_dispositions_jsonl")
            indexed[carrier] = len(groups)
            groups.append(_Group(carrier, parent))
            previous = carrier
        else:
            if (
                not groups
                or carrier != groups[-1].carrier
                or parent.origin.row_index != len(groups[-1].rows)
            ):
                _fail("PARENT_ORDER", "/origin/row_index")
            groups[-1].rows.append(parent)
    last_group = -1
    last_row = -1
    for ordinal, event in enumerate(packet.events):
        if event.ordinal != ordinal or event.origin.carrier not in indexed:
            _fail("ROW_JOIN_MISMATCH", "/origin")
        position = indexed[event.origin.carrier]
        group = groups[position]
        row = event.origin.row_index
        if row is None or position < last_group or (position == last_group and row <= last_row):
            _fail("SOURCE_ORDER", "/origin/row_index")
        if position != last_group:
            last_row = -1
        if group.events and (event.kind, event.action) != (
            group.events[0].kind,
            group.events[0].action,
        ):
            _fail("SOURCE_RELATION", "/kind")
        if (
            row >= len(group.rows)
            or group.rows[row].status != "applied"
            or group.line.status != "parsed"
        ):
            _fail("ROW_JOIN_MISMATCH", "/origin/row_index")
        if event.priced is not None:
            priced = event.priced
            if (
                _fraction(priced.quantity_btc) != Fraction(priced.native_size, 100_000_000)
                or _fraction(priced.order_lot_ratio) != Fraction(priced.native_size, 10_000)
                or priced.order_grid_integral != (priced.order_lot_ratio.denominator == 1)
            ):
                _fail("SOURCE_RELATION", "/quantity_btc")
        if event.trade is not None and (
            event.trade.new_trade != (event.action == "insert")
            or (event.trade.conflicting_trade_id and not event.trade.duplicate_trade_id)
        ):
            _fail("SOURCE_RELATION", "/new_trade")
        group.events.append(event)
        last_group, last_row = position, row
    for group in groups:
        applied = [row.origin.row_index for row in group.rows if row.status == "applied"]
        if applied != [event.origin.row_index for event in group.events]:
            _fail("ROW_JOIN_MISMATCH", "/status")
    return groups


def _time_check(value: UtcTime | None, issues: set[str], *, published: bool = True) -> None:
    if value is None:
        return
    try:
        exact_utc_ns(value, published_ns_required=published)
    except ProductRepresentationError as error:
        if error.code not in _PRIORITY:
            _fail("SOURCE_RELATION")
        issues.add(error.code)


def _rejection(group: _Group) -> str | None:
    issues: set[str] = set()
    receives = {(event.receive.lexeme, event.receive.ns) for event in group.events}
    if len(receives) > 1:
        issues.add("CARRIER_RECEIVE_TIME_MISMATCH")
    for event in group.events:
        _time_check(event.receive, issues)
        native = event.native_times
        for value in (native.timestamp, native.transact_time, native.primary):
            _time_check(value, issues)
        selected = (
            ("timestamp", native.timestamp)
            if native.timestamp is not None and native.timestamp.lexeme is not None
            else (
                ("transactTime", native.transact_time)
                if native.transact_time is not None and native.transact_time.lexeme is not None
                else (None, None)
            )
        )
        if native.primary_field != selected[0] or native.primary != selected[1]:
            issues.add("PRIMARY_TIME_MISMATCH")
        if event.priced is not None:
            price, quantity = _fraction(event.priced.price), _fraction(event.priced.quantity_btc)
            if not _fits(price) or not _fits(quantity):
                issues.add("PRODUCT_RATIONAL_LIMIT")
            if event.kind == "trade":
                if price <= 0:
                    issues.add("NONPOSITIVE_TRADE_PRICE")
                if quantity <= 0:
                    issues.add("NONPOSITIVE_TRADE_QUANTITY")
        fields = {value.name: value for value in event.observed_fields}
        for source_name, _target, divisor in _RULES:
            observed_rule = fields.get(source_name)
            if (
                observed_rule is not None
                and isinstance(observed_rule.value, ExactRational)
                and not _fits(_fraction(observed_rule.value) / divisor)
            ):
                issues.add("PRODUCT_RATIONAL_LIMIT")
        observed_timestamp = fields.get("timestamp")
        if observed_timestamp is not None and isinstance(observed_timestamp.value, UtcTime):
            _time_check(observed_timestamp.value, issues, published=False)
    return next((reason for reason in _PRIORITY if reason in issues), None)


def _native_row(event: SourceEvent) -> Row:
    native = event.native_times
    return {
        "row_index": event.origin.row_index,
        "timestamp_lexeme": native.timestamp.lexeme if native.timestamp else None,
        "timestamp_ns": native.timestamp.ns if native.timestamp else None,
        "transact_time_lexeme": native.transact_time.lexeme if native.transact_time else None,
        "transact_time_ns": native.transact_time.ns if native.transact_time else None,
        "primary_field": native.primary_field,
        "primary_ns": native.primary.ns if native.primary else None,
    }


def _record(
    packet: ParsedSyntheticSpotSource,
    group: _Group,
    events: list[SourceEvent],
    payload: Row,
    ordinal: int,
) -> Row:
    timed = bool(events)
    receive = events[0].receive if events else None
    refs = [_parent(group.line)] + (
        [_parent(group.rows[cast("int", e.origin.row_index)]) for e in events]
        if events
        else [_parent(row) for row in group.rows]
    )
    row: Row = {
        "format_id": "tickwitness.synthetic-spot-observation.v1",
        "schema_version": 1,
        "contract_sha256": CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "source_role": "ORIGINAL_SYNTHETIC",
        "case_id": packet.case_id,
        "instrument": {
            "exchange": "bitmex",
            "market": "spot",
            "symbol": "XBT_USDT",
            "base": "BTC",
            "quote": "USDT",
        },
        "kind": payload["variant"],
        "source_group": _carrier(group.carrier),
        "source_rows": [_source(event) for event in events],
        "parent_disposition_refs": refs,
        "clocks": {
            "policy_id": "spot.vendor-receive-order-uncalibrated.v1",
            "receive_utc_ns": receive.ns if receive else None,
            "receive_utc_lexeme": receive.lexeme if receive else None,
            "receive_time_state": "RECORDED_VENDOR_PROXY" if timed else "UNKNOWN",
            "receive_monotonic_ns": None,
            "native_rows": [_native_row(event) for event in events],
            "clock_offset_ns": None,
            "clock_accuracy": "UNKNOWN",
        },
        "sequence": {
            "native_sequence": None,
            "native_sequence_state": "UNKNOWN",
            "derived_ordinal": ordinal,
            "ordinal_namespace": "local_derivation_ordinal",
            "capture_completeness": "UNKNOWN",
        },
        "knowledge": {
            "policy_id": "spot.historical-vendor-availability-proxy.v1",
            "role": "development_exposed",
            "known_at_vendor_utc_ns": receive.ns if receive else None,
            "availability_state": "RECORDED_VENDOR_PROXY" if timed else "UNKNOWN",
            "actual_platform_historical_available_ns": None,
            "rule_authority": "OBSERVED_ONLY"
            if payload["variant"] == "instrument_rule"
            else "NOT_APPLICABLE",
            "rule_asof_coverage": "UNKNOWN",
        },
        "payload": payload,
    }
    row["observation_id"] = _sha(
        b"tickwitness.synthetic-spot-observation-id.v1\n" + _canonical(row)
    )
    return row


def _book(events: list[SourceEvent]) -> Row:
    levels: list[Row] = []
    for event in events:
        priced = event.priced
        if priced is None:
            _fail("SOURCE_RELATION", "/kind")
        levels.append(
            {
                "source_row_index": event.origin.row_index,
                "level_id": priced.native_id,
                "side": priced.side,
                "price": _rational(_fraction(priced.price)),
                "price_state": "RECORDED_OR_SOURCE_RESOLVED",
                "quantity_btc": _rational(_fraction(priced.quantity_btc)),
                "quantity_state": "RECORDED_OR_SOURCE_RESOLVED",
            }
        )
    return {
        "variant": "book_batch",
        "action": events[0].action,
        "target_symbol": "XBT_USDT",
        "completeness": "COMPLETE_CARRIER",
        "rows": levels,
    }


def _single(event: SourceEvent, case_id: str, carrier_ordinal: int) -> Row:
    if event.kind == "trade":
        priced, trade = event.priced, event.trade
        if priced is None or trade is None:
            _fail("SOURCE_RELATION", "/kind")
        insert = event.action == "insert"
        return {
            "variant": "new_trade" if insert else "historical_trade_seed",
            "source_row_index": event.origin.row_index,
            "side": priced.side,
            "price": _rational(_fraction(priced.price)),
            "quantity_btc": _rational(_fraction(priced.quantity_btc)),
            "trade_id": trade.trade_id,
            "trade_id_scope": f"{case_id}/{carrier_ordinal}/{event.origin.row_index}",
            "trade_role": "INSERT" if insert else "PARTIAL_SEED",
        }
    fields = {value.name: value for value in event.observed_fields}
    rules: list[Row] = []
    for source_name, target, divisor in _RULES:
        field_value = fields.get(source_name)
        if field_value is None:
            continue
        value = field_value.value
        if value is not None and not isinstance(value, ExactRational):
            _fail("SOURCE_RELATION", "/observed_fields")
        rules.append(
            {
                "name": target,
                "value": _rational(_fraction(value) / divisor) if value is not None else None,
                "knowledge": "OBSERVED_ONLY" if value is not None else "UNKNOWN",
                "effective_at_ns": None,
                "effective_coverage": "UNKNOWN",
                "evidence_refs": [_source(event)],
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


def _control(group: _Group) -> Row | None:
    names = sorted({name for row in [group.line, *group.rows] for name in row.uninterpreted_fields})
    if not (
        group.line.status in {"control", "unsupported", "rejected"}
        or (group.line.status == "parsed" and not group.events)
        or names
        or any(row.status != "applied" for row in group.rows)
    ):
        return None
    return {
        "variant": "source_control",
        "parent_status": group.line.status,
        "scope": "UNKNOWN",
        "recorded_table": None,
        "recorded_action": None,
        "uninterpreted_field_names": names,
        "native_payload_state": "NOT_RECORDED",
        "state_effect": "UNKNOWN",
    }


def _crosswalk(
    packet: ParsedSyntheticSpotSource,
    event: SourceEvent,
    target: Row | None,
    payload_row: int | None,
    reason: str | None,
) -> Row:
    classes = {
        "book": "MAPPED_BOOK_BATCH",
        "trade": "MAPPED_NEW_TRADE"
        if event.action == "insert"
        else "RETAINED_HISTORICAL_TRADE_SEED",
        "instrument": "RETAINED_INSTRUMENT_RULE",
        "instrument_delete": "RETAINED_INSTRUMENT_RULE",
    }
    observed: object = None
    if event.kind == "instrument":
        observed = {"symbol": "XBT_USDT"}
        cast("Row", observed).update({value.name: value.lexeme for value in event.observed_fields})
    return {
        "format_id": "tickwitness.synthetic-spot-source-crosswalk.v1",
        "schema_version": 1,
        "contract_sha256": CONTRACT_SHA256,
        "case_id": packet.case_id,
        "source_event_ordinal": event.ordinal,
        "event_sha256": event.line_sha256,
        "source_group": _carrier(event.origin.carrier),
        "row_index": event.origin.row_index,
        "class": "REJECTED_WITH_REASON" if reason else classes[event.kind],
        "observation_id": target["observation_id"] if target else None,
        "payload_row_index": payload_row,
        "rejection_reason": reason,
        "source_flags": {
            "duplicate_trade_id": event.trade.duplicate_trade_id,
            "conflicting_trade_id": event.trade.conflicting_trade_id,
        }
        if event.trade
        else None,
        "source_lexemes": {
            "price_lexeme": event.priced.price_lexeme if event.priced else None,
            "observed_fields": observed,
        },
    }


def _gates() -> Row:
    return {
        "SourceAuthenticity": "NOT_EVALUATED",
        "raw_source_integrity": "NOT_REVERIFIED",
        "actual_product_observation": "NOT_QUALIFIED",
        "synthetic_mapping": "DERIVATION_ONLY",
        "state_reconstruction": "NOT_PERFORMED",
        "PIT_cutoff_or_historical_availability": "NOT_EVALUATED",
        "unrecorded_control_values_scope_time": "UNKNOWN",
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
        "external_human": "PENDING",
        "independent_security": "NOT_PERFORMED",
        "release": "ALPHA/HOLD",
        "CURRENT": 132,
        "original_budget_reset": False,
    }


@dataclass(frozen=True, slots=True, init=False)
class SyntheticSpotDerivation:
    """Immutable bytes produced by the bounded mapper, never a trusted report input."""

    _request_sha256: str
    _observations: bytes
    _crosswalk: bytes
    _manifest: bytes

    def __init__(self) -> None:
        _fail("INVALID_REQUEST")

    @property
    def request_sha256(self) -> str:
        return self._request_sha256

    @property
    def observations_bytes(self) -> bytes:
        return self._observations

    @property
    def crosswalk_bytes(self) -> bytes:
        return self._crosswalk

    @property
    def manifest_bytes(self) -> bytes:
        return self._manifest

    @property
    def manifest_document(self) -> Row:
        return cast("Row", json.loads(self._manifest))


def map_synthetic_spot_transcript(request: bytes) -> SyntheticSpotDerivation:
    """Derive all artifacts or refuse the source; no partial source is published."""
    packet = parse_synthetic_source_mapping(request)
    groups = _groups(packet)
    observations: list[Row] = []
    crosses: dict[int, Row] = {}
    inventory: list[Row] = []
    samples: list[Row] = []
    rejected_groups = rejected_atoms = segment = 0
    for carrier_ordinal, group in enumerate(groups):
        reason = _rejection(group)
        emitted: list[Row] = []
        if reason is not None:
            rejected_groups += 1
            rejected_atoms += len(group.events)
            if len(samples) < 32:
                samples.append({"carrier_ordinal": carrier_ordinal, "code": reason})
            for event in group.events:
                crosses[event.ordinal] = _crosswalk(packet, event, None, None, reason)
        elif group.events:
            if group.events[0].kind == "book":
                record = _record(
                    packet, group, group.events, _book(group.events), len(observations)
                )
                observations.append(record)
                emitted.append(record)
                for index, event in enumerate(group.events):
                    crosses[event.ordinal] = _crosswalk(packet, event, record, index, None)
            else:
                for event in group.events:
                    record = _record(
                        packet,
                        group,
                        [event],
                        _single(event, packet.case_id, carrier_ordinal),
                        len(observations),
                    )
                    observations.append(record)
                    emitted.append(record)
                    crosses[event.ordinal] = _crosswalk(packet, event, record, 0, None)
        control = _control(group)
        if control is not None:
            record = _record(packet, group, [], control, len(observations))
            observations.append(record)
            emitted.append(record)
        if group.line.status == "disconnect":
            segment += 1
            payload: Row = {
                "variant": "segment_boundary",
                "reason": "DISCONNECT",
                "scope": "BOOK_AND_INSTRUMENT",
                "boundary_time_state": "UNKNOWN",
                "state_effect": "INVALIDATE",
                "observed_from": "PARENT_DISPOSITION",
                "new_segment_ordinal": segment,
                "requires_actual_partial": True,
            }
            record = _record(packet, group, [], payload, len(observations))
            observations.append(record)
            emitted.append(record)
        inventory.append(
            {
                "carrier": _carrier(group.carrier),
                "parent_line": _parent(group.line),
                "parent_rows": [_parent(row) for row in group.rows],
                "source_event_ordinals": [event.ordinal for event in group.events],
                "mapped_observation_ids": [row["observation_id"] for row in emitted],
                "rejected": reason is not None,
                "rejection_reason": reason,
            }
        )
    crosswalk = [crosses[index] for index in range(len(packet.events))]
    observation_bytes = b"".join(_canonical(row) + b"\n" for row in observations)
    crosswalk_bytes = b"".join(_canonical(row) + b"\n" for row in crosswalk)
    rows = [row for row in packet.parents if row.kind == "row"]
    accounting: Row = {
        "source_events": len(packet.events),
        "mapped_events": len(packet.events) - rejected_atoms,
        "rejected_events": rejected_atoms,
        "crosswalk_records": len(crosswalk),
        "observations": len(observations),
        "parent_dispositions": len(packet.parents),
        "parent_lines": len(groups),
        "parent_rows": len(rows),
        "applied_rows": sum(row.status == "applied" for row in rows),
        "filtered_rows": sum(row.status == "filtered_symbol" for row in rows),
        "unsupported_rows": sum(row.status == "unsupported" for row in rows),
        "atomic_not_applied_rows": sum(row.status == "not_applied_atomic_message" for row in rows),
        "other_reason_rows": sum(
            row.status
            not in {"applied", "filtered_symbol", "unsupported", "not_applied_atomic_message"}
            for row in rows
        ),
    }
    accounting.update({kind: sum(row["kind"] == kind for row in observations) for kind in _KINDS})
    manifest: Row = {
        "format_id": "tickwitness.synthetic-spot-observation-manifest.v1",
        "schema_version": 1,
        "contract_sha256": CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "source_role": "ORIGINAL_SYNTHETIC",
        "case_id": packet.case_id,
        "request_sha256": packet.request_sha256,
        "inputs": {
            "source_events": {
                "bytes": len(packet.source_events_bytes),
                "sha256": _sha(packet.source_events_bytes),
                "records": len(packet.events),
            },
            "parent_dispositions": {
                "bytes": len(packet.dispositions_bytes),
                "sha256": _sha(packet.dispositions_bytes),
                "records": len(packet.parents),
            },
        },
        "outputs": {
            "observations": {
                "bytes": len(observation_bytes),
                "sha256": _sha(observation_bytes),
                "records": len(observations),
            },
            "crosswalk": {
                "bytes": len(crosswalk_bytes),
                "sha256": _sha(crosswalk_bytes),
                "records": len(crosswalk),
            },
        },
        "accounting": accounting,
        "carrier_inventory": inventory,
        "rejections": {
            "carriers": rejected_groups,
            "source_events": rejected_atoms,
            "samples": samples,
            "truncated": rejected_groups > len(samples),
        },
        "outcome": "COMPLETE_ACCOUNTED_WITH_REJECTIONS" if rejected_atoms else "FULL_MAPPED",
        "gates": _gates(),
    }
    manifest_bytes = _canonical(manifest) + b"\n"
    if len(observation_bytes) + len(crosswalk_bytes) + len(manifest_bytes) > _MAX_ARTIFACT_BYTES:
        _fail("OUTPUT_LIMIT")
    result = object.__new__(SyntheticSpotDerivation)
    object.__setattr__(result, "_request_sha256", packet.request_sha256)
    object.__setattr__(result, "_observations", observation_bytes)
    object.__setattr__(result, "_crosswalk", crosswalk_bytes)
    object.__setattr__(result, "_manifest", manifest_bytes)
    return result
