"""Independent bundle correspondence, including attackers who rehash changed data."""

import copy
import hashlib
import itertools
import json
from dataclasses import FrozenInstanceError

import pytest
from spot_mapping_fixtures import (
    disposition,
    encode_request,
    event,
    make_request,
    parent_rows,
    rational,
    source_rows,
)

from tickwitness.domain.data_evidence import spot_source_mapping
from tickwitness.domain.data_evidence.spot_source_mapping import map_synthetic_spot_transcript
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    SpotSourceMappingValidationError,
)
from tickwitness.domain.data_evidence.spot_source_mapping_verify import (
    SyntheticSpotBundle,
    verify_synthetic_spot_bundle,
)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def jsonl(rows):
    return b"".join(canonical(row) + b"\n" for row in rows)


def initial(request=None):
    raw = encode_request() if request is None else encode_request(request)
    result = map_synthetic_spot_transcript(raw)
    return raw, result.observations_bytes, result.crosswalk_bytes, result.manifest_bytes


def unpack(observations, crosswalk, manifest):
    return (
        [json.loads(line) for line in observations.splitlines()],
        [json.loads(line) for line in crosswalk.splitlines()],
        json.loads(manifest),
    )


def rehash(rows, links, manifest):
    """Make ordinary hash-only checks pass, without changing the original source."""
    remap = {}
    for row in rows:
        old = row.pop("observation_id")
        new = hashlib.sha256(
            b"tickwitness.synthetic-spot-observation-id.v1\n" + canonical(row)
        ).hexdigest()
        row["observation_id"] = new
        remap[old] = new
    for link in links:
        if link["observation_id"] is not None:
            link["observation_id"] = remap.get(link["observation_id"], link["observation_id"])
    for carrier in manifest["carrier_inventory"]:
        carrier["mapped_observation_ids"] = [
            remap.get(value, value) for value in carrier["mapped_observation_ids"]
        ]
    observation_raw, crosswalk_raw = jsonl(rows), jsonl(links)
    for name, raw, count in (
        ("observations", observation_raw, len(rows)),
        ("crosswalk", crosswalk_raw, len(links)),
    ):
        manifest["outputs"][name] = {
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "records": count,
        }
    return observation_raw, crosswalk_raw, canonical(manifest) + b"\n"


def test_independent_verifier_returns_exact_immutable_original_artifacts_and_request_identity():
    raw, observations, links, manifest = initial()
    result = verify_synthetic_spot_bundle(raw, observations, links, manifest)
    assert result.request_sha256 == hashlib.sha256(raw).hexdigest()
    assert result.observations_bytes == observations
    assert result.crosswalk_bytes == links
    assert result.manifest_bytes == manifest
    result.manifest_document["gates"]["DataReady"] = True
    assert result.manifest_document["gates"]["DataReady"] is False
    with pytest.raises(FrozenInstanceError):
        result._manifest = b"forged"
    with pytest.raises(SpotSourceMappingValidationError):
        SyntheticSpotBundle()


def test_verifier_has_no_hidden_call_to_mapper(monkeypatch):
    args = initial()

    def forbidden(_request):
        raise AssertionError("independent verifier invoked the mapper")

    monkeypatch.setattr(spot_source_mapping, "map_synthetic_spot_transcript", forbidden)
    verified = verify_synthetic_spot_bundle(*args)
    assert verified.manifest_document["outcome"] == "FULL_MAPPED"


@pytest.mark.parametrize(
    "target",
    [
        "book_price",
        "book_qty",
        "book_level_id",
        "book_row_index",
        "book_order",
        "trade_seed_role",
        "trade_id",
        "trade_scope",
        "trade_quantity",
        "rule_value",
        "rule_effective",
        "factor_relabel",
        "instrument_delete",
        "opaque_scope",
        "opaque_noop",
        "boundary_time",
        "boundary_bootstrap",
        "native_time",
        "knowledge",
        "parent_ref",
        "source_ref",
        "source_carrier",
        "extra_payload",
        "actual_namespace",
    ],
)
def test_recomputed_hashes_and_ids_cannot_authenticate_tampered_source_correspondence(target):
    raw, observation_raw, link_raw, manifest_raw = initial()
    rows, links, manifest = unpack(observation_raw, link_raw, manifest_raw)
    if target == "book_price":
        rows[0]["payload"]["rows"][0]["price"]["numerator"] = "99"
    elif target == "book_qty":
        rows[0]["payload"]["rows"][0]["quantity_btc"]["numerator"] = "99"
    elif target == "book_level_id":
        rows[0]["payload"]["rows"][0]["level_id"] = "99"
    elif target == "book_row_index":
        rows[0]["payload"]["rows"][1]["source_row_index"] = 1
    elif target == "book_order":
        rows[0]["payload"]["rows"].reverse()
    elif target == "trade_seed_role":
        rows[2]["payload"]["trade_role"] = "INSERT"
    elif target == "trade_id":
        rows[3]["payload"]["trade_id"] = "newly-invented-id"
    elif target == "trade_scope":
        rows[3]["payload"]["trade_id_scope"] = "globally-unique-native-id"
    elif target == "trade_quantity":
        rows[3]["payload"]["quantity_btc"]["numerator"] = "77"
    elif target == "rule_value":
        rows[4]["payload"]["rules"][0]["value"]["numerator"] = "77"
    elif target == "rule_effective":
        rows[4]["payload"]["rules"][0]["effective_at_ns"] = "0"
    elif target == "factor_relabel":
        rows[4]["payload"]["rules"][3]["name"] = "native_amount_BTC_multiplier"
    elif target == "instrument_delete":
        rows[5]["payload"]["current_scope_validity"] = "KNOWN_VALID"
    elif target == "opaque_scope":
        rows[6]["payload"]["scope"] = "BOOK"
    elif target == "opaque_noop":
        rows[6]["payload"]["state_effect"] = "NO_OP"
    elif target == "boundary_time":
        rows[-1]["clocks"]["receive_utc_ns"] = "0"
    elif target == "boundary_bootstrap":
        rows[-1]["payload"]["requires_actual_partial"] = False
    elif target == "native_time":
        rows[0]["clocks"]["native_rows"][1]["timestamp_ns"] = "2"
    elif target == "knowledge":
        rows[4]["knowledge"]["rule_asof_coverage"] = "EVIDENCE_QUALIFIED"
    elif target == "parent_ref":
        rows[0]["parent_disposition_refs"][1]["record_ordinal"] = 2
    elif target == "source_ref":
        rows[0]["source_rows"][0]["event_sha256"] = "b" * 64
    elif target == "source_carrier":
        rows[0]["source_group"]["line_sha256"] = "b" * 64
    elif target == "extra_payload":
        rows[0]["payload"]["trusted"] = True
    else:
        rows[0]["format_id"] = "tickwitness.spot-observations.v1"
    artifacts = rehash(rows, links, manifest)
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        verify_synthetic_spot_bundle(raw, *artifacts)
    assert caught.value.code == "INVALID_BUNDLE"
    assert "invented" not in str(caught.value)


@pytest.mark.parametrize(
    "target",
    [
        "drop",
        "extra",
        "duplicate",
        "ordinal",
        "class",
        "payload_index",
        "flags",
        "price_lexeme",
        "observed_fields",
        "rejection",
    ],
)
def test_rehashed_crosswalk_must_match_every_original_occurrence_and_recorded_flag(target):
    raw, observation_raw, link_raw, manifest_raw = initial()
    rows, links, manifest = unpack(observation_raw, link_raw, manifest_raw)
    if target == "drop":
        links.pop()
    elif target == "extra":
        links.append(copy.deepcopy(links[-1]))
        manifest["accounting"]["crosswalk_records"] = 7
    elif target == "duplicate":
        links[1] = copy.deepcopy(links[0])
    elif target == "ordinal":
        links[0]["source_event_ordinal"] = 1
    elif target == "class":
        links[2]["class"] = "MAPPED_NEW_TRADE"
    elif target == "payload_index":
        links[1]["payload_row_index"] = 0
    elif target == "flags":
        links[3]["source_flags"]["conflicting_trade_id"] = False
    elif target == "price_lexeme":
        links[0]["source_lexemes"]["price_lexeme"] = "0.5"
    elif target == "observed_fields":
        links[4]["source_lexemes"]["observed_fields"].pop("minOrderQty")
    else:
        links[0]["class"] = "REJECTED_WITH_REASON"
        links[0]["rejection_reason"] = "PRODUCT_RATIONAL_LIMIT"
        links[0]["observation_id"] = None
        links[0]["payload_row_index"] = None
    with pytest.raises(SpotSourceMappingValidationError):
        verify_synthetic_spot_bundle(raw, *rehash(rows, links, manifest))


@pytest.mark.parametrize(
    "target",
    [
        "gate",
        "bool_type",
        "counts",
        "carrier",
        "parent_inventory",
        "input_hash",
        "input_count",
        "request",
        "outcome",
        "samples",
        "extra",
    ],
)
def test_manifest_counts_identity_source_inventory_and_gates_are_not_trusted(target):
    raw, observations, links, manifest_raw = initial()
    manifest = json.loads(manifest_raw)
    if target == "gate":
        manifest["gates"]["DataReady"] = True
    elif target == "bool_type":
        manifest["gates"]["executable"] = 0
    elif target == "counts":
        manifest["accounting"]["source_events"] = 7
    elif target == "carrier":
        manifest["carrier_inventory"].pop()
    elif target == "parent_inventory":
        manifest["carrier_inventory"][0]["parent_rows"][0]["record_ordinal"] = 99
    elif target == "input_hash":
        manifest["inputs"]["source_events"]["sha256"] = "0" * 64
    elif target == "input_count":
        manifest["inputs"]["parent_dispositions"]["records"] = 13
    elif target == "request":
        manifest["request_sha256"] = "0" * 64
    elif target == "outcome":
        manifest["outcome"] = "COMPLETE_ACCOUNTED_WITH_REJECTIONS"
    elif target == "samples":
        manifest["rejections"]["samples"].append(
            {"carrier_ordinal": 0, "code": "PRODUCT_RATIONAL_LIMIT"}
        )
    else:
        manifest["caller_validated"] = True
    with pytest.raises(SpotSourceMappingValidationError):
        verify_synthetic_spot_bundle(raw, observations, links, canonical(manifest) + b"\n")


def test_forged_full_mapping_cannot_hide_real_whole_book_product_rejection():
    events = source_rows()
    events[1]["price"] = "9" * 80
    request = make_request(events=events)
    raw, observations, links, manifest_raw = initial(request)
    verified = verify_synthetic_spot_bundle(raw, observations, links, manifest_raw)
    assert verified.manifest_document["accounting"]["rejected_events"] == 2
    manifest = json.loads(manifest_raw)
    manifest["outcome"] = "FULL_MAPPED"
    with pytest.raises(SpotSourceMappingValidationError):
        verify_synthetic_spot_bundle(raw, observations, links, canonical(manifest) + b"\n")


FAULTS_IN_PRIORITY_ORDER = {
    "INVALID_UTC_CALENDAR": {
        "exchange_timestamp": "1970-02-30T00:00:00Z",
        "exchange_timestamp_ns": "0",
    },
    "UTC_NS_MISMATCH": {
        "exchange_transact_time": "1970-01-01T00:00:00Z",
        "exchange_transact_time_ns": "1",
    },
    "UTC_OUT_OF_RANGE": {
        "exchange_timestamp": "2262-04-11T23:47:16.854775808Z",
        "exchange_timestamp_ns": "9223372036854775808",
    },
    "CARRIER_RECEIVE_TIME_MISMATCH": {
        "receive_timestamp": "1970-01-01T00:00:00.000000001Z",
        "receive_timestamp_ns": "1",
    },
    "PRIMARY_TIME_MISMATCH": {"exchange_primary_time_field": "timestamp"},
    "PRODUCT_RATIONAL_LIMIT": {"price": "9" * 80},
    "NONPOSITIVE_TRADE_PRICE": {"price": "0"},
    "NONPOSITIVE_TRADE_QUANTITY": {
        "native_size": "0",
        "quantity_btc": rational(0),
        "order_lot_ratio": rational(0),
        "order_grid_integral": True,
    },
}


@pytest.mark.parametrize("first,second", list(itertools.pairwise(FAULTS_IN_PRIORITY_ORDER)))
def test_first_reason_in_the_fixed_order_rejects_all_rows_of_a_carrier(first, second):
    """The row with the later reason comes first, so the row order cannot decide."""
    events = [event("trade", "insert", row=index) for index in range(2)]
    events[0].update(FAULTS_IN_PRIORITY_ORDER[second])
    events[1].update(FAULTS_IN_PRIORITY_ORDER[first])
    parents = [disposition(), *(disposition("row", "applied", row=index) for index in range(2))]
    raw, observations, links, manifest = initial(make_request(events=events, parents=parents))
    rows, crosswalk, report = unpack(observations, links, manifest)
    assert rows == []
    assert [link["rejection_reason"] for link in crosswalk] == [first, first]
    assert report["rejections"]["samples"] == [{"carrier_ordinal": 0, "code": first}]
    verify_synthetic_spot_bundle(raw, observations, links, manifest)


def test_empty_observations_are_valid_only_when_source_rejections_and_parents_justify_them():
    document = make_request(
        events=[event(price="9" * 80)],
        parents=[disposition(), disposition("row", "applied", row=0)],
    )
    raw, observations, links, manifest = initial(document)
    assert observations == b""
    result = verify_synthetic_spot_bundle(raw, observations, links, manifest)
    assert result.manifest_document["outcome"] == "COMPLETE_ACCOUNTED_WITH_REJECTIONS"
    original = initial()
    with pytest.raises(SpotSourceMappingValidationError):
        verify_synthetic_spot_bundle(original[0], b"", original[2], original[3])


@pytest.mark.parametrize("artifact", ["observations", "crosswalk", "manifest"])
@pytest.mark.parametrize(
    "mutation", ["space", "missing_lf", "duplicate_key", "blank_line", "wrong_type"]
)
def test_reader_enforces_original_canonical_framing_and_byte_types(artifact, mutation):
    args = list(initial())
    index = {"observations": 1, "crosswalk": 2, "manifest": 3}[artifact]
    raw = args[index]
    if mutation == "space":
        args[index] = b" " + raw
    elif mutation == "missing_lf":
        args[index] = raw[:-1]
    elif mutation == "duplicate_key":
        args[index] = raw.replace(b"{", b'{"format_id":"forged",', 1)
    elif mutation == "blank_line":
        args[index] = raw + b"\n"
    else:
        args[index] = raw.decode()
    with pytest.raises(SpotSourceMappingValidationError):
        verify_synthetic_spot_bundle(*args)


@pytest.mark.parametrize("artifact", ["observations", "crosswalk"])
@pytest.mark.parametrize(
    "old,new",
    [(b":", b": "), (b"{", b'{"case_id":"other",')],
    ids=["space", "repeated_key"],
)
def test_rehashed_lines_must_still_be_canonical_json(artifact, old, new):
    raw, observations, links, manifest_raw = initial()
    streams = {"observations": observations, "crosswalk": links}
    changed = streams[artifact] = streams[artifact].replace(old, new, 1)
    manifest = json.loads(manifest_raw)
    manifest["outputs"][artifact].update(
        bytes=len(changed), sha256=hashlib.sha256(changed).hexdigest()
    )
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        verify_synthetic_spot_bundle(raw, *streams.values(), canonical(manifest) + b"\n")
    assert caught.value.code == "INVALID_BUNDLE"


def test_deeply_nested_manifest_is_refused_before_the_json_parser_reads_it(monkeypatch):
    raw, observations, links, _ = initial()
    parse = json.loads

    def shallow_only(text, **options):
        assert "[" * 17 not in text, "the JSON parser got a text that is nested too deeply"
        return parse(text, **options)

    monkeypatch.setattr(json, "loads", shallow_only)
    nested = b'{"a":' + b"[" * 17 + b"]" * 17 + b"}\n"
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        verify_synthetic_spot_bundle(raw, observations, links, nested)
    assert caught.value.code == "INVALID_BUNDLE"


def test_verifier_rejects_output_bound_before_parsing_arbitrary_output_bytes():
    raw, _, crosswalk, manifest = initial()
    with pytest.raises(SpotSourceMappingValidationError):
        verify_synthetic_spot_bundle(raw, b"x" * 1048577, crosswalk, manifest)


def test_same_bundle_cannot_be_accepted_against_a_changed_original_source_or_case():
    raw, observations, links, manifest = initial()
    request = json.loads(raw)
    request["case_id"] = "different_original_case"
    with pytest.raises(SpotSourceMappingValidationError):
        verify_synthetic_spot_bundle(encode_request(request), observations, links, manifest)


def test_legal_unknown_parent_reasons_are_counted_without_becoming_filtered_or_applied():
    parents = parent_rows()
    parents[2]["status"] = "another_synthetic_reason"
    args = initial(make_request(parents=parents))
    result = verify_synthetic_spot_bundle(*args)
    assert result.manifest_document["accounting"]["other_reason_rows"] == 1
    assert result.manifest_document["accounting"]["applied_rows"] == 6
