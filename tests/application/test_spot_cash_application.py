"""Application identity, immutable results and absence of runtime authority."""

import builtins
import hashlib
import json
import socket
import sqlite3
import subprocess
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

import tickwitness.application.spot_cash as application
from tickwitness.application.spot_cash import SpotCashInspection, inspect_spot_cash
from tickwitness.domain.replay.spot_cash import CONTRACT_SHA256, SpotCashValidationError

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = (ROOT / "examples/spot-cash.synthetic.json").read_bytes()


def test_original_example_has_exact_identified_complete_accounting_and_fixed_gates():
    receipt = inspect_spot_cash(FIXTURE)
    row = receipt.document
    assert row["decision"] == "CONSISTENT"
    assert row["completion"] == "COMPLETE"
    assert row["source_role"] == "original_synthetic"
    assert row["contract_sha256"] == CONTRACT_SHA256
    assert (
        hashlib.sha256(
            (ROOT / "research/contracts/synthetic-spot-cash-lifecycle-v1.json").read_bytes()
        ).hexdigest()
        == CONTRACT_SHA256
    )
    assert row["request_sha256"] == hashlib.sha256(FIXTURE).hexdigest()
    state = row["last_committed_state"]
    assert state["balances"]["BTC"] == {
        "free_units": "500000",
        "locked_units": "0",
        "total_units": "500000",
    }
    assert state["balances"]["USDT"] == {
        "free_units": "51252500",
        "locked_units": "0",
        "total_units": "51252500",
    }
    assert state["asset_flows"]["USDT"] == {
        "credits_units": "0",
        "debits_units": "49500000",
        "fees_units": "247500",
    }
    assert state["remaining_base_quantity_units"] == "500000"
    assert state["order_status"] == "CANCELLED"
    assert state["eof_seen"] is True
    assert row["counts"]["events_noop"] == 2
    assert row["gates"]["DataReady"] is False
    assert row["gates"]["native_roundtrip"] == "NOT_PERFORMED"
    assert row["gates"]["research"] == "NOT_ADMITTED"
    assert row["gates"]["M1"] == "DISABLED"
    assert row["gates"]["original_budget_reset"] is False
    assert (
        receipt.canonical_bytes
        == json.dumps(
            row, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode()
    )
    assert not receipt.canonical_bytes.endswith(b"\n")
    assert receipt.inspection_id == hashlib.sha256(receipt.canonical_bytes).hexdigest()


def test_result_is_computed_once_and_cannot_be_changed_through_a_getter(monkeypatch):
    actual = application.inspect_cash_transcript
    calls = []

    def observed(request):
        calls.append(request)
        return actual(request)

    monkeypatch.setattr(application, "inspect_cash_transcript", observed)
    receipt = SpotCashInspection(FIXTURE)
    original = receipt.canonical_bytes
    assert calls == [FIXTURE]

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Getter repeated the accounting model")

    monkeypatch.setattr(application, "inspect_cash_transcript", forbidden)
    first = receipt.document
    first["last_committed_state"]["balances"]["USDT"]["total_units"] = "0"
    first["events"].clear()
    first["gates"]["M1"] = "ENABLED"
    second = receipt.document
    assert second["last_committed_state"]["balances"]["USDT"]["total_units"] == "51252500"
    assert len(second["events"]) == 6
    assert second["gates"]["M1"] == "DISABLED"
    assert second is not first
    assert receipt.canonical_bytes == original
    with pytest.raises(FrozenInstanceError):
        receipt.canonical_bytes = b"{}"


@pytest.mark.parametrize("field", ["document", "canonical_bytes", "cache", "inspection_id"])
def test_application_constructor_has_no_report_or_cache_injection(field):
    with pytest.raises(TypeError):
        SpotCashInspection(FIXTURE, **{field: b"{}"})


def test_receipt_bytes_and_parsed_documents_cannot_be_reused_as_requests():
    receipt = inspect_spot_cash(FIXTURE)
    for value in (receipt.canonical_bytes, receipt.document):
        with pytest.raises(SpotCashValidationError):
            inspect_spot_cash(value)


def test_raw_whitespace_remains_part_of_request_identity_only():
    padded = FIXTURE + b" \t\n"
    original = inspect_spot_cash(FIXTURE)
    changed = inspect_spot_cash(padded)
    left, right = original.document, changed.document
    assert left.pop("request_sha256") == hashlib.sha256(FIXTURE).hexdigest()
    assert right.pop("request_sha256") == hashlib.sha256(padded).hexdigest()
    assert left == right
    assert original.inspection_id != changed.inspection_id


@pytest.mark.parametrize(
    ("scenario", "decision"),
    [
        ("complete", "CONSISTENT"),
        ("funding", "REFUSED"),
        ("unknown", "NOT_EVALUABLE"),
        ("fee_asset", "UNSUPPORTED"),
    ],
)
def test_all_accounting_outcomes_remain_native_free_and_without_external_io(
    monkeypatch, scenario, decision
):
    request = json.loads(FIXTURE)
    if scenario == "funding":
        request["initial_balances"]["usdt_units"] = "100000000"
    elif scenario == "unknown":
        request["policy"]["maker_rate"] = None
    elif scenario == "fee_asset":
        request["policy"]["fee_asset"] = "BTC"
    raw = json.dumps(request).encode()

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Accounting inspection acquired external runtime authority")

    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Accounting inspection imported the native engine")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    row = inspect_spot_cash(raw).document
    assert row["decision"] == decision
    assert row["gates"]["native_roundtrip"] == "NOT_PERFORMED"
    assert row["gates"]["cash_product"] == "NOT_QUALIFIED"


def test_output_limit_never_returns_a_complete_looking_partial_receipt(monkeypatch):
    monkeypatch.setattr(application, "MAX_RESULT_BYTES", 1)
    with pytest.raises(SpotCashValidationError) as caught:
        inspect_spot_cash(FIXTURE)
    assert caught.value.code == "RESULT_SIZE_LIMIT"
