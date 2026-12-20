"""The unit use case reads real sealed evidence and acquires no execution authority."""

import hashlib
import json
import sqlite3
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import cast
from unittest.mock import Mock

import pytest

from tickwitness.application.datasets import import_events
from tickwitness.application.unit_inspection import DatasetUnitInspection, inspect_dataset_units
from tickwitness.domain.data_evidence.events import normalize_events
from tickwitness.domain.data_evidence.units import (
    UnitInspectionValidationError,
    build_unit_declaration,
)
from tickwitness.infrastructure.local_dataset_store import (
    DatasetNotFoundError,
    DatasetStoreError,
    LocalDatasetStore,
)


def declaration(**changes: object) -> bytes:
    return json.dumps(
        {
            "format_id": "tickwitness.unit-declaration.v1",
            "schema_version": 1,
            "instrument": "BTC-USDT",
            "base_currency": "BTC",
            "quote_currency": "USDT",
            "price_increment": "0.005",
            "quantity_increment": "0.0001",
            "base_unit": "0.00000001",
            "quote_unit": "0.00000001",
            **changes,
        }
    ).encode()


def fixture() -> bytes:
    common: dict[str, object] = {
        "schema_version": 1,
        "source": "original-synthetic",
        "instrument": "BTC-USDT",
        "session": "read-only-unit-example",
        "event_time_ns": 100,
        "receive_time_ns": 101,
    }
    records = [
        {
            **common,
            "type": "snapshot",
            "capture_seq": 1,
            "last_sequence": 1,
            "bids": [[3, 1], [1, 2]],
            "asks": [[5, 3]],
        },
        {
            **common,
            "type": "delta",
            "capture_seq": 2,
            "first_sequence": 2,
            "last_sequence": 2,
            "bids": [[3, 0]],
            "asks": [[5, 2]],
        },
        {
            **common,
            "type": "trade",
            "capture_seq": 3,
            "trade_id": "units-trade-1",
            "price_ticks": 2,
            "quantity_lots": 1,
            "aggressor_side": "buy",
        },
    ]
    return b"".join(json.dumps(row).encode() + b"\n" for row in records)


def canonical(document: dict[str, object]) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def protected(root: Path) -> tuple[dict[str, bytes], list[tuple[object, ...]]]:
    objects = {
        str(path.relative_to(root)): path.read_bytes()
        for directory in ("objects", "manifests")
        for path in (root / directory).rglob("*")
        if path.is_file()
    }
    connection = sqlite3.connect((root / "catalog.sqlite3").as_uri() + "?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT dataset_id, manifest_sha256, sealed FROM datasets ORDER BY dataset_id"
        ).fetchall()
    finally:
        connection.close()
    return objects, rows


def test_real_store_receipt_binds_normalized_data_and_leaves_protected_records_unchanged(
    tmp_path: Path,
) -> None:
    root = tmp_path / "store"
    imported = import_events(fixture(), lambda: LocalDatasetStore(root))
    before = protected(root)
    reader = LocalDatasetStore(root, create=False)
    calls: list[tuple[str, object]] = []

    class OnlyReader:
        def get(self, dataset_id: str):
            calls.append(("get", dataset_id))
            return reader.get(dataset_id)

        def read_normalized(self, dataset_id: str, *, max_bytes: int = 0) -> bytes:
            calls.append(("read", max_bytes))
            return reader.read_normalized(dataset_id, max_bytes=max_bytes)

        def publish(self, *args, **kwargs):
            raise AssertionError("Inspection cannot publish")

    factory = Mock(return_value=OnlyReader())
    result = inspect_dataset_units(imported.dataset_id, declaration(), datasets_factory=factory)
    factory.assert_called_once_with()
    assert calls == [("get", imported.dataset_id), ("read", 8 * 1024 * 1024)]
    document = result.document
    assert document["dataset_id"] == imported.dataset_id
    assert (
        document["data_sha256"]
        == hashlib.sha256(reader.read_normalized(imported.dataset_id)).hexdigest()
    )
    assert document["declaration_id"] == build_unit_declaration(declaration()).declaration_id
    assert document["format_id"] == "tickwitness.dataset-unit-inspection.v1"
    assert (
        document["status"],
        document["record_count"],
        document["amount_item_count"],
        document["scalar_check_count"],
        document["finding_count"],
    ) == ("representable", 3, 6, 12, 0)
    assert document["unit_basis"] == "caller_declared"
    for flag in (
        "source_metadata_verified",
        "clock_accuracy_verified",
        "order_rules_verified",
        "funding_verified",
        "fees_verified",
        "native_conversion_verified",
        "replay_qualified",
    ):
        assert document[flag] is False
    assert result.canonical_bytes == canonical(document)
    assert len(result.canonical_bytes) <= 128 * 1024
    assert protected(root) == before


def test_negative_result_is_a_complete_detached_immutable_receipt(tmp_path: Path) -> None:
    root = tmp_path / "store"
    imported = import_events(fixture(), lambda: LocalDatasetStore(root))
    before = protected(root)
    result = inspect_dataset_units(
        imported.dataset_id,
        declaration(base_unit="0.001"),
        datasets_factory=lambda: LocalDatasetStore(root, create=False),
    )
    original = result.canonical_bytes
    document = result.document
    assert document["status"] == "not_representable"
    assert document["finding_count"] == 5
    sample = cast("list[dict[str, object]]", document["findings"])
    assert all(f["measure"] == "base_quantity" for f in sample)
    cast("dict[str, object]", document["declaration"])["instrument"] = "MUTATED"
    sample[0]["reason"] = "MUTATED"
    sample.clear()
    assert result.canonical_bytes == original
    assert result.document["finding_count"] == 5
    assert len(cast("list[object]", result.document["findings"])) == 5
    with pytest.raises(FrozenInstanceError):
        result.canonical_bytes = b"{}"
    assert protected(root) == before


@pytest.mark.parametrize("identity", ["a" * 63, "A" * 64, "../store", "", True, None])
def test_invalid_dataset_identity_refuses_before_reader_construction(identity: str) -> None:
    factory = Mock(side_effect=AssertionError("No reader is authorized"))
    with pytest.raises(UnitInspectionValidationError):
        inspect_dataset_units(identity, declaration(), datasets_factory=factory)
    factory.assert_not_called()


@pytest.mark.parametrize(
    "raw_request",
    [
        b"{}",
        b"[]",
        b"\xff",
        b'{"schema_version":NaN}',
        b'{"schema_version":1,"schema_version":1}',
        b" " * 32_769,
    ],
)
def test_complete_declaration_validation_precedes_any_store_io(raw_request: bytes) -> None:
    factory = Mock(side_effect=AssertionError("No reader is authorized"))
    with pytest.raises(UnitInspectionValidationError):
        inspect_dataset_units("a" * 64, raw_request, datasets_factory=factory)
    factory.assert_not_called()


@pytest.mark.parametrize(
    "field,value", [("record_count", True), ("record_count", 1.0), ("unexpected", True)]
)
def test_complete_typed_quality_report_must_match_stored_normalized_bytes(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    store = LocalDatasetStore(tmp_path / "store")
    raw = fixture()
    normalized = normalize_events(raw)
    forged = store.publish(raw, normalized.normalized_bytes, {**normalized.report, field: value})
    with pytest.raises(UnitInspectionValidationError, match="report"):
        inspect_dataset_units(forged.dataset_id, declaration(), datasets_factory=lambda: store)


def test_quarantined_data_cannot_be_arithmetically_promoted(tmp_path: Path) -> None:
    rows = [json.loads(line) for line in fixture().splitlines()]
    rows[1].update(first_sequence=3, last_sequence=3)
    raw = b"".join(canonical(row) + b"\n" for row in rows)
    store = LocalDatasetStore(tmp_path / "store")
    imported = import_events(raw, lambda: store)
    assert imported.report["quality_status"] == "quarantined"
    with pytest.raises(UnitInspectionValidationError, match="Quarantined"):
        inspect_dataset_units(imported.dataset_id, declaration(), datasets_factory=lambda: store)


def test_corrupt_closure_and_missing_store_keep_existing_store_errors(tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    with pytest.raises(DatasetNotFoundError):
        inspect_dataset_units(
            "a" * 64,
            declaration(),
            datasets_factory=lambda: LocalDatasetStore(missing, create=False),
        )
    assert not missing.exists()
    root = tmp_path / "store"
    imported = import_events(fixture(), lambda: LocalDatasetStore(root))
    objects = cast("dict[str, dict[str, object]]", imported.manifest["objects"])
    (root / cast("str", objects["normalized"]["ref"])).write_bytes(b"corrupted\n")
    with pytest.raises(DatasetStoreError):
        inspect_dataset_units(
            imported.dataset_id,
            declaration(),
            datasets_factory=lambda: LocalDatasetStore(root, create=False),
        )


def test_incomplete_or_oversized_reader_cannot_return_a_partial_success(tmp_path: Path) -> None:
    store = LocalDatasetStore(tmp_path / "store")
    imported = import_events(fixture(), lambda: store)
    for data in (b'{"partial":', b"x" * (8 * 1024 * 1024 + 1)):

        class BrokenReader:
            def get(self, dataset_id: str):
                return store.get(dataset_id)

            def read_normalized(self, dataset_id: str, *, max_bytes: int, payload=data) -> bytes:
                assert max_bytes == 8 * 1024 * 1024
                return payload

        with pytest.raises(UnitInspectionValidationError):
            inspect_dataset_units(imported.dataset_id, declaration(), datasets_factory=BrokenReader)


@pytest.mark.parametrize(
    "mutation",
    [
        "authority",
        "unknown",
        "count",
        "boolean",
        "truncation",
        "identity",
        "declaration",
        "ratio",
        "reason",
        "order",
        "event",
    ],
)
def test_direct_receipt_construction_cannot_forge_authority_or_false_arithmetic(
    tmp_path: Path,
    mutation: str,
) -> None:
    store = LocalDatasetStore(tmp_path / "store")
    imported = import_events(fixture(), lambda: store)
    result = inspect_dataset_units(
        imported.dataset_id, declaration(base_unit="0.001"), datasets_factory=lambda: store
    )
    document = result.document
    sample = cast("list[dict[str, object]]", document["findings"])
    if mutation == "authority":
        document["replay_qualified"] = True
    elif mutation == "unknown":
        document["engine"] = "not-a-handle"
    elif mutation == "count":
        document["scalar_check_count"] = 13
    elif mutation == "boolean":
        document["record_count"] = True
    elif mutation == "truncation":
        document["findings_sample_truncated"] = True
    elif mutation == "identity":
        document["declaration_id"] = "0" * 64
    elif mutation == "declaration":
        cast("dict[str, object]", document["declaration"])["base_unit"] = "0.0010"
    elif mutation == "ratio":
        sample[0].update(unit_ratio_numerator="2", unit_ratio_denominator="20")
    elif mutation == "reason":
        sample[0]["reason"] = "units_out_of_range"
    elif mutation == "order":
        sample.reverse()
    else:
        sample[0]["event_type"] = "trade"
    with pytest.raises(UnitInspectionValidationError):
        DatasetUnitInspection(canonical(document))


def test_cold_import_and_inspection_have_no_infrastructure_native_network_or_child_path(
    tmp_path: Path,
) -> None:
    code = r"""
import importlib.abc
import json
import socket
import subprocess
import sys
from types import SimpleNamespace
attempts = []
class NoInfrastructure(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(("nautilus_trader", "tickwitness.infrastructure")):
            attempts.append(fullname)
            raise AssertionError("Infrastructure/native import is outside the unit use case")
sys.meta_path.insert(0, NoInfrastructure())
def forbidden(*args, **kwargs):
    raise AssertionError("A unit inspection cannot start a process or network request")
subprocess.Popen = forbidden
socket.socket = forbidden
from tickwitness.application.unit_inspection import inspect_dataset_units
from tickwitness.domain.data_evidence.events import normalize_events
record = {"schema_version":1,"type":"trade","source":"original-synthetic",
          "instrument":"BTC-USDT","session":"cold-unit-only","capture_seq":1,
          "event_time_ns":1,"receive_time_ns":2,"trade_id":"t1","price_ticks":1,
          "quantity_lots":1,"aggressor_side":"buy"}
validated = normalize_events(json.dumps(record).encode() + b"\n")
identity = "a" * 64
class OnlyReader:
    def get(self, dataset_id):
        return SimpleNamespace(dataset_id=identity,
            manifest={"format_id":"tickwitness.normalized-events.v1"}, report=validated.report)
    def read_normalized(self, dataset_id, *, max_bytes):
        assert max_bytes == 8 * 1024 * 1024
        return validated.normalized_bytes
request = {"schema_version":1,"format_id":"tickwitness.unit-declaration.v1",
           "instrument":"BTC-USDT","base_currency":"BTC","quote_currency":"USDT",
           "price_increment":"1","quantity_increment":"1","base_unit":"1","quote_unit":"1"}
result = inspect_dataset_units(identity, json.dumps(request).encode(), datasets_factory=OnlyReader)
assert result.document["status"] == "representable"
assert result.document["replay_qualified"] is False
assert not attempts
blocked_prefixes = ("nautilus_trader", "tickwitness.infrastructure")
assert not any(name.startswith(blocked_prefixes) for name in sys.modules)
print(json.dumps({"native_or_infrastructure_import_attempts":attempts,"result":"PASS"}))
"""
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {
        "native_or_infrastructure_import_attempts": [],
        "result": "PASS",
    }
