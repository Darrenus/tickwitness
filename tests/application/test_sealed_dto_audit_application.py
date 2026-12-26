"""Owned-reader integration, immutability and non-authoritative synthetic receipts."""

import hashlib
import json
from dataclasses import FrozenInstanceError, replace

import pytest

from tickwitness.application.sealed_dto_audit import (
    SealedDtoAuditInspection,
    SealedDtoSnapshot,
    inspect_sealed_dto_audit,
    inspect_synthetic_dto_audit,
)
from tickwitness.domain.data_evidence.sealed_dto_audit import (
    SealedDtoAuditValidationError,
    SyntheticDtoAuditBinding,
)

REQUEST_SHA = hashlib.sha256(b"independent owned-port test request").hexdigest()
SENTINEL = "SECRET_VALUE_NOT_A_DIAGNOSTIC"


def encoded(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def fixture():
    # These invented declarations deliberately provide no UTC-to-ns proof.
    origin = {
        "raw_path": "raw-00.ndjson",
        "raw_sha256": "a" * 64,
        "byte_offset": 0,
        "byte_length": 100,
        "line_number": 1,
        "line_sha256": "b" * 64,
        "row_index": 0,
    }
    event = {
        "schema": "tardis-bitmex-offline-source-event/v2",
        "kind": "instrument",
        "action": "update",
        "symbol": "XBT_USDT",
        "origin": origin,
        "receive_timestamp": "2000-01-01T00:00:00Z",
        "receive_timestamp_ns": "1",
        "clock_basis": "vendor_receive_order",
        "exchange_timestamp": None,
        "exchange_timestamp_ns": None,
        "exchange_transact_time": None,
        "exchange_transact_time_ns": None,
        "exchange_primary_time": None,
        "exchange_primary_time_ns": None,
        "exchange_primary_time_field": None,
        "observed_fields": {"symbol": "XBT_USDT", "tickSize": "0.5", "lotSize": "10000"},
    }
    base = {"schema": "tardis-bitmex-offline-disposition/v2", "uninterpreted_fields": []}
    rows = encoded(
        {**base, "kind": "line", "status": "parsed", "origin": {**origin, "row_index": None}}
    ) + encoded({**base, "kind": "row", "status": "applied", "origin": origin})
    events = encoded(event)
    binding = SyntheticDtoAuditBinding(
        profile_id="synthetic-app-audit-v1",
        source_events_bytes=len(events),
        source_events_sha256=hashlib.sha256(events).hexdigest(),
        dispositions_bytes=len(rows),
        dispositions_sha256=hashlib.sha256(rows).hexdigest(),
    )
    return events, rows, binding


class MemoryPort:
    def __init__(self, payload, *, inode="2"):
        self.payload = payload
        self.stamp = SealedDtoSnapshot("1", inode, len(payload), "1")
        self.final_stamp = self.stamp
        self.calls = []

    def initial_snapshot(self):
        self.calls.append("initial")
        return self.stamp

    def chunks(self):
        self.calls.append("chunks")
        for start in range(0, len(self.payload), 7):
            yield self.payload[start : start + 7]

    def final_snapshot(self):
        self.calls.append("final")
        return self.final_stamp


def inspect_ports(events, rows, binding):
    return inspect_synthetic_dto_audit(events, rows, binding=binding, request_sha256=REQUEST_SHA)


def test_independent_synthetic_owned_ports_commit_a_closed_safe_receipt_once():
    events, rows, binding = fixture()
    left, right = MemoryPort(events), MemoryPort(rows, inode="3")
    receipt = inspect_ports(left, right, binding)
    document = receipt.document
    assert document["completion"] == "COMPLETE"
    assert document["count_scope"] == "COMPLETE_INPUTS"
    assert document["source_role"] == "synthetic"
    assert document["counts"]["events"] == 1
    assert document["counts"]["instrument"] == 1  # Not one event per observed field.
    assert document["counts"]["applied_rows"] == 1
    assert document["input_immutability"]["status"] == "VERIFIED"
    assert document["gates"]["PIT_cutoff_or_historical_availability"] == "NOT_EVALUATED"
    assert document["gates"]["DataReady"] is False
    assert document["gates"]["M1"] == "DISABLED"
    assert document["gates"]["model"] == "PAUSED"
    assert left.calls == right.calls == ["initial", "chunks", "final"]
    assert not receipt.canonical_bytes.endswith(b"\n")
    assert receipt.inspection_id == hashlib.sha256(receipt.canonical_bytes).hexdigest()

    document["counts"]["events"] = 999
    document["gates"]["DataReady"] = True
    assert receipt.document["counts"]["events"] == 1
    assert receipt.document["gates"]["DataReady"] is False
    assert left.calls == right.calls == ["initial", "chunks", "final"]
    with pytest.raises(FrozenInstanceError):
        receipt.canonical_bytes = b"{}"


@pytest.mark.parametrize("field", ["device", "inode", "size_bytes", "mtime_ns"])
def test_any_owned_snapshot_change_downgrades_even_complete_domain_accounting(field):
    events, rows, binding = fixture()
    left, right = MemoryPort(events), MemoryPort(rows, inode="3")
    replacement = len(events) + 1 if field == "size_bytes" else "4"
    left.final_stamp = replace(left.stamp, **{field: replacement})
    receipt = inspect_ports(left, right, binding)
    document = receipt.document
    assert document["completion"] == "REFUSED"
    assert document["input_immutability"]["status"] == "CHANGED"
    assert document["counts"]["events"] == 1
    assert document["findings"]["samples"][-1]["code"] == "INPUT_CHANGED"
    assert document["gates"]["executable"] is False


def test_missing_final_snapshot_is_incomplete_without_leaking_reader_exception():
    events, rows, binding = fixture()
    left, right = MemoryPort(events), MemoryPort(rows, inode="3")

    def unavailable():
        raise OSError(SENTINEL)

    left.final_snapshot = unavailable
    receipt = inspect_ports(left, right, binding)
    assert receipt.document["completion"] == "INCOMPLETE"
    assert receipt.document["input_immutability"]["status"] == "UNKNOWN"
    assert receipt.document["input_immutability"]["source_events"]["final_snapshot"] is None
    assert receipt.document["counts"]["events"] == 1
    assert SENTINEL.encode() not in receipt.canonical_bytes


def test_known_descriptor_growth_above_input_cap_is_changed_rather_than_unknown():
    events, rows, binding = fixture()
    left, right = MemoryPort(events), MemoryPort(rows, inode="3")
    left.final_stamp = replace(left.stamp, size_bytes=16 * 1024 * 1024 + 1)
    receipt = inspect_ports(left, right, binding)
    document = receipt.document
    assert document["completion"] == "REFUSED"
    assert document["input_immutability"]["status"] == "CHANGED"
    assert document["input_immutability"]["source_events"]["final_snapshot"]["size_bytes"] == (
        16 * 1024 * 1024 + 1
    )
    assert document["counts"]["events"] == 1
    assert document["gates"]["DataReady"] is False


def test_unavailable_initial_snapshot_refuses_before_dto_consumption():
    events, rows, binding = fixture()
    left, right = MemoryPort(events), MemoryPort(rows, inode="3")

    def unavailable():
        raise OSError(SENTINEL)

    left.initial_snapshot = unavailable
    with pytest.raises(SealedDtoAuditValidationError) as caught:
        inspect_ports(left, right, binding)
    assert caught.value.code == "IMMUTABILITY_UNKNOWN"
    assert SENTINEL not in str(caught.value)
    assert "chunks" not in left.calls + right.calls


def test_synthetic_fixture_cannot_enter_actual_api_or_constructor():
    events, rows, _binding = fixture()
    for entry in (inspect_sealed_dto_audit, SealedDtoAuditInspection):
        left, right = MemoryPort(events), MemoryPort(rows, inode="3")
        with pytest.raises(SealedDtoAuditValidationError) as caught:
            entry(left, right, request_sha256=REQUEST_SHA)
        assert caught.value.code == "INPUT_IDENTITY_MISMATCH"
        assert "chunks" not in left.calls + right.calls


@pytest.mark.parametrize("digest", ["", "A" * 64, "f" * 63, True, None])
def test_bad_request_association_refuses_before_any_owned_reader_call(digest):
    events, rows, binding = fixture()
    left, right = MemoryPort(events), MemoryPort(rows, inode="3")
    with pytest.raises(SealedDtoAuditValidationError) as caught:
        inspect_synthetic_dto_audit(left, right, binding=binding, request_sha256=digest)
    assert caught.value.code == "INVALID_BINDING"
    assert left.calls == right.calls == []


def test_bounded_iterator_io_failure_keeps_prefix_unknown_and_redacts_payload():
    events, rows, binding = fixture()
    left, right = MemoryPort(events), MemoryPort(rows, inode="3")

    def partial():
        yield events[:30]
        raise OSError(SENTINEL)

    left.chunks = partial
    receipt = inspect_ports(left, right, binding)
    document = receipt.document
    assert document["completion"] in {"REFUSED", "INCOMPLETE"}
    assert document["count_scope"] != "COMPLETE_INPUTS"
    assert document["findings"]["unexamined_tail"] is True
    assert SENTINEL.encode() not in receipt.canonical_bytes


@pytest.mark.parametrize("keyword", ["document", "canonical_bytes", "inspection_id", "binding"])
def test_actual_constructor_accepts_no_report_cache_or_input_override(keyword):
    events, rows, binding = fixture()
    with pytest.raises(TypeError):
        SealedDtoAuditInspection(
            MemoryPort(events),
            MemoryPort(rows),
            request_sha256=REQUEST_SHA,
            **{keyword: binding},
        )


@pytest.mark.parametrize(
    "values",
    [
        (True, "1", 1, "1"),
        ("01", "1", 1, "1"),
        ("1", "-1", 1, "1"),
        (str(1 << 64), "1", 1, "1"),
        ("1", "1", True, "1"),
        ("1", "1", -1, "1"),
        ("1", "1", 1 << 63, "1"),
        ("1", "1", 1, "-0"),
        ("1", "1", 1, str(1 << 63)),
    ],
)
def test_snapshot_representation_rejects_unusable_metadata(values):
    with pytest.raises(SealedDtoAuditValidationError) as caught:
        SealedDtoSnapshot(*values)
    assert caught.value.code == "IMMUTABILITY_UNKNOWN"
