"""Independently verify synthetic artifact bytes against original request bytes.

This module deliberately does not import or invoke the mapper.
"""

import hashlib
import json
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Never, cast

from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    CONTRACT_SHA256,
    PRODUCT_SPOT_CONTRACT_SHA256,
    Carrier,
    ExactRational,
    ParentDisposition,
    ParsedSyntheticSpotSource,
    ProductRepresentationError,
    SourceEvent,
    SpotSourceMappingValidationError,
    UtcTime,
    _depth,
    exact_utc_ns,
    parse_synthetic_source_mapping,
)

type Row = dict[str, object]

_REASONS = (
    "INVALID_UTC_CALENDAR",
    "UTC_NS_MISMATCH",
    "UTC_OUT_OF_RANGE",
    "CARRIER_RECEIVE_TIME_MISMATCH",
    "PRIMARY_TIME_MISMATCH",
    "PRODUCT_RATIONAL_LIMIT",
    "NONPOSITIVE_TRADE_PRICE",
    "NONPOSITIVE_TRADE_QUANTITY",
)
_VARIANTS = (
    "book_batch",
    "new_trade",
    "historical_trade_seed",
    "instrument_rule",
    "source_control",
    "segment_boundary",
)
_RULE_NAMES = {
    "tickSize": "price_tick_USDT_per_BTC",
    "lotSize": "order_lot_BTC",
    "minOrderQty": "order_minimum_BTC",
    "underlyingToPositionMultiplier": "source_underlying_to_position_multiplier",
    "minNotional": "min_notional_USDT",
}


def _reject() -> Never:
    raise SpotSourceMappingValidationError("INVALID_BUNDLE", "/")


def _check(value: bool) -> None:
    if not value:
        _reject()


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _same(left: object, right: object) -> None:
    # Canonical comparisons preserve type differences such as False versus integer0.
    _check(_canonical(left) == _canonical(right))


def _unique(pairs: list[tuple[str, object]]) -> Row:
    result: Row = {}
    for key, value in pairs:
        if key in result:
            _reject()
        result[key] = value
    return result


def _no_number(_value: str) -> Never:
    _reject()


def _int(value: str) -> int:
    if len(value) > 21:
        _reject()
    return int(value)


def _document(raw: bytes) -> Row:
    try:
        text = raw.decode("utf-8")
        if text.startswith("\ufeff"):
            _reject()
        _depth(text)
        value: object = json.loads(
            text,
            object_pairs_hook=_unique,
            parse_int=_int,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeError, ValueError, RecursionError) as error:
        raise SpotSourceMappingValidationError("INVALID_BUNDLE", "/") from error
    if type(value) is not dict:
        _reject()
    stack: list[tuple[object, int]] = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if depth > 16:
            _reject()
        if type(item) is dict:
            stack.extend((v, depth + 1) for v in cast("Row", item).values())
        elif type(item) is list:
            stack.extend((v, depth + 1) for v in cast("list[object]", item))
    return cast("Row", value)


def _lines(raw: bytes, limit: int) -> list[Row]:
    if not raw:
        return []
    _check(raw.endswith(b"\n") and b"\r" not in raw)
    parts = raw.split(b"\n")[:-1]
    _check(len(parts) <= limit and all(parts))
    rows = [_document(line) for line in parts]
    for line, row in zip(parts, rows, strict=True):
        _check(_canonical(row) == line)
    return rows


def _origin(carrier: Carrier) -> Row:
    return {
        "raw_path": carrier.raw_path,
        "raw_sha256": carrier.raw_sha256,
        "byte_offset": carrier.byte_offset,
        "byte_length": carrier.byte_length,
        "line_number": carrier.line_number,
        "line_sha256": carrier.line_sha256,
    }


def _parent_ref(row: ParentDisposition) -> Row:
    return {
        "file": "dispositions.jsonl",
        "record_ordinal": row.ordinal,
        "record_sha256": row.line_sha256,
    }


def _event_ref(event: SourceEvent) -> Row:
    return {
        "source_event_ordinal": event.ordinal,
        "row_index": event.origin.row_index,
        "event_sha256": event.line_sha256,
    }


def _ratio(value: ExactRational, divisor: int = 1) -> Fraction:
    return Fraction(value.numerator, value.denominator * divisor)


def _wire(value: Fraction) -> Row:
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


@dataclass(slots=True)
class _CarrierEvidence:
    parent: ParentDisposition
    rows: list[ParentDisposition] = field(default_factory=list)
    atoms: list[SourceEvent] = field(default_factory=list)


def _source_partition(packet: ParsedSyntheticSpotSource) -> list[_CarrierEvidence]:
    """Check the row matrices independently, before trusting bundle references."""
    evidence: list[_CarrierEvidence] = []
    locations: dict[Carrier, int] = {}
    for ordinal, row in enumerate(packet.parents):
        _check(row.ordinal == ordinal)
        carrier = row.origin.carrier
        if row.kind == "line":
            _check(carrier not in locations)
            if evidence:
                previous = evidence[-1].parent.origin.carrier
                _check(
                    carrier.raw_sha256 == previous.raw_sha256
                    and carrier.line_number > previous.line_number
                    and carrier.byte_offset >= previous.byte_offset + previous.byte_length
                )
            locations[carrier] = len(evidence)
            evidence.append(_CarrierEvidence(row))
            _check(len(evidence) <= 256)
        else:
            _check(bool(evidence))
            current = evidence[-1]
            _check(
                carrier == current.parent.origin.carrier
                and row.origin.row_index == len(current.rows)
            )
            current.rows.append(row)
    consumed: set[tuple[int, int]] = set()
    prior_position = -1
    prior_row = -1
    for ordinal, atom in enumerate(packet.events):
        _check(atom.ordinal == ordinal and atom.origin.carrier in locations)
        position = locations[atom.origin.carrier]
        index = atom.origin.row_index
        _check(index is not None)
        index = cast("int", index)
        _check(position >= prior_position and (position != prior_position or index > prior_row))
        current = evidence[position]
        _check(
            index < len(current.rows)
            and current.rows[index].status == "applied"
            and current.parent.status == "parsed"
            and (position, index) not in consumed
        )
        if current.atoms:
            _check((atom.kind, atom.action) == (current.atoms[0].kind, current.atoms[0].action))
        consumed.add((position, index))
        current.atoms.append(atom)
        prior_position, prior_row = position, index
        priced = atom.priced
        if priced is not None:
            _check(
                _ratio(priced.quantity_btc) == Fraction(priced.native_size, 100_000_000)
                and _ratio(priced.order_lot_ratio) == Fraction(priced.native_size, 10_000)
                and priced.order_grid_integral == (priced.order_lot_ratio.denominator == 1)
            )
        if atom.trade is not None:
            _check(
                atom.trade.new_trade == (atom.action == "insert")
                and (not atom.trade.conflicting_trade_id or atom.trade.duplicate_trade_id)
            )
    expected = {
        (position, index)
        for position, group in enumerate(evidence)
        for index, row in enumerate(group.rows)
        if row.status == "applied"
    }
    _check(consumed == expected)
    return evidence


def _time_issues(value: UtcTime | None, *, published: bool = True) -> set[str]:
    if value is None:
        return set()
    try:
        exact_utc_ns(value, published_ns_required=published)
    except ProductRepresentationError as error:
        _check(error.code in _REASONS)
        return {error.code}
    return set()


def _expected_rejection(group: _CarrierEvidence) -> str | None:
    problems: set[str] = set()
    received = {(atom.receive.lexeme, atom.receive.ns) for atom in group.atoms}
    if len(received) > 1:
        problems.add("CARRIER_RECEIVE_TIME_MISMATCH")
    for atom in group.atoms:
        times = atom.native_times
        for time in (atom.receive, times.timestamp, times.transact_time, times.primary):
            problems.update(_time_issues(time))
        selected_field: str | None = None
        selected: UtcTime | None = None
        for field_name, value in (
            ("timestamp", times.timestamp),
            ("transactTime", times.transact_time),
        ):
            if value is not None and value.lexeme is not None:
                selected_field, selected = field_name, value
                break
        if times.primary_field != selected_field or times.primary != selected:
            problems.add("PRIMARY_TIME_MISMATCH")
        values: list[Fraction] = []
        if atom.priced is not None:
            price, quantity = _ratio(atom.priced.price), _ratio(atom.priced.quantity_btc)
            values.extend((price, quantity))
            if atom.kind == "trade":
                if price <= 0:
                    problems.add("NONPOSITIVE_TRADE_PRICE")
                if quantity <= 0:
                    problems.add("NONPOSITIVE_TRADE_QUANTITY")
        for observed in atom.observed_fields:
            if isinstance(observed.value, UtcTime):
                problems.update(_time_issues(observed.value, published=False))
            elif isinstance(observed.value, ExactRational) and observed.name in _RULE_NAMES:
                values.append(
                    _ratio(
                        observed.value,
                        100_000_000 if observed.name in {"lotSize", "minOrderQty"} else 1,
                    )
                )
        if any(
            abs(v.numerator).bit_length() > 256 or v.denominator.bit_length() > 256 for v in values
        ):
            problems.add("PRODUCT_RATIONAL_LIMIT")
    return next((code for code in _REASONS if code in problems), None)


def _expected_native(atom: SourceEvent) -> Row:
    times = atom.native_times
    return {
        "row_index": atom.origin.row_index,
        "timestamp_lexeme": times.timestamp.lexeme if times.timestamp else None,
        "timestamp_ns": times.timestamp.ns if times.timestamp else None,
        "transact_time_lexeme": times.transact_time.lexeme if times.transact_time else None,
        "transact_time_ns": times.transact_time.ns if times.transact_time else None,
        "primary_field": times.primary_field,
        "primary_ns": times.primary.ns if times.primary else None,
    }


def _check_envelope(
    row: Row,
    packet: ParsedSyntheticSpotSource,
    group: _CarrierEvidence,
    atoms: list[SourceEvent],
    expected_payload: Row,
    ordinal: int,
) -> str:
    receive = atoms[0].receive if atoms else None
    refs = [_parent_ref(group.parent)]
    refs.extend(_parent_ref(group.rows[cast("int", atom.origin.row_index)]) for atom in atoms)
    if not atoms:
        refs.extend(_parent_ref(parent) for parent in group.rows)
    expected: Row = {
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
        "kind": expected_payload["variant"],
        "source_group": _origin(group.parent.origin.carrier),
        "source_rows": [_event_ref(atom) for atom in atoms],
        "parent_disposition_refs": refs,
        "clocks": {
            "policy_id": "spot.vendor-receive-order-uncalibrated.v1",
            "receive_utc_ns": receive.ns if receive else None,
            "receive_utc_lexeme": receive.lexeme if receive else None,
            "receive_time_state": "RECORDED_VENDOR_PROXY" if receive else "UNKNOWN",
            "receive_monotonic_ns": None,
            "native_rows": [_expected_native(atom) for atom in atoms],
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
            "availability_state": "RECORDED_VENDOR_PROXY" if receive else "UNKNOWN",
            "actual_platform_historical_available_ns": None,
            "rule_authority": "OBSERVED_ONLY"
            if expected_payload["variant"] == "instrument_rule"
            else "NOT_APPLICABLE",
            "rule_asof_coverage": "UNKNOWN",
        },
        "payload": expected_payload,
    }
    identity = _sha(b"tickwitness.synthetic-spot-observation-id.v1\n" + _canonical(expected))
    expected["observation_id"] = identity
    _same(row, expected)
    return identity


def _source_payload(atoms: list[SourceEvent], case: str, carrier_ordinal: int) -> Row:
    first = atoms[0]
    if first.kind == "book":
        levels: list[Row] = []
        for atom in atoms:
            _check(atom.priced is not None)
            priced = atom.priced
            if priced is None:
                _reject()
            levels.append(
                {
                    "source_row_index": atom.origin.row_index,
                    "level_id": priced.native_id,
                    "side": priced.side,
                    "price": _wire(_ratio(priced.price)),
                    "price_state": "RECORDED_OR_SOURCE_RESOLVED",
                    "quantity_btc": _wire(_ratio(priced.quantity_btc)),
                    "quantity_state": "RECORDED_OR_SOURCE_RESOLVED",
                }
            )
        return {
            "variant": "book_batch",
            "action": first.action,
            "target_symbol": "XBT_USDT",
            "completeness": "COMPLETE_CARRIER",
            "rows": levels,
        }
    if first.kind == "trade":
        priced, trade = first.priced, first.trade
        if priced is None or trade is None:
            _reject()
        return {
            "variant": "new_trade" if first.action == "insert" else "historical_trade_seed",
            "source_row_index": first.origin.row_index,
            "side": priced.side,
            "price": _wire(_ratio(priced.price)),
            "quantity_btc": _wire(_ratio(priced.quantity_btc)),
            "trade_id": trade.trade_id,
            "trade_id_scope": f"{case}/{carrier_ordinal}/{first.origin.row_index}",
            "trade_role": "INSERT" if first.action == "insert" else "PARTIAL_SEED",
        }
    rules: list[Row] = []
    fields = {observed.name: observed for observed in first.observed_fields}
    for name, target in _RULE_NAMES.items():
        observed = fields.get(name)
        if observed is None:
            continue
        value = observed.value
        _check(value is None or isinstance(value, ExactRational))
        rules.append(
            {
                "name": target,
                "value": _wire(
                    _ratio(value, 100_000_000 if name in {"lotSize", "minOrderQty"} else 1)
                )
                if isinstance(value, ExactRational)
                else None,
                "knowledge": "OBSERVED_ONLY" if value is not None else "UNKNOWN",
                "effective_at_ns": None,
                "effective_coverage": "UNKNOWN",
                "evidence_refs": [_event_ref(first)],
            }
        )
    return {
        "variant": "instrument_rule",
        "source_row_index": first.origin.row_index,
        "source_action": first.action,
        "action_state": "RECORDED",
        "rules": rules,
        "current_scope_validity": "UNKNOWN",
        "asof_qualification": "UNKNOWN",
    }


def _fixed_gates() -> Row:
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
class SyntheticSpotBundle:
    """Independent verification result; callers cannot inject trusted report bytes."""

    _request_sha256: str
    _observations: bytes
    _crosswalk: bytes
    _manifest: bytes

    def __init__(self) -> None:
        _reject()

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


def verify_synthetic_spot_bundle(
    request: bytes, observations: bytes, crosswalk: bytes, manifest: bytes
) -> SyntheticSpotBundle:
    """Verify source correspondence, not merely hashes around caller-controlled rows."""
    packet = parse_synthetic_source_mapping(request)
    if (
        type(observations) is not bytes
        or type(crosswalk) is not bytes
        or type(manifest) is not bytes
        or len(observations) + len(crosswalk) + len(manifest) > 1_048_576
    ):
        _reject()
    output = _lines(observations, 1024)
    links = _lines(crosswalk, 256)
    claimed = _document(manifest)
    _check(manifest == _canonical(claimed) + b"\n")
    groups = _source_partition(packet)
    _check(len(links) == len(packet.events))
    assignments: dict[int, tuple[str | None, int | None, str | None]] = {}
    carrier_inventory: list[Row] = []
    rejected_carriers = rejected_events = cursor = segment = 0
    samples: list[Row] = []
    for carrier_ordinal, group in enumerate(groups):
        code = _expected_rejection(group)
        identities: list[str] = []
        if code is not None:
            rejected_carriers += 1
            rejected_events += len(group.atoms)
            if len(samples) < 32:
                samples.append({"carrier_ordinal": carrier_ordinal, "code": code})
            for atom in group.atoms:
                assignments[atom.ordinal] = (None, None, code)
        elif group.atoms:
            batches = (
                [group.atoms] if group.atoms[0].kind == "book" else [[atom] for atom in group.atoms]
            )
            for atoms in batches:
                _check(cursor < len(output))
                identity = _check_envelope(
                    output[cursor],
                    packet,
                    group,
                    atoms,
                    _source_payload(atoms, packet.case_id, carrier_ordinal),
                    cursor,
                )
                identities.append(identity)
                cursor += 1
                for index, atom in enumerate(atoms):
                    assignments[atom.ordinal] = (identity, index, None)
        all_parents = [group.parent, *group.rows]
        names = sorted({name for parent in all_parents for name in parent.uninterpreted_fields})
        control = (
            group.parent.status in {"control", "unsupported", "rejected"}
            or (group.parent.status == "parsed" and not group.atoms)
            or bool(names)
            or any(parent.status != "applied" for parent in group.rows)
        )
        if control:
            _check(cursor < len(output))
            payload: Row = {
                "variant": "source_control",
                "parent_status": group.parent.status,
                "scope": "UNKNOWN",
                "recorded_table": None,
                "recorded_action": None,
                "uninterpreted_field_names": names,
                "native_payload_state": "NOT_RECORDED",
                "state_effect": "UNKNOWN",
            }
            identities.append(_check_envelope(output[cursor], packet, group, [], payload, cursor))
            cursor += 1
        if group.parent.status == "disconnect":
            segment += 1
            _check(cursor < len(output))
            boundary: Row = {
                "variant": "segment_boundary",
                "reason": "DISCONNECT",
                "scope": "BOOK_AND_INSTRUMENT",
                "boundary_time_state": "UNKNOWN",
                "state_effect": "INVALIDATE",
                "observed_from": "PARENT_DISPOSITION",
                "new_segment_ordinal": segment,
                "requires_actual_partial": True,
            }
            identities.append(_check_envelope(output[cursor], packet, group, [], boundary, cursor))
            cursor += 1
        carrier_inventory.append(
            {
                "carrier": _origin(group.parent.origin.carrier),
                "parent_line": _parent_ref(group.parent),
                "parent_rows": [_parent_ref(row) for row in group.rows],
                "source_event_ordinals": [atom.ordinal for atom in group.atoms],
                "mapped_observation_ids": identities,
                "rejected": code is not None,
                "rejection_reason": code,
            }
        )
    _check(cursor == len(output) and len(assignments) == len(packet.events))
    for atom, link in zip(packet.events, links, strict=True):
        linked_identity, linked_index, rejection_reason = assignments[atom.ordinal]
        observed: object = None
        if atom.kind == "instrument":
            observed = {
                "symbol": "XBT_USDT",
                **{field.name: field.lexeme for field in atom.observed_fields},
            }
        classification = {
            "book": "MAPPED_BOOK_BATCH",
            "instrument": "RETAINED_INSTRUMENT_RULE",
            "instrument_delete": "RETAINED_INSTRUMENT_RULE",
            "trade": "MAPPED_NEW_TRADE"
            if atom.action == "insert"
            else "RETAINED_HISTORICAL_TRADE_SEED",
        }[atom.kind]
        expected_link: Row = {
            "format_id": "tickwitness.synthetic-spot-source-crosswalk.v1",
            "schema_version": 1,
            "contract_sha256": CONTRACT_SHA256,
            "case_id": packet.case_id,
            "source_event_ordinal": atom.ordinal,
            "event_sha256": atom.line_sha256,
            "source_group": _origin(atom.origin.carrier),
            "row_index": atom.origin.row_index,
            "class": "REJECTED_WITH_REASON" if rejection_reason else classification,
            "observation_id": linked_identity,
            "payload_row_index": linked_index,
            "rejection_reason": rejection_reason,
            "source_flags": {
                "duplicate_trade_id": atom.trade.duplicate_trade_id,
                "conflicting_trade_id": atom.trade.conflicting_trade_id,
            }
            if atom.trade
            else None,
            "source_lexemes": {
                "price_lexeme": atom.priced.price_lexeme if atom.priced else None,
                "observed_fields": observed,
            },
        }
        _same(link, expected_link)
    parent_rows = [row for row in packet.parents if row.kind == "row"]
    counters: Row = {
        "source_events": len(packet.events),
        "mapped_events": len(packet.events) - rejected_events,
        "rejected_events": rejected_events,
        "crosswalk_records": len(links),
        "observations": len(output),
        "parent_dispositions": len(packet.parents),
        "parent_lines": len(groups),
        "parent_rows": len(parent_rows),
        "applied_rows": sum(row.status == "applied" for row in parent_rows),
        "filtered_rows": sum(row.status == "filtered_symbol" for row in parent_rows),
        "unsupported_rows": sum(row.status == "unsupported" for row in parent_rows),
        "atomic_not_applied_rows": sum(
            row.status == "not_applied_atomic_message" for row in parent_rows
        ),
        "other_reason_rows": sum(
            row.status
            not in {"applied", "filtered_symbol", "unsupported", "not_applied_atomic_message"}
            for row in parent_rows
        ),
    }
    counters.update(
        {variant: sum(row["kind"] == variant for row in output) for variant in _VARIANTS}
    )
    expected_manifest: Row = {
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
                "bytes": len(observations),
                "sha256": _sha(observations),
                "records": len(output),
            },
            "crosswalk": {
                "bytes": len(crosswalk),
                "sha256": _sha(crosswalk),
                "records": len(links),
            },
        },
        "accounting": counters,
        "carrier_inventory": carrier_inventory,
        "rejections": {
            "carriers": rejected_carriers,
            "source_events": rejected_events,
            "samples": samples,
            "truncated": rejected_carriers > len(samples),
        },
        "outcome": "COMPLETE_ACCOUNTED_WITH_REJECTIONS" if rejected_events else "FULL_MAPPED",
        "gates": _fixed_gates(),
    }
    _same(claimed, expected_manifest)
    bundle = object.__new__(SyntheticSpotBundle)
    object.__setattr__(bundle, "_request_sha256", packet.request_sha256)
    object.__setattr__(bundle, "_observations", observations)
    object.__setattr__(bundle, "_crosswalk", crosswalk)
    object.__setattr__(bundle, "_manifest", manifest)
    return bundle
