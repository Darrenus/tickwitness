"""Request-only immutable application receipts over the synthetic domain kernel."""

import builtins
import hashlib
import importlib
import json
import socket
import sqlite3
import subprocess
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

import tickwitness.application.spot_preflight as application
from tickwitness.application.spot_preflight import (
    SpotPreflightInspection,
    inspect_spot_preflight,
)
from tickwitness.domain.data_evidence.spot_preflight import (
    CONTRACT_SHA256,
    PREFLIGHT_CONTRACT_SHA256,
    SpotPreflightValidationError,
)

FIXTURE = (
    Path(__file__).resolve().parents[2] / "examples/spot-preflight.synthetic.json"
).read_bytes()


def test_original_synthetic_fixture_has_complete_identified_closed_receipt():
    receipt = inspect_spot_preflight(FIXTURE)
    row = receipt.document
    assert row["status"] == "COMPLETED"
    assert row["source_role"] == "synthetic"
    assert row["contract_sha256"] == CONTRACT_SHA256
    assert row["preflight_contract_sha256"] == PREFLIGHT_CONTRACT_SHA256
    assert row["request_sha256"] == hashlib.sha256(FIXTURE).hexdigest()
    assert row["counts"]["priced_atoms"] == 1
    assert row["unit_inspection"]["predicate_checks"] == 5
    assert row["unit_inspection"]["findings_total"] == 2
    assert row["gates"]["executable"] is False
    assert row["gates"]["source_integrity"] == "NOT_CHECKED"
    assert row["gates"]["research_execution"] == "NOT_ADMITTED"
    assert receipt.inspection_id == hashlib.sha256(receipt.canonical_bytes).hexdigest()
    assert (
        receipt.canonical_bytes
        == json.dumps(
            row, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    )
    assert not receipt.canonical_bytes.endswith(b"\n")


def test_constructor_computes_once_and_getters_use_only_the_cached_result(monkeypatch):
    actual = application.inspect_spot_fixture
    calls = []

    def observed(request):
        calls.append(request)
        return actual(request)

    monkeypatch.setattr(application, "inspect_spot_fixture", observed)
    receipt = SpotPreflightInspection(FIXTURE)
    assert calls == [FIXTURE]
    original = receipt.canonical_bytes

    def forbidden(*_args, **_kwargs):
        raise AssertionError("A getter repeated domain inspection")

    monkeypatch.setattr(application, "inspect_spot_fixture", forbidden)
    first = receipt.document
    first["gates"]["executable"] = True
    first["counts"]["atoms"] = 999
    first["unit_inspection"]["findings"].clear()
    second = receipt.document
    assert second["gates"]["executable"] is False
    assert second["counts"]["atoms"] == 1
    assert len(second["unit_inspection"]["findings"]) == 2
    assert second is not first
    assert second["gates"] is not first["gates"]
    assert receipt.canonical_bytes == original
    assert receipt.inspection_id == hashlib.sha256(original).hexdigest()
    with pytest.raises(FrozenInstanceError):
        receipt.canonical_bytes = b"{}"


@pytest.mark.parametrize("field", ["canonical_bytes", "cache", "document", "inspection_id"])
def test_constructor_does_not_accept_injected_report_or_cache_keywords(field):
    with pytest.raises(TypeError):
        SpotPreflightInspection(FIXTURE, **{field: b"{}"})


def test_a_receipt_or_row_cannot_be_recast_as_a_valid_request():
    receipt = inspect_spot_preflight(FIXTURE)
    for value in (receipt.canonical_bytes, receipt.document):
        with pytest.raises(SpotPreflightValidationError):
            SpotPreflightInspection(value)


def test_raw_request_whitespace_is_identified_without_normalizing_its_hash():
    padded = FIXTURE + b" \n\t"
    original = inspect_spot_preflight(FIXTURE)
    changed = inspect_spot_preflight(padded)
    left, right = original.document, changed.document
    assert left.pop("request_sha256") == hashlib.sha256(FIXTURE).hexdigest()
    assert right.pop("request_sha256") == hashlib.sha256(padded).hexdigest()
    assert left == right
    assert original.inspection_id != changed.inspection_id


def test_rejected_priced_atom_remains_in_the_complete_inspection():
    request = json.loads(FIXTURE)
    request["groups"][0]["class"] = "rejected"
    request["groups"][0]["rejection_reason"] = "SYNTHETIC_EXCLUSION"
    receipt = inspect_spot_preflight(json.dumps(request).encode()).document
    assert receipt["partition_status"] == "COMPLETE_ACCOUNTING_WITH_REJECTIONS"
    assert receipt["counts"]["rejected_atoms"] == 1
    assert receipt["counts"]["proposed_records"] == 0
    assert receipt["unit_inspection"]["predicate_checks"] == 5
    assert receipt["unit_inspection"]["findings_total"] == 2
    assert receipt["gates"]["data_ready"] is False


def test_application_never_constructs_native_process_network_or_database(monkeypatch):
    original_import = builtins.__import__
    original_module = importlib.import_module

    def import_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Synthetic preflight imported native code")
        return original_import(name, *args, **kwargs)

    def module_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Synthetic preflight imported a native module")
        return original_module(name, *args, **kwargs)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Synthetic preflight acquired runtime authority")

    monkeypatch.setattr(builtins, "__import__", import_guard)
    monkeypatch.setattr(importlib, "import_module", module_guard)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    assert inspect_spot_preflight(FIXTURE).document["gates"]["native_called"] is False
    with pytest.raises(SpotPreflightValidationError):
        inspect_spot_preflight(b"{}")


def test_output_limit_refuses_before_constructing_a_complete_looking_result(monkeypatch):
    monkeypatch.setattr(application, "MAX_RESULT_BYTES", 1)
    with pytest.raises(SpotPreflightValidationError) as refused:
        inspect_spot_preflight(FIXTURE)
    assert refused.value.code == "OUTPUT_TOO_LARGE"
