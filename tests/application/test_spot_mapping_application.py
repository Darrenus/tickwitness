"""Cached application bytes, immutable views and separation from runtime authority."""

import builtins
import hashlib
import json
import socket
import sqlite3
import subprocess
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

import tickwitness.application.spot_source_mapping as application
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    CONTRACT_SHA256,
    SpotSourceMappingValidationError,
)
from tickwitness.domain.data_evidence.spot_source_mapping_verify import verify_synthetic_spot_bundle

ROOT = Path(__file__).resolve().parents[2]


def fixture():
    return (ROOT / "examples/spot-source-mapping.synthetic.json").read_bytes()


def test_original_fixture_derives_six_variants_and_independently_verifies():
    raw = fixture()
    result = application.derive_synthetic_spot(raw)
    document = result.document
    assert document["format_id"] == "tickwitness.synthetic-spot-source-derivation.v1"
    assert document["contract_sha256"] == CONTRACT_SHA256
    assert set(document) == {
        "format_id",
        "schema_version",
        "contract_sha256",
        "product_spot_contract_sha256",
        "request_sha256",
        "observations_jsonl",
        "crosswalk_jsonl",
        "manifest_json",
    }
    assert document["request_sha256"] == hashlib.sha256(raw).hexdigest()
    assert document["observations_jsonl"].encode() == result.observations_bytes
    assert document["crosswalk_jsonl"].encode() == result.crosswalk_bytes
    assert document["manifest_json"].encode() == result.manifest_bytes
    assert result.manifest_bytes.endswith(b"\n")
    assert not result.canonical_bytes.endswith(b"\n")
    assert result.mapping_id == hashlib.sha256(result.canonical_bytes).hexdigest()
    verified = verify_synthetic_spot_bundle(
        raw, result.observations_bytes, result.crosswalk_bytes, result.manifest_bytes
    )
    assert verified.manifest_bytes == result.manifest_bytes
    assert {json.loads(row)["kind"] for row in result.observations_bytes.splitlines()} == {
        "book_batch",
        "new_trade",
        "historical_trade_seed",
        "instrument_rule",
        "source_control",
        "segment_boundary",
    }
    assert result.manifest_document["outcome"] == "FULL_MAPPED"
    assert result.manifest_document["accounting"]["observations"] == 8
    assert result.manifest_document["gates"]["M1"] == "DISABLED"
    assert result.manifest_document["gates"]["model"] == "PAUSED"
    assert result.manifest_document["gates"]["original_budget_reset"] is False
    assert (
        hashlib.sha256(
            (ROOT / "research/contracts/synthetic-spot-source-mapping-v1.json").read_bytes()
        ).hexdigest()
        == CONTRACT_SHA256
    )


def test_only_one_domain_call_and_detached_views(monkeypatch):
    raw = fixture()
    actual = application.map_synthetic_spot_transcript
    calls = []

    def observed(request):
        calls.append(request)
        return actual(request)

    monkeypatch.setattr(application, "map_synthetic_spot_transcript", observed)
    result = application.SpotObservationMapping(raw)
    original = result.canonical_bytes
    assert calls == [raw]

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Cached view repeated mapping")

    monkeypatch.setattr(application, "map_synthetic_spot_transcript", forbidden)
    result.document["observations_jsonl"] = "forged"
    result.manifest_document["gates"]["M1"] = "ENABLED"
    assert result.manifest_document["gates"]["M1"] == "DISABLED"
    assert result.document["observations_jsonl"] != "forged"
    assert result.canonical_bytes == original
    assert calls == [raw]
    for name in ("canonical_bytes", "observations_bytes", "crosswalk_bytes", "manifest_bytes"):
        with pytest.raises(FrozenInstanceError):
            setattr(result, name, b"forged")
    with pytest.raises(TypeError):
        application.SpotObservationMapping(raw, canonical_bytes=b"{}")


def test_domain_derivation_requires_no_file_process_network_or_database(monkeypatch):
    raw = fixture()

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Synthetic derivation acquired runtime authority")

    for target, name in (
        (builtins, "open"),
        (Path, "open"),
        (subprocess, "Popen"),
        (socket, "socket"),
        (socket, "create_connection"),
        (sqlite3, "connect"),
    ):
        monkeypatch.setattr(target, name, forbidden)
    result = application.derive_synthetic_spot(raw)
    assert result.manifest_document["gates"]["research_admission"] == "NOT_ADMITTED"
    verified = verify_synthetic_spot_bundle(
        raw, result.observations_bytes, result.crosswalk_bytes, result.manifest_bytes
    )
    assert verified.request_sha256 == result.request_sha256


@pytest.mark.parametrize("raw", [b"{}", b"\xff", b"[]", b"null"])
def test_bad_request_never_produces_a_trusted_result(raw):
    with pytest.raises(SpotSourceMappingValidationError):
        application.derive_synthetic_spot(raw)
