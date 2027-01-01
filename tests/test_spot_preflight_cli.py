"""Real synthetic CLI, bounded errors, safe inputs and one offline wheel install."""

import builtins
import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest

import tickwitness.cli as cli_module
import tickwitness.cli_spot_preflight as adapter
from tickwitness.application.spot_preflight import inspect_spot_preflight
from tickwitness.cli import main
from tickwitness.domain.data_evidence.spot_preflight import MAX_REQUEST_BYTES
from tickwitness.infrastructure.safe_input import InputReadError
from tickwitness.sdk import Client

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/spot-preflight.synthetic.json"


def arguments(root, filename="fixture.json"):
    return ["inspect-spot-preflight", filename, "--input-root", str(root)]


def forbid_authority(monkeypatch):
    original_import = builtins.__import__
    original_module = importlib.import_module

    def import_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Synthetic CLI imported native code")
        return original_import(name, *args, **kwargs)

    def module_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Synthetic CLI imported a native module")
        return original_module(name, *args, **kwargs)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Synthetic CLI acquired execution or store authority")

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


@pytest.mark.parametrize("mode", ["half_unit", "no_findings", "rejected", "instrument_only"])
def test_cli_matches_application_exact_bytes_without_newline_or_authority(
    tmp_path, capsys, monkeypatch, mode
):
    request = json.loads(FIXTURE.read_bytes())
    if mode == "no_findings":
        request["atoms"][0]["base_quantity"] = {"numerator": "1", "denominator": "10000"}
        request["atoms"][0]["native_amount"] = {"numerator": "10000", "denominator": "1"}
    elif mode == "rejected":
        request["groups"][0]["class"] = "rejected"
        request["groups"][0]["rejection_reason"] = "SYNTHETIC_EXCLUSION"
    elif mode == "instrument_only":
        request["atoms"][0]["kind"] = "instrument_rule"
        for key in ("price", "base_quantity", "native_amount"):
            request["atoms"][0][key] = None
        request["groups"][0]["class"] = "instrument_rule"
    raw = json.dumps(request).encode()
    path = tmp_path / "fixture.json"
    path.write_bytes(raw)
    expected = inspect_spot_preflight(raw).canonical_bytes
    forbid_authority(monkeypatch)
    before = set(tmp_path.iterdir())
    assert main(arguments(tmp_path)) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.encode() == expected
    assert not captured.out.endswith("\n")
    row = json.loads(captured.out)
    assert row["status"] == "COMPLETED"
    assert row["gates"]["native_called"] is False
    assert row["gates"]["research_execution"] == "NOT_ADMITTED"
    assert row["gates"]["M1"] == "DISABLED"
    if mode == "instrument_only":
        assert row["unit_inspection"]["status"] == "NO_APPLICABLE_PRICED_ATOMS"
    assert path.read_bytes() == raw
    assert set(tmp_path.iterdir()) == before


@pytest.mark.parametrize(
    "mutation",
    ["unknown", "duplicate", "float", "bool", "parent_hash", "probe_hash", "utf8", "bom"],
)
def test_invalid_payload_returns_whole_typed_bounded_error_without_raw_values(
    tmp_path, capsys, monkeypatch, mutation
):
    secret = "PRIVATE_PAYLOAD_MARKER_DO_NOT_ECHO"
    row = json.loads(FIXTURE.read_bytes())
    if mutation == "unknown":
        row[secret] = secret * 200
    elif mutation == "float":
        row["schema_version"] = 1.0
    elif mutation == "bool":
        row["schema_version"] = True
    elif mutation == "parent_hash":
        row["contract_sha256"] = "0" * 64
    elif mutation == "probe_hash":
        row["preflight_contract_sha256"] = "0" * 64
    raw = json.dumps(row).encode()
    if mutation == "duplicate":
        raw = raw.replace(
            b'"case_id":',
            b'"case_id":"' + secret.encode() + b'","case_id":',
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
    assert secret not in captured.err
    assert json.loads(captured.err)["error"]["code"] == "invalid_spot_preflight"


@pytest.mark.parametrize(
    "unsafe",
    ["traversal", "absolute", "symlink", "directory_symlink", "fifo", "oversize", "missing"],
)
def test_safe_input_refuses_before_any_dataset_or_worker(tmp_path, capsys, monkeypatch, unsafe):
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
            pytest.skip("FIFO import boundary requires POSIX mkfifo")
        os.mkfifo(tmp_path / "pipe.json")
        name = "pipe.json"
    elif unsafe == "oversize":
        path.write_bytes(b" " * (MAX_REQUEST_BYTES + 1))
    else:
        name = "missing.json"
    forbid_authority(monkeypatch)
    assert main(arguments(tmp_path, name)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.encode()) <= 2048
    error = json.loads(captured.err)["error"]
    assert error["code"] == "unsafe_input"
    if unsafe == "oversize":
        assert error["message"] == "Input exceeds max_bytes"
    elif unsafe == "fifo":
        assert error["message"] == "Input must be a regular file"


def test_exact_byte_limit_preserves_input_hash_without_creating_any_output(tmp_path, capsys):
    raw = FIXTURE.read_bytes()
    padded = raw + b" " * (MAX_REQUEST_BYTES - len(raw))
    (tmp_path / "fixture.json").write_bytes(padded)
    assert main(arguments(tmp_path)) == 0
    captured = capsys.readouterr()
    assert captured.out.encode() == inspect_spot_preflight(padded).canonical_bytes
    assert json.loads(captured.out)["request_sha256"] == hashlib.sha256(padded).hexdigest()
    assert set(tmp_path.iterdir()) == {tmp_path / "fixture.json"}


def test_safe_input_cause_is_not_echoed_by_the_new_command(tmp_path, capsys, monkeypatch):
    marker = "PRIVATE_INPUT_DETAIL_DO_NOT_ECHO" * 200

    def refused(*_args, **_kwargs):
        raise InputReadError(marker)

    monkeypatch.setattr(adapter, "read_regular_file", refused)
    assert main(arguments(tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.encode()) <= 2048
    assert "PRIVATE_INPUT_DETAIL" not in captured.err


@pytest.mark.parametrize(
    "reason",
    [
        "Input exceeds max_bytes",
        "Input changed while being read",
        "Safe directory-relative import is unsupported on this platform",
    ],
)
def test_fixed_safe_input_reasons_keep_actionable_diagnostics(
    tmp_path, capsys, monkeypatch, reason
):
    def refused(*_args, **_kwargs):
        raise InputReadError(reason)

    monkeypatch.setattr(adapter, "read_regular_file", refused)
    assert main(arguments(tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.encode()) <= 2048
    assert json.loads(captured.err)["error"] == {"code": "unsafe_input", "message": reason}


@pytest.mark.parametrize("option", ["--store", "--registry", "--output", "--run"])
def test_no_store_or_execution_options_are_added(tmp_path, capsys, option):
    with pytest.raises(SystemExit) as refused:
        main([*arguments(tmp_path), option, str(tmp_path / "forbidden")])
    assert refused.value.code == 2
    assert capsys.readouterr().out == ""
    assert not (tmp_path / "forbidden").exists()


def test_sdk_keeps_its_original_five_methods():
    assert {
        name for name, value in vars(Client).items() if not name.startswith("_") and callable(value)
    } == {
        "import_events",
        "inspect_dataset",
        "freeze_protocol",
        "inspect_protocol",
        "read_protocol_data",
    }


def test_actual_offline_wheel_install_runs_the_new_cli_outside_the_checkout(tmp_path, capsys):
    """Four direct commands share120s; this is not SDK or research qualification."""
    uv = shutil.which("uv")
    if uv is None or importlib.util.find_spec("hatchling") is None:
        pytest.skip("Actual wheel qualification needs uv and hatchling in the selected interpreter")
    if os.name != "posix" or not hasattr(os, "killpg"):
        pytest.skip("Actual wheel qualification needs bounded POSIX process-group cleanup")
    if tmp_path.resolve().is_relative_to(ROOT.resolve()):
        pytest.skip("Actual wheel qualification needs a temporary cwd outside the checkout")
    deadline = time.monotonic() + 120
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env.update(
        UV_OFFLINE="1",
        UV_PYTHON_DOWNLOADS="never",
        UV_PYTHON=sys.executable,
        PYTHONDONTWRITEBYTECODE="1",
    )
    command_count = 0

    def run(command, cwd):
        nonlocal command_count
        remaining = deadline - time.monotonic()
        assert remaining > 5, "Shared wheel qualification deadline exhausted before launch"
        command_count += 1
        assert command_count <= 4
        with subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        ) as process:
            try:
                stdout, stderr = process.communicate(timeout=remaining - 5)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.communicate(timeout=max(0.1, deadline - time.monotonic()))
                pytest.fail("Shared120s wheel qualification deadline exhausted; no retry")
            assert process.returncode == 0, stderr.decode("utf-8", "replace")[-4096:]
            return stdout

    dist = tmp_path / "dist"
    outside = tmp_path / "outside"
    outside.mkdir()
    inputs = outside / "inputs"
    inputs.mkdir()
    raw = FIXTURE.read_bytes()
    (inputs / "fixture.json").write_bytes(raw)
    run([uv, "build", "--no-build-isolation", "--wheel", "--out-dir", str(dist)], ROOT)
    wheels = list(dist.glob("tickwitness-*.whl"))
    assert len(wheels) == 1
    environment = tmp_path / "venv"
    run([sys.executable, "-I", "-m", "venv", "--without-pip", str(environment)], outside)
    python = environment / "bin/python"
    run(
        [
            uv,
            "pip",
            "install",
            "--python",
            str(python),
            "--no-index",
            "--no-deps",
            str(wheels[0]),
        ],
        outside,
    )
    # Reuse this fourth isolated child and its original clock; no second install.
    carrier_probe = """
import hashlib, json
import tickwitness.domain.data_evidence.actual_spot_source_mapping as actual_core
assert pathlib.Path(actual_core.__file__).resolve().is_relative_to(venv.resolve())
assert not pathlib.Path(actual_core.__file__).resolve().is_relative_to(checkout.resolve())
group = {
    'raw_path':'raw-09.ndjson', 'raw_sha256':'a'*64, 'byte_offset':0,
    'byte_length':200, 'line_number':1, 'line_sha256':'b'*64
}
event = {
    'schema':'tardis-bitmex-offline-source-event/v2',
    'kind':'book', 'action':'partial', 'symbol':'XBT_USDT',
    'origin':dict(group, row_index=0),
    'receive_timestamp':'1970-01-01T00:00:00Z', 'receive_timestamp_ns':'0',
    'clock_basis':'vendor_receive_order',
    'exchange_timestamp':None, 'exchange_timestamp_ns':None,
    'exchange_transact_time':None, 'exchange_transact_time_ns':None,
    'exchange_primary_time':None, 'exchange_primary_time_ns':None,
    'exchange_primary_time_field':None,
    'side':'Buy', 'native_id':'19', 'price':'5e-1', 'native_size':'3',
    'quantity_btc':{'numerator':'3','denominator':'100000000'},
    'order_lot_ratio':{'numerator':'3','denominator':'10000'},
    'order_grid_integral':False
}
line = {
    'schema':'tardis-bitmex-offline-disposition/v2', 'kind':'line',
    'origin':dict(group, row_index=None), 'status':'parsed', 'uninterpreted_fields':[]
}
row = {
    'schema':'tardis-bitmex-offline-disposition/v2', 'kind':'row',
    'origin':dict(group, row_index=0), 'status':'applied', 'uninterpreted_fields':[]
}
def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
            + chr(10)).encode('ascii')
event_raw, line_raw, row_raw = map(encoded, (event, line, row))
result = actual_core.map_actual_carrier(
    (actual_core.DtoLine(7,event_raw),),
    (actual_core.DtoLine(9,line_raw),actual_core.DtoLine(10,row_raw)),
    source_profile_semantics_id='authored.installed.control.v1'
)
assert result.status == 'MAPPED_CARRIER' and result.reason_code is None
assert result.next_segment == 0 and len(result.draft_records) == 1
draft = json.loads(result.draft_records[0])
assert set(draft) == {
    'format_id', 'source_profile_semantics_id', 'payload', 'source_group',
    'source_rows', 'parent_disposition_refs', 'clocks'
}
assert result.draft_records[0] == encoded(draft)
assert draft['source_profile_semantics_id'] == 'authored.installed.control.v1'
assert draft['source_group'] == group
assert draft['payload'] == {
    'variant':'book_batch', 'action':'partial', 'target_symbol':'XBT_USDT',
    'completeness':'COMPLETE_CARRIER', 'rows':[{
        'source_row_index':0, 'level_id':'19', 'side':'Buy',
        'price':{'numerator':'1','denominator':'2'},
        'price_state':'RECORDED_OR_SOURCE_RESOLVED',
        'quantity_btc':{'numerator':'3','denominator':'100000000'},
        'quantity_state':'RECORDED_OR_SOURCE_RESOLVED'
    }]
}
assert draft['source_rows'] == [{
    'source_event_ordinal':7, 'row_index':0,
    'event_sha256':hashlib.sha256(event_raw).hexdigest()
}]
assert draft['parent_disposition_refs'] == [{
    'file':'dispositions.jsonl', 'record_ordinal':ordinal,
    'record_sha256':hashlib.sha256(raw).hexdigest()
} for ordinal, raw in ((9,line_raw),(10,row_raw))]
assert not hasattr(result, 'completion') and not hasattr(result, 'manifest')

import tickwitness.domain.data_evidence.actual_spot_input_grouping as grouping_core
assert pathlib.Path(grouping_core.__file__).resolve().is_relative_to(venv.resolve())
assert not pathlib.Path(grouping_core.__file__).resolve().is_relative_to(checkout.resolve())
second_group = dict(group, byte_offset=300, line_number=2, line_sha256='c'*64)
second_event = dict(event, origin=dict(second_group, row_index=0))
second_line = dict(line, origin=dict(second_group, row_index=None))
second_row = dict(row, origin=dict(second_group, row_index=0))
second_event_raw, second_line_raw, second_row_raw = map(
    encoded, (second_event, second_line, second_row)
)
grouped = grouping_core.group_actual_inputs(
    event_raw + second_event_raw, line_raw + row_raw + second_line_raw + second_row_raw
)
assert len(grouped.carriers) == 2
assert grouped.source_event_count == 2 and grouped.parent_disposition_count == 4
assert tuple((item.ordinal, item.raw) for item in grouped.carriers[0].events) == (
    (0, event_raw),
)
assert tuple((item.ordinal, item.raw) for item in grouped.carriers[0].parents) == (
    (0, line_raw), (1, row_raw)
)
assert tuple((item.ordinal, item.raw) for item in grouped.carriers[1].events) == (
    (1, second_event_raw),
)
assert tuple((item.ordinal, item.raw) for item in grouped.carriers[1].parents) == (
    (2, second_line_raw), (3, second_row_raw)
)
assert not hasattr(grouped, 'completion') and not hasattr(grouped, 'manifest')
try:
    grouping_core.group_actual_inputs(event_raw + b'{', line_raw + row_raw)
except actual_core.ActualCarrierValidationError as error:
    assert error.code == 'SOURCE_SCHEMA_FAILURE'
    assert str(error) == 'SOURCE_SCHEMA_FAILURE'
else:
    raise AssertionError('malformed supplied tail accepted')

import tickwitness.domain.data_evidence.actual_spot_input_mapping as input_mapping
assert pathlib.Path(input_mapping.__file__).resolve().is_relative_to(venv.resolve())
assert not pathlib.Path(input_mapping.__file__).resolve().is_relative_to(checkout.resolve())
disconnect_raw = encoded({
    'schema':'tardis-bitmex-offline-disposition/v2', 'kind':'line',
    'origin':dict(second_group, row_index=None), 'status':'disconnect'
})
mapped_inputs = input_mapping.map_actual_inputs(
    event_raw, line_raw + row_raw + disconnect_raw,
    source_profile_semantics_id='authored.installed.control.v1', segment_before=4
)
assert len(mapped_inputs.grouping.carriers) == len(mapped_inputs.carrier_results) == 2
assert tuple(item.status for item in mapped_inputs.carrier_results) == (
    'MAPPED_CARRIER', 'MAPPED_CARRIER'
)
assert tuple(item.next_segment for item in mapped_inputs.carrier_results) == (4, 5)
assert mapped_inputs.next_segment == 5
assert mapped_inputs.grouping.carriers[0].events == (actual_core.DtoLine(0, event_raw),)
assert mapped_inputs.grouping.carriers[1].events == ()
assert mapped_inputs.grouping.carriers[1].parents == (
    actual_core.DtoLine(2, disconnect_raw),
)
first_draft = json.loads(mapped_inputs.carrier_results[0].draft_records[0])
assert first_draft['payload'] == {
    'variant':'book_batch', 'action':'partial', 'target_symbol':'XBT_USDT',
    'completeness':'COMPLETE_CARRIER', 'rows':[{
        'source_row_index':0, 'level_id':'19', 'side':'Buy',
        'price':{'numerator':'1','denominator':'2'},
        'price_state':'RECORDED_OR_SOURCE_RESOLVED',
        'quantity_btc':{'numerator':'3','denominator':'100000000'},
        'quantity_state':'RECORDED_OR_SOURCE_RESOLVED'
    }]
}
assert first_draft['source_rows'] == [{
    'source_event_ordinal':0, 'row_index':0,
    'event_sha256':hashlib.sha256(event_raw).hexdigest()
}]
assert first_draft['parent_disposition_refs'] == [{
    'file':'dispositions.jsonl', 'record_ordinal':ordinal,
    'record_sha256':hashlib.sha256(raw).hexdigest()
} for ordinal, raw in ((0,line_raw),(1,row_raw))]
assert json.loads(mapped_inputs.carrier_results[1].draft_records[0])['payload'] == {
    'variant':'segment_boundary', 'reason':'DISCONNECT', 'scope':'BOOK_AND_INSTRUMENT',
    'boundary_time_state':'UNKNOWN', 'state_effect':'INVALIDATE',
    'observed_from':'PARENT_DISPOSITION', 'new_segment_ordinal':5,
    'requires_actual_partial':True
}
assert [json.loads(item.carrier_link)['draft_record_indices']
        for item in mapped_inputs.carrier_results] == [[0], [0]]
assert json.loads(mapped_inputs.carrier_results[0].atom_links[0])['draft_record_index'] == 0
assert mapped_inputs.carrier_results[1].atom_links == ()
assert not hasattr(mapped_inputs, 'completion') and not hasattr(mapped_inputs, 'manifest')
"""
    script = "\n".join(
        [
            "import pathlib, sys",
            "import tickwitness",
            "from tickwitness.cli import main",
            "venv, checkout, inputs = map(pathlib.Path, sys.argv[1:])",
            "assert pathlib.Path(tickwitness.__file__).resolve().is_relative_to(venv.resolve())",
            "assert not any(pathlib.Path(p).resolve().is_relative_to(checkout.resolve()) "
            "for p in sys.path if p)",
            carrier_probe,
            "raise SystemExit(main(['inspect-spot-preflight', 'fixture.json', "
            "'--input-root', str(inputs)]))",
        ]
    )
    stdout = run(
        [str(python), "-I", "-c", script, str(environment), str(ROOT), str(inputs)], outside
    )
    assert command_count == 4
    assert time.monotonic() <= deadline
    assert stdout == inspect_spot_preflight(raw).canonical_bytes
    assert not stdout.endswith(b"\n")
    assert (inputs / "fixture.json").read_bytes() == raw
    with capsys.disabled():
        print(
            "SPOT_PREFLIGHT_INSTALLED_WHEEL_PASS commands=4 shared_seconds=120 offline=true "
            + "wheel_sha256="
            + hashlib.sha256(wheels[0].read_bytes()).hexdigest()
            + " receipt_sha256="
            + hashlib.sha256(stdout).hexdigest()
        )
