"""Request-only query call order, cached identities and absence of runtime authority."""

import builtins
import hashlib
import json
import socket
import sqlite3
import subprocess
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from spot_mapping_fixtures import disposition, encode_request, event, make_request
from spot_prefix_fixtures import book_event
from spot_prefix_fixtures import encode_request as encode_prefix_request
from spot_prefix_fixtures import make_request as make_prefix_request

import tickwitness.application.spot_prefix_query as application
import tickwitness.domain.data_evidence.spot_prefix_query as domain
from tickwitness.domain.data_evidence.spot_source_mapping import map_synthetic_spot_transcript

ROOT = Path(__file__).resolve().parents[2]


def request():
    return encode_request(
        make_request(
            events=[event()],
            parents=[disposition(), disposition("row", "applied", row=0)],
        )
    )


def test_frozen_contract_and_complete_receipt_identities():
    raw = request()
    result = application.query_synthetic_spot(raw, carrier_prefix=1, utc_ceiling_ns=0)
    document = result.document
    core = result.projection_document
    assert core == document["core"]
    assert core["projection"]["decision"] == "MODEL_AVAILABLE"
    assert core["projection"]["book_status"] == "READY"
    assert set(document) == {
        "format_id",
        "schema_version",
        "contract_sha256",
        "mapping_contract_sha256",
        "product_spot_contract_sha256",
        "source_role",
        "case_id",
        "input_fingerprints",
        "core",
    }
    mapped = map_synthetic_spot_transcript(raw)
    for name, original in (
        ("request", raw),
        ("observations", mapped.observations_bytes),
        ("crosswalk", mapped.crosswalk_bytes),
        ("manifest", mapped.manifest_bytes),
    ):
        assert document["input_fingerprints"][name] == {
            "bytes": len(original),
            "sha256": hashlib.sha256(original).hexdigest(),
        }
    assert result.inspection_id == hashlib.sha256(result.canonical_bytes).hexdigest()
    assert result.projection_id == core["projection_id"]
    assert (
        result.canonical_bytes
        == json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    )
    assert not result.canonical_bytes.endswith(b"\n")
    assert (
        hashlib.sha256(
            (ROOT / "research/contracts/synthetic-spot-prefix-query-v1.json").read_bytes()
        ).hexdigest()
        == domain.CONTRACT_SHA256
    )
    assert core["gates"]["M1"] == "DISABLED"
    assert core["gates"]["model"] == "PAUSED"
    assert core["gates"]["DataReady"] is False


def test_exact_single_mapping_core_and_independent_input_verification(monkeypatch):
    raw = request()
    calls = []
    mapper = application.map_synthetic_spot_transcript
    core = application.query_synthetic_spot_prefix
    verifier = domain.verify_synthetic_spot_bundle

    def observed_mapper(value):
        calls.append("map")
        return mapper(value)

    def observed_core(*args, **kwargs):
        calls.append("core")
        return core(*args, **kwargs)

    def observed_verifier(*args, **kwargs):
        calls.append("verify")
        return verifier(*args, **kwargs)

    monkeypatch.setattr(application, "map_synthetic_spot_transcript", observed_mapper)
    monkeypatch.setattr(application, "query_synthetic_spot_prefix", observed_core)
    monkeypatch.setattr(domain, "verify_synthetic_spot_bundle", observed_verifier)
    result = application.query_synthetic_spot(raw, carrier_prefix=1, utc_ceiling_ns=0)
    assert calls == ["map", "core", "verify"]
    original = result.canonical_bytes
    result.document["core"]["gates"]["M1"] = "ENABLED"
    result.projection_document["projection"]["book"]["levels"].clear()
    assert result.projection_document["gates"]["M1"] == "DISABLED"
    assert len(result.projection_document["projection"]["book"]["levels"]) == 1
    assert result.canonical_bytes == original
    assert calls == ["map", "core", "verify"]
    with pytest.raises(FrozenInstanceError):
        result.canonical_bytes = b"{}"
    with pytest.raises(TypeError):
        application.SpotPrefixQueryInspection(
            raw, carrier_prefix=1, utc_ceiling_ns=0, canonical_bytes=b"{}"
        )


@pytest.mark.parametrize(
    ("prefix", "ceiling", "code"),
    [
        (True, 0, "INVALID_CUTOFF_TYPE"),
        (1.0, 0, "INVALID_CUTOFF_TYPE"),
        (0, False, "INVALID_CUTOFF_TYPE"),
        (0, 1.5, "INVALID_CUTOFF_TYPE"),
        (0, 2**63, "UTC_RANGE"),
        (0, -(2**63) - 1, "UTC_RANGE"),
    ],
)
def test_grammar_precedes_mapping_even_for_malformed_bundle(monkeypatch, prefix, ceiling, code):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Invalid grammar acquired mapper authority")

    monkeypatch.setattr(application, "map_synthetic_spot_transcript", forbidden)
    with pytest.raises(domain.SpotPrefixQueryValidationError) as captured:
        application.query_synthetic_spot(b"{}", carrier_prefix=prefix, utc_ceiling_ns=ceiling)
    assert captured.value.code == code


@pytest.mark.parametrize("raw", [b"{}", b"\xff", b"[]", b"null"])
def test_old_mapper_refusal_has_new_sanitized_code(raw):
    with pytest.raises(domain.SpotPrefixQueryValidationError) as captured:
        application.query_synthetic_spot(raw, carrier_prefix=0, utc_ceiling_ns=0)
    assert captured.value.code == "INVALID_MAPPING_BUNDLE"
    assert str(captured.value) == "INVALID_MAPPING_BUNDLE at /"


def test_pure_service_acquires_no_file_process_network_database_or_worker(monkeypatch):
    raw = request()

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Synthetic query acquired runtime authority")

    for target, name in (
        (builtins, "open"),
        (Path, "open"),
        (subprocess, "Popen"),
        (socket, "socket"),
        (socket, "create_connection"),
        (sqlite3, "connect"),
    ):
        monkeypatch.setattr(target, name, forbidden)
    result = application.query_synthetic_spot(raw, carrier_prefix=1, utc_ceiling_ns=0)
    assert result.projection_document["gates"]["research_admission"] == "NOT_ADMITTED"


def test_outer_receipt_cap_is_whole_refusal(monkeypatch):
    receipt = application.query_synthetic_spot(request(), carrier_prefix=0, utc_ceiling_ns=0)
    size = len(receipt.canonical_bytes)
    monkeypatch.setattr(application, "MAX_RESULT_BYTES", size)
    same = application.query_synthetic_spot(request(), carrier_prefix=0, utc_ceiling_ns=0)
    assert same.canonical_bytes == receipt.canonical_bytes
    monkeypatch.setattr(application, "MAX_RESULT_BYTES", size - 1)
    with pytest.raises(domain.SpotPrefixQueryValidationError) as captured:
        application.query_synthetic_spot(request(), carrier_prefix=0, utc_ceiling_ns=0)
    assert captured.value.code == "OUTPUT_LIMIT"


def test_valid_complete_suffix_changes_receipt_but_preserves_whole_projection():
    first_raw = encode_prefix_request(make_prefix_request(events=[book_event("partial", 1, 1)]))
    second_raw = encode_prefix_request(
        make_prefix_request(events=[book_event("partial", 1, 1), book_event("partial", 2, 99)])
    )
    first = application.query_synthetic_spot(first_raw, carrier_prefix=1, utc_ceiling_ns=100)
    second = application.query_synthetic_spot(second_raw, carrier_prefix=1, utc_ceiling_ns=100)
    assert first.projection_document == second.projection_document
    assert first.projection_id == second.projection_id
    assert first.document["input_fingerprints"] != second.document["input_fingerprints"]
    assert first.inspection_id != second.inspection_id

    changed_raw = encode_prefix_request(
        make_prefix_request(events=[book_event("partial", 1, 1, size=0)])
    )
    changed = application.query_synthetic_spot(changed_raw, carrier_prefix=1, utc_ceiling_ns=100)
    assert changed.projection_id != first.projection_id
