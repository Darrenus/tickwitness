"""Actual unit-inspection CLI, shipped example and preservation boundaries."""

import builtins
import importlib
import json
import runpy
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tickwitness.cli import main
from tickwitness.infrastructure.local_dataset_store import LocalDatasetStore

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples/dataset-units"


def import_original(tmp_path, capsys):
    assert (
        main(
            [
                "import-events",
                "events.jsonl",
                "--input-root",
                str(FIXTURES),
                "--store",
                str(tmp_path / "store"),
                "--id-only",
            ]
        )
        == 0
    )
    return capsys.readouterr().out.strip()


def inspect_args(tmp_path, dataset, name="units.json", *, root=FIXTURES):
    return [
        "inspect-dataset-units",
        dataset,
        name,
        "--input-root",
        str(root),
        "--store",
        str(tmp_path / "store"),
    ]


def forbid_runtime(monkeypatch):
    original_import, original_module = builtins.__import__, importlib.import_module

    def import_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Unit inspection attempted a native import")
        return original_import(name, *args, **kwargs)

    def module_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Unit inspection attempted a native module")
        return original_module(name, *args, **kwargs)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Unit inspection attempted a process or network operation")

    monkeypatch.setattr(builtins, "__import__", import_guard)
    monkeypatch.setattr(importlib, "import_module", module_guard)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)


def test_actual_cli_positive_negative_and_immutable_dataset(tmp_path, capsys, monkeypatch):
    dataset = import_original(tmp_path, capsys)
    store = LocalDatasetStore(tmp_path / "store", create=False)
    before = store.read_normalized(dataset)
    manifest = store.get(dataset).manifest
    forbid_runtime(monkeypatch)
    assert main(inspect_args(tmp_path, dataset)) == 0
    positive = json.loads(capsys.readouterr().out)
    assert positive["dataset_id"] == dataset
    assert positive["status"] == "representable"
    assert positive["record_count"] == 3
    assert positive["amount_item_count"] == 6
    assert positive["scalar_check_count"] == 12
    assert positive["finding_count"] == 0
    negative = json.loads((FIXTURES / "units.json").read_text())
    negative["base_unit"] = "0.001"
    (tmp_path / "negative.json").write_text(json.dumps(negative))
    assert main(inspect_args(tmp_path, dataset, "negative.json", root=tmp_path)) == 0
    inexact = json.loads(capsys.readouterr().out)
    assert inexact["status"] == "not_representable"
    assert inexact["finding_count"] == 5
    assert not inexact["findings_sample_truncated"]
    assert inexact["declaration_id"] != positive["declaration_id"]
    for result in (positive, inexact):
        assert result["unit_basis"] == "caller_declared"
        for key in (
            "source_metadata_verified",
            "clock_accuracy_verified",
            "order_rules_verified",
            "funding_verified",
            "fees_verified",
            "native_conversion_verified",
            "replay_qualified",
        ):
            assert result[key] is False
    assert store.read_normalized(dataset) == before
    assert store.get(dataset).manifest == manifest


@pytest.mark.parametrize(
    "mutation", ["unknown", "bool", "float", "duplicate", "subpath", "symlink"]
)
def test_invalid_cli_request_never_creates_missing_store(tmp_path, capsys, mutation):
    request = (FIXTURES / "units.json").read_text()
    name = "units.json"
    if mutation in ("unknown", "bool", "float"):
        document = json.loads(request)
        if mutation == "unknown":
            document["native_ready"] = True
        elif mutation == "bool":
            document["schema_version"] = True
        else:
            document["price_increment"] = 0.005
        request = json.dumps(document)
    elif mutation == "duplicate":
        request = request.replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1')
    elif mutation == "subpath":
        name = "../units.json"
    (tmp_path / "units.json").write_text(request)
    if mutation == "symlink":
        (tmp_path / "link.json").symlink_to(tmp_path / "units.json")
        name = "link.json"
    assert main(inspect_args(tmp_path, "0" * 64, name, root=tmp_path)) == 2
    observed = capsys.readouterr()
    assert observed.out == ""
    assert json.loads(observed.err)["error"]["code"] == (
        "unsafe_input" if mutation in ("subpath", "symlink") else "invalid_unit_inspection"
    )
    assert not (tmp_path / "store").exists()


def test_valid_request_missing_store_keeps_existing_not_found_code(tmp_path, capsys):
    assert main(inspect_args(tmp_path, "0" * 64)) == 4
    observed = capsys.readouterr()
    assert observed.out == ""
    assert json.loads(observed.err)["error"]["code"] == "dataset_not_found"
    assert not (tmp_path / "store").exists()


def test_shipped_example_actual_main_runs_without_native_process_or_network(
    tmp_path, capsys, monkeypatch
):
    forbid_runtime(monkeypatch)
    example = ROOT / "examples/inspect_dataset_units.py"
    monkeypatch.setattr(sys, "argv", [str(example), "--work-dir", str(tmp_path / "example")])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(example), run_name="__main__")
    assert stopped.value.code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["protected_bytes_unchanged"] is True
    assert result["positive"]["status"] == "representable"
    assert result["inexact"]["finding_count"] == 5
    for name in ("units.json.receipt.json", "inexact-units.json.receipt.json"):
        assert json.loads((tmp_path / "example" / name).read_text())["replay_qualified"] is False


def test_shipped_example_refuses_existing_workspace_before_any_store_write(
    tmp_path, capsys, monkeypatch
):
    marker = tmp_path / "keep.bin"
    marker.write_bytes(b"original-protected-bytes")
    example = ROOT / "examples/inspect_dataset_units.py"
    monkeypatch.setattr(sys, "argv", [str(example), "--work-dir", str(tmp_path)])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(example), run_name="__main__")
    assert stopped.value.code == 2
    assert marker.read_bytes() == b"original-protected-bytes"
    assert set(tmp_path.iterdir()) == {marker}
    assert "error" in json.loads(capsys.readouterr().out)
