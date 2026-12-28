"""Fold verified synthetic carriers without authenticating real state or availability."""

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Never, cast

from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    ParsedSyntheticSpotSource,
    ProductRepresentationError,
    SpotSourceMappingValidationError,
    exact_utc_ns,
    parse_synthetic_source_mapping,
)
from tickwitness.domain.data_evidence.spot_source_mapping_verify import (
    verify_synthetic_spot_bundle,
)

type Row = dict[str, object]

CONTRACT_SHA256 = "4611ef6a8090dee8dc82bbf6d554b7aee55a1b5961863808d49b49515c027045"
MAPPING_CONTRACT_SHA256 = "3dc298dd5601d47bee21f48b2eb21e0a6d0240d0a44b34b23e8b00b1a36aeb31"
PRODUCT_SPOT_CONTRACT_SHA256 = "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61"
MAX_REQUEST_BYTES = 262_144
MAX_RESULT_BYTES = 1_048_576

__all__ = [
    "CONTRACT_SHA256",
    "MAPPING_CONTRACT_SHA256",
    "MAX_REQUEST_BYTES",
    "MAX_RESULT_BYTES",
    "PRODUCT_SPOT_CONTRACT_SHA256",
    "SpotPrefixQueryValidationError",
    "query_synthetic_spot_prefix",
    "validate_synthetic_spot_cutoffs",
]

_CODES = frozenset(
    {
        "INVALID_CUTOFF_TYPE",
        "UTC_RANGE",
        "INVALID_MAPPING_BUNDLE",
        "PREFIX_OUT_OF_RANGE",
        "CUTOFF_CONFLICT",
        "OUTPUT_LIMIT",
    }
)
_POINTERS = frozenset(
    {"/", "/carrier_prefix", "/utc_ceiling_ns", "/request", "/observations", "/core"}
)
_STICKY = (
    "REJECTED_CARRIER",
    "UNKNOWN_RECEIVE_TIME",
    "VENDOR_RECEIVE_REGRESSION",
    "OPAQUE_SOURCE_CONTROL",
    "UNTIMED_SEGMENT_BOUNDARY",
)
_ACCOUNTING = (
    "carriers_selected",
    "carriers_scanned",
    "observations_selected",
    "source_events_selected",
    "parent_dispositions_selected",
    "book_batches_selected",
    "book_batches_applied",
    "book_batches_soft_invalidated",
    "book_batches_waiting_for_partial",
    "book_batches_suppressed_sticky",
    "instrument_observations_selected",
    "instrument_observations_observed",
    "instrument_observations_suppressed_sticky",
    "nonstate_observations",
    "opaque_controls",
    "segment_boundaries",
    "rejected_carriers",
)


class SpotPrefixQueryValidationError(ValueError):
    """Fixed, bounded structural diagnostics without supplied values."""

    def __init__(self, code: str, field_pointer: str = "/") -> None:
        self.code = code if type(code) is str and code in _CODES else "INVALID_MAPPING_BUNDLE"
        self.field_pointer = (
            field_pointer if type(field_pointer) is str and field_pointer in _POINTERS else "/"
        )
        super().__init__(f"{self.code} at {self.field_pointer}")


def _fail(code: str, pointer: str = "/") -> Never:
    raise SpotPrefixQueryValidationError(code, pointer)


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def validate_synthetic_spot_cutoffs(*, carrier_prefix: int, utc_ceiling_ns: int) -> None:
    """Check only cutoff grammar; relative P bounds follow full bundle verification."""
    if type(carrier_prefix) is not int:
        _fail("INVALID_CUTOFF_TYPE", "/carrier_prefix")
    if type(utc_ceiling_ns) is not int:
        _fail("INVALID_CUTOFF_TYPE", "/utc_ceiling_ns")
    if not -(1 << 63) <= utc_ceiling_ns < (1 << 63):
        _fail("UTC_RANGE", "/utc_ceiling_ns")


def _gates() -> Row:
    return {
        "SourceAuthenticity": "NOT_EVALUATED",
        "synthetic_prefix_query": "BOUNDED_MODEL_ONLY",
        "vendor_receive_availability": "PROXY_ONLY",
        "actual_platform_historical_availability": "UNKNOWN",
        "actual_product_observation": "NOT_QUALIFIED",
        "actual_historical_PIT": "NOT_QUALIFIED",
        "market_validity": "NOT_QUALIFIED",
        "capture_completeness": "UNKNOWN",
        "native_continuous_sequence": "UNKNOWN",
        "clock_accuracy": "UNKNOWN",
        "rule_effective_asof": "UNKNOWN",
        "actual_source_processing": "NOT_PERFORMED",
        "unit_money_cash_native": "NOT_PERFORMED",
        "historical_execution": "NOT_EVALUABLE",
        "hypothetical_execution": "NOT_ADMITTED",
        "research_admission": "NOT_ADMITTED",
        "rights_requalification": "NOT_PERFORMED",
        "data_redistribution_grant": False,
        "model": "PAUSED",
        "M1": "DISABLED",
        "M2": "UNSUPPORTED",
        "external_human": "PENDING",
        "release": "ALPHA/HOLD/CURRENT132",
        "original_budget_reset": False,
        "DataReady": False,
        "product_spot_ready": False,
        "executable": False,
    }


@dataclass(slots=True)
class _State:
    status: str = "UNINITIALIZED"
    levels: dict[str, Row] = field(default_factory=dict)
    snapshot: str | None = None
    instrument: Row | None = None
    sticky: bool = False


def _levels(state: _State) -> list[Row] | None:
    if state.status != "READY":
        return None
    return [copy.deepcopy(state.levels[key]) for key in sorted(state.levels, key=int)]


def _tombstone(state: _State) -> bool | None:
    if state.instrument is None:
        return None
    return cast("Row", state.instrument["payload"])["source_action"] == "delete"


def _state_document(state: _State) -> Row:
    return {
        "book_status": state.status,
        "levels": _levels(state),
        "snapshot_observation_id": state.snapshot if state.status == "READY" else None,
        "last_instrument_observation": state.instrument,
        "observed_tombstone": _tombstone(state),
        "sticky": state.sticky,
    }


def _invalidate(state: _State, *, sticky: bool = False) -> None:
    state.status = "UNKNOWN" if sticky else "INVALIDATED"
    state.levels = {}
    state.snapshot = None
    if sticky:
        state.sticky = True
        state.instrument = None


def _book_error(state: _State, action: str, rows: list[Row]) -> str | None:
    identities = [cast("str", row["level_id"]) for row in rows]
    if len(set(identities)) != len(identities):
        return "DUPLICATE_LEVEL_ID"
    if action != "partial" and state.status != "READY":
        return "BOOTSTRAP_REQUIRED"
    if action == "insert" and any(key in state.levels for key in identities):
        return "INSERT_EXISTING_LEVEL"
    if action in {"update", "delete"}:
        if any(key not in state.levels for key in identities):
            return "MISSING_LEVEL"
        if any(
            state.levels[key]["side"] != row["side"]
            for key, row in zip(identities, rows, strict=True)
        ):
            return "SIDE_MISMATCH"
        if action == "delete" and any(
            state.levels[key]["price"] != row["price"]
            for key, row in zip(identities, rows, strict=True)
        ):
            return "DELETE_PRICE_MISMATCH"
    return None


def _apply_book(state: _State, record: Row) -> str | None:
    payload = cast("Row", record["payload"])
    rows = cast("list[Row]", payload["rows"])
    action = cast("str", payload["action"])
    error = _book_error(state, action, rows)
    if error is not None:
        if error != "BOOTSTRAP_REQUIRED":
            _invalidate(state)
        return error
    candidate = {} if action == "partial" else dict(state.levels)
    for index, row in enumerate(rows):
        key = cast("str", row["level_id"])
        if action == "delete":
            del candidate[key]
        else:
            candidate[key] = {
                "level_id": key,
                "side": row["side"],
                "price": copy.deepcopy(row["price"]),
                "quantity_btc": copy.deepcopy(row["quantity_btc"]),
                "last_observation_id": record["observation_id"],
                "last_payload_row_index": index,
            }
    if len(candidate) > 256:
        _fail("OUTPUT_LIMIT", "/core")
    state.levels = candidate
    state.status = "READY"
    if action == "partial":
        state.snapshot = cast("str", record["observation_id"])
    return None


def _rows(raw: bytes) -> list[Row]:
    # These exact bytes already passed the complete independent old verifier.
    return [cast("Row", json.loads(line)) for line in raw.splitlines()]


def _selected_times(
    packet: ParsedSyntheticSpotSource, inventory: list[Row], ceiling: int
) -> list[list[int | None]]:
    result: list[list[int | None]] = []
    for carrier in inventory:
        times: list[int | None] = []
        for ordinal in cast("list[int]", carrier["source_event_ordinals"]):
            try:
                receive = exact_utc_ns(packet.events[ordinal].receive)
            except ProductRepresentationError:
                times.append(None)
                continue
            if receive > ceiling:
                _fail("CUTOFF_CONFLICT", "/utc_ceiling_ns")
            times.append(receive)
        result.append(times)
    return result


def _carrier_barriers(
    inventory: Row, records: list[Row], times: list[int | None], last_receive: int | None
) -> tuple[list[str], int | None]:
    reasons: set[str] = set()
    if inventory["rejected"] is True:
        reasons.add("REJECTED_CARRIER")
    known = {value for value in times if value is not None}
    parent_untimed = any(cast("Row", row["clocks"])["receive_utc_ns"] is None for row in records)
    if not times or any(value is None for value in times) or len(known) != 1 or parent_untimed:
        reasons.add("UNKNOWN_RECEIVE_TIME")
    receive = next(iter(known)) if len(known) == 1 and all(v is not None for v in times) else None
    if inventory["rejected"] is False and receive is not None:
        if last_receive is not None and receive < last_receive:
            reasons.add("VENDOR_RECEIVE_REGRESSION")
        last_receive = receive
    if any(row["kind"] == "source_control" for row in records):
        reasons.add("OPAQUE_SOURCE_CONTROL")
    if any(row["kind"] == "segment_boundary" for row in records):
        reasons.add("UNTIMED_SEGMENT_BOUNDARY")
    return [code for code in _STICKY if code in reasons], last_receive


def query_synthetic_spot_prefix(
    request: bytes,
    observations: bytes,
    crosswalk: bytes,
    manifest: bytes,
    *,
    carrier_prefix: int,
    utc_ceiling_ns: int,
) -> Row:
    """Evaluate complete selected carriers; never filter, authenticate or execute them."""
    validate_synthetic_spot_cutoffs(carrier_prefix=carrier_prefix, utc_ceiling_ns=utc_ceiling_ns)
    try:
        checked = verify_synthetic_spot_bundle(request, observations, crosswalk, manifest)
    except SpotSourceMappingValidationError as bundle_error:
        raise SpotPrefixQueryValidationError("INVALID_MAPPING_BUNDLE") from bundle_error
    document = checked.manifest_document
    inventory = cast("list[Row]", document["carrier_inventory"])
    if not 0 <= carrier_prefix <= len(inventory):
        _fail("PREFIX_OUT_OF_RANGE", "/carrier_prefix")
    selected = inventory[:carrier_prefix]
    packet = parse_synthetic_source_mapping(request)
    times = _selected_times(packet, selected, utc_ceiling_ns)
    records = _rows(checked.observations_bytes)
    links = _rows(checked.crosswalk_bytes)
    by_id = {cast("str", row["observation_id"]): row for row in records}
    by_ordinal = {cast("int", row["source_event_ordinal"]): row for row in links}
    state = _State()
    accounting = dict.fromkeys(_ACCOUNTING, 0)
    accounting["carriers_selected"] = carrier_prefix
    audit: list[Row] = []
    findings: list[Row] = []
    finding_total = 0
    commitments: list[Row] = []
    last_receive: int | None = None
    for ordinal, (carrier, receive_times) in enumerate(zip(selected, times, strict=True)):
        group = [by_id[key] for key in cast("list[str]", carrier["mapped_observation_ids"])]
        source_ordinals = cast("list[int]", carrier["source_event_ordinals"])
        commitments.append(
            {
                "inventory": carrier,
                "observations": group,
                "crosswalk": [by_ordinal[key] for key in source_ordinals],
            }
        )
        before = _sha(_canonical(_state_document(state)))
        codes, last_receive = _carrier_barriers(carrier, group, receive_times, last_receive)
        if codes:
            _invalidate(state, sticky=True)
        accounting["carriers_scanned"] += 1
        accounting["observations_selected"] += len(group)
        accounting["source_events_selected"] += len(source_ordinals)
        accounting["parent_dispositions_selected"] += 1 + len(
            cast("list[Row]", carrier["parent_rows"])
        )
        accounting["rejected_carriers"] += int(carrier["rejected"] is True)
        effect = "NONE"
        rule_count = 0
        for record in group:
            kind = record["kind"]
            if kind == "book_batch":
                accounting["book_batches_selected"] += 1
                if state.sticky:
                    accounting["book_batches_suppressed_sticky"] += 1
                    effect = "SUPPRESSED_STICKY"
                else:
                    error = _apply_book(state, record)
                    if error == "BOOTSTRAP_REQUIRED":
                        accounting["book_batches_waiting_for_partial"] += 1
                        effect = "BOOTSTRAP_REQUIRED"
                        codes.append(error)
                    elif error is not None:
                        accounting["book_batches_soft_invalidated"] += 1
                        effect = "SOFT_INVALIDATED"
                        codes.append(error)
                    else:
                        accounting["book_batches_applied"] += 1
                        action = cast("Row", record["payload"])["action"]
                        effect = "APPLIED_" + cast("str", action).upper()
            elif kind == "instrument_rule":
                accounting["instrument_observations_selected"] += 1
                rule_count += 1
                if state.sticky:
                    accounting["instrument_observations_suppressed_sticky"] += 1
                else:
                    accounting["instrument_observations_observed"] += 1
                    state.instrument = record
            elif kind == "source_control":
                accounting["opaque_controls"] += 1
            elif kind == "segment_boundary":
                accounting["segment_boundaries"] += 1
            else:
                accounting["nonstate_observations"] += 1
        codes = list(dict.fromkeys(codes))
        finding_total += len(codes)
        for code in codes:
            if len(findings) < 32:
                findings.append({"carrier_ordinal": ordinal, "code": code})
        audit.append(
            {
                "carrier_ordinal": ordinal,
                "before_state_sha256": before,
                "after_state_sha256": _sha(_canonical(_state_document(state))),
                "book_effect": effect,
                "rule_observations_selected": rule_count,
                "finding_codes": codes,
            }
        )
    prefix = {
        "mapping_contract_sha256": MAPPING_CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "source_role": "ORIGINAL_SYNTHETIC",
        "case_id": packet.case_id,
        "carrier_prefix": carrier_prefix,
        "carriers": commitments,
    }
    status = "EMPTY" if carrier_prefix == 0 else state.status
    decision = (
        "EMPTY"
        if carrier_prefix == 0
        else (
            "MODEL_AVAILABLE" if state.status == "READY" and not state.sticky else "NOT_EVALUABLE"
        )
    )
    projection: Row = {
        "cutoff": {
            "basis": "DECLARED_CARRIER_PREFIX_AND_VENDOR_RECEIVE_UTC_PROXY",
            "carrier_prefix": carrier_prefix,
            "last_carrier_ordinal": carrier_prefix - 1 if carrier_prefix else None,
            "utc_ceiling_ns": str(utc_ceiling_ns),
        },
        "prefix_identity_sha256": _sha(
            b"tickwitness.synthetic-spot-prefix-identity.v1\n" + _canonical(prefix)
        ),
        "completion": "COMPLETE_BOUNDED_EVALUATION",
        "decision": decision,
        "book_status": status,
        "book": {
            "levels": _levels(state),
            "snapshot_observation_id": state.snapshot,
        }
        if state.status == "READY"
        else None,
        "last_instrument_observation": copy.deepcopy(state.instrument),
        "observed_tombstone": _tombstone(state),
        "accounting": accounting,
        "transition_audit": audit,
        "findings": {"total": finding_total, "items": findings, "truncated": finding_total > 32},
    }
    core: Row = {
        "format_id": "tickwitness.synthetic-spot-prefix-projection.v1",
        "schema_version": 1,
        "contract_sha256": CONTRACT_SHA256,
        "mapping_contract_sha256": MAPPING_CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "source_role": "ORIGINAL_SYNTHETIC",
        "case_id": packet.case_id,
        "projection": projection,
        "gates": _gates(),
    }
    core["projection_id"] = _sha(
        b"tickwitness.synthetic-spot-prefix-projection-id.v1\n" + _canonical(core)
    )
    if len(_canonical(core)) > MAX_RESULT_BYTES:
        _fail("OUTPUT_LIMIT", "/core")
    return core
