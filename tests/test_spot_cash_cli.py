"""The cash CLI shares the pure app and preserves safe-input boundaries."""

import builtins
import copy
import hashlib
import importlib
import json
import os
import socket
import sqlite3
import subprocess
from pathlib import Path

import pytest

import tickwitness.cli as cli_module
import tickwitness.cli_spot_cash as adapter
from tickwitness.application.spot_cash import inspect_spot_cash
from tickwitness.cli import main
from tickwitness.domain.replay.spot_cash import MAX_REQUEST_BYTES
from tickwitness.infrastructure.safe_input import InputReadError

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/spot-cash.synthetic.json"


def arguments(root, filename="fixture.json"):
    return ["inspect-spot-cash", filename, "--input-root", str(root)]


def forbid_authority(monkeypatch):
    original_import = builtins.__import__
    original_module = importlib.import_module

    def import_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Cash inspection imported native code")
        return original_import(name, *args, **kwargs)

    def module_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Cash inspection imported a native module")
        return original_module(name, *args, **kwargs)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Cash inspection acquired store or execution authority")

    monkeypatch.setattr(builtins, "__import__", import_guard)
    monkeypatch.setattr(importlib, "import_module", module_guard)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    for name in (
        "LocalDatasetStore",
        "LocalProtocolRegistry",
        "SubprocessReplayAdapter",
        "ContractReplayAdapter",
        "negotiate_replay_adapter",
        "import_events",
        "freeze_protocol",
        "replay_dataset",
        "read_protocol_data",
        "execute_job_command",
        "execute_experiment_command",
        "execute_unit_inspection_command",
    ):
        monkeypatch.setattr(cli_module, name, forbidden)


def request_for(mode):
    request = json.loads(FIXTURE.read_bytes())
    if mode == "unknown":
        request["policy"]["taker_rate"] = None
    elif mode == "unsupported":
        request["policy"]["fee_asset"] = "BTC"
    elif mode == "half":
        request["initial_balances"] = {"btc_units": "0", "usdt_units": "5000"}
        request["order"]["limit_price"] = {"numerator": "1", "denominator": "2"}
        request["order"]["base_quantity_units"] = "10000"
        for key in ("maker_rate", "taker_rate"):
            request["policy"][key] = {"numerator": "0", "denominator": "1"}
        fill = copy.deepcopy(request["actions"][1])
        fill["price"] = {"numerator": "1", "denominator": "2"}
        fill["base_quantity_units"] = "1"
        request["actions"] = [{"kind": "reserve"}, fill, {"kind": "eof"}]
    elif mode == "partial_eof":
        request["actions"] = request["actions"][:2] + [{"kind": "eof"}]
    return request


@pytest.mark.parametrize("mode", ["buy", "unknown", "unsupported", "half", "partial_eof"])
def test_cli_is_same_application_bytes_without_newline_or_authority(
    tmp_path, capsys, monkeypatch, mode
):
    raw = json.dumps(request_for(mode)).encode()
    path = tmp_path / "fixture.json"
    path.write_bytes(raw)
    expected = inspect_spot_cash(raw).canonical_bytes
    forbid_authority(monkeypatch)
    before = set(tmp_path.iterdir())
    assert main(arguments(tmp_path)) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.encode() == expected
    assert not captured.out.endswith("\n")
    row = json.loads(captured.out)
    assert row["request_sha256"] == hashlib.sha256(raw).hexdigest()
    assert row["gates"]["M1"] == "DISABLED"
    assert row["gates"]["research"] == "NOT_ADMITTED"
    assert row["gates"]["native_roundtrip"] == "NOT_PERFORMED"
    if mode in {"unknown", "unsupported", "half"}:
        expected_decision = {
            "unknown": "NOT_EVALUABLE",
            "unsupported": "UNSUPPORTED",
            "half": "REFUSED",
        }[mode]
        assert row["decision"] == expected_decision
        assert row["completion"] == "STOPPED_PREFIX"
        assert row["counts"]["unexamined"] > 0
        assert row["events"][-1]["before"] == row["events"][-1]["after"]
        assert row["last_committed_state"]["eof_seen"] is False
    else:
        assert row["completion"] == "COMPLETE"
        assert row["decision"] == "CONSISTENT"
        assert row["last_committed_state"]["eof_seen"] is True
    if mode == "partial_eof":
        assert row["last_committed_state"]["order_status"] == "PARTIAL"
        assert row["last_committed_state"]["balances"]["USDT"]["locked_units"] == "50500000"
    assert path.read_bytes() == raw
    assert set(tmp_path.iterdir()) == before


@pytest.mark.parametrize(
    "mutation",
    ["unknown", "duplicate", "float", "bool", "hash", "utf8", "bom", "late_unknown", "eof"],
)
def test_whole_input_errors_are_bounded_and_do_not_echo_payload(
    tmp_path, capsys, monkeypatch, mutation
):
    marker = "PRIVATE_CASH_PAYLOAD_MUST_NOT_BE_ECHOED"
    request = request_for("unknown")
    if mutation == "unknown":
        request[marker] = marker * 100
    elif mutation == "float":
        request["schema_version"] = 1.0
    elif mutation == "bool":
        request["schema_version"] = True
    elif mutation == "hash":
        request["contract_sha256"] = "0" * 64
    elif mutation == "late_unknown":
        request["actions"][-1][marker] = marker
    elif mutation == "eof":
        request["actions"].append(copy.deepcopy(request["actions"][1]))
    raw = json.dumps(request).encode()
    if mutation == "duplicate":
        raw = raw.replace(
            b'"source_role":',
            b'"source_role":"' + marker.encode() + b'","source_role":',
            1,
        )
    elif mutation == "utf8":
        raw = b"\xff"
    elif mutation == "bom":
        raw = b"\xef\xbb\xbf" + raw
    (tmp_path / "fixture.json").write_bytes(raw)
    forbid_authority(monkeypatch)
    assert main(arguments(tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.encode()) <= 2048
    assert marker not in captured.err
    assert json.loads(captured.err)["error"]["code"] == "invalid_spot_cash"


@pytest.mark.parametrize(
    "unsafe",
    ["traversal", "absolute", "symlink", "directory_symlink", "fifo", "oversize", "suffix"],
)
def test_safe_paths_refuse_before_acquiring_any_authority(
    tmp_path, capsys, monkeypatch, unsafe
):
    path = tmp_path / "fixture.json"
    path.write_bytes(FIXTURE.read_bytes())
    name = "fixture.json"
    if unsafe == "traversal":
        name = "../fixture.json"
    elif unsafe == "absolute":
        name = str(path)
    elif unsafe == "symlink":
        (tmp_path / "link.json").symlink_to(path)
        name = "link.json"
    elif unsafe == "directory_symlink":
        (tmp_path / "link").symlink_to(tmp_path, target_is_directory=True)
        name = "link/fixture.json"
    elif unsafe == "fifo":
        if not hasattr(os, "mkfifo"):
            pytest.skip("FIFO path boundary requires POSIX mkfifo")
        os.mkfifo(tmp_path / "pipe.json")
        name = "pipe.json"
    elif unsafe == "oversize":
        path.write_bytes(b" " * (MAX_REQUEST_BYTES + 1))
    else:
        (tmp_path / "fixture.txt").write_bytes(FIXTURE.read_bytes())
        name = "fixture.txt"
    forbid_authority(monkeypatch)
    assert main(arguments(tmp_path, name)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.encode()) <= 2048
    assert json.loads(captured.err)["error"]["code"] == "unsafe_input"


def test_exact_request_byte_cap_binds_original_whitespace(tmp_path, capsys):
    raw = FIXTURE.read_bytes()
    padded = raw + b" " * (MAX_REQUEST_BYTES - len(raw))
    (tmp_path / "fixture.json").write_bytes(padded)
    assert main(arguments(tmp_path)) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.encode() == inspect_spot_cash(padded).canonical_bytes
    assert json.loads(captured.out)["request_sha256"] == hashlib.sha256(padded).hexdigest()
    assert set(tmp_path.iterdir()) == {tmp_path / "fixture.json"}


def test_arbitrary_safe_input_cause_is_not_exposed(tmp_path, capsys, monkeypatch):
    marker = "PRIVATE_INPUT_CAUSE_DO_NOT_ECHO" * 100

    def refuse(*_args, **_kwargs):
        raise InputReadError(marker)

    monkeypatch.setattr(adapter, "read_regular_file", refuse)
    assert main(arguments(tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.encode()) <= 2048
    assert "PRIVATE_INPUT_CAUSE" not in captured.err
    assert json.loads(captured.err)["error"]["code"] == "unsafe_input"


@pytest.mark.parametrize("option", ["--store", "--registry", "--run", "--output"])
def test_execution_or_store_options_are_not_added(tmp_path, capsys, option):
    with pytest.raises(SystemExit) as refusal:
        main([*arguments(tmp_path), option, str(tmp_path / "forbidden")])
    assert refusal.value.code == 2
    assert capsys.readouterr().out == ""
    assert not (tmp_path / "forbidden").exists()
