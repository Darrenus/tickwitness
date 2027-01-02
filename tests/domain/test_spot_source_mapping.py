"""Carrier mapping outcomes, real source accounting and representation boundaries."""

import copy
import hashlib
import json
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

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
from tickwitness.domain.data_evidence.spot_source_mapping import (
    CONTRACT_SHA256,
    SyntheticSpotDerivation,
    map_synthetic_spot_transcript,
)
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    SpotSourceMappingValidationError,
)


def decoded(raw: bytes) -> list[dict[str, Any]]:
    return [json.loads(line) for line in raw.splitlines()]


def mapped(events=None, parents=None):
    request = encode_request(make_request(events=events, parents=parents))
    return request, map_synthetic_spot_transcript(request)


def test_actual_six_variants_are_emitted_with_complete_independent_counts():
    request, result = mapped()
    rows, links = decoded(result.observations_bytes), decoded(result.crosswalk_bytes)
    report = result.manifest_document
    assert len(rows) == 8
    assert [row["kind"] for row in rows] == [
        "book_batch",
        "source_control",
        "historical_trade_seed",
        "new_trade",
        "instrument_rule",
        "instrument_rule",
        "source_control",
        "segment_boundary",
    ]
    assert len(links) == 6
    assert report["outcome"] == "FULL_MAPPED"
    counts = report["accounting"]
    assert counts == {
        "source_events": 6,
        "mapped_events": 6,
        "rejected_events": 0,
        "crosswalk_records": 6,
        "observations": 8,
        "parent_dispositions": 14,
        "parent_lines": 7,
        "parent_rows": 7,
        "applied_rows": 6,
        "filtered_rows": 1,
        "unsupported_rows": 0,
        "atomic_not_applied_rows": 0,
        "other_reason_rows": 0,
        "book_batch": 1,
        "new_trade": 1,
        "historical_trade_seed": 1,
        "instrument_rule": 2,
        "source_control": 2,
        "segment_boundary": 1,
    }
    assert result.request_sha256 == hashlib.sha256(request).hexdigest()
    for key, raw in (
        ("observations", result.observations_bytes),
        ("crosswalk", result.crosswalk_bytes),
    ):
        assert report["outputs"][key]["bytes"] == len(raw)
        assert report["outputs"][key]["sha256"] == hashlib.sha256(raw).hexdigest()
    profile = (
        Path(__file__).resolve().parents[2]
        / "research/contracts/synthetic-spot-source-mapping-v1.json"
    )
    profile_raw = profile.read_bytes()
    assert hashlib.sha256(profile_raw).hexdigest() == CONTRACT_SHA256
    expected = json.loads(profile_raw)["manifest"]["gates"]
    assert report["gates"].keys() == expected.keys()
    for name, value in expected.items():
        assert type(report["gates"][name]) is type(value)
        assert report["gates"][name] == value


def test_book_partial_is_one_batch_and_keeps_row_gap_repeated_id_signed_price_and_native_times():
    _, result = mapped()
    book = decoded(result.observations_bytes)[0]
    levels = book["payload"]["rows"]
    assert [row["source_row_index"] for row in levels] == [0, 2]
    assert [row["level_id"] for row in levels] == ["7", "7"]
    assert levels[1]["price"] == {"numerator": "-5", "denominator": "2"}
    assert levels[1]["quantity_btc"] == rational(1, 100000000)
    assert [row["primary_ns"] for row in book["clocks"]["native_rows"]] == [None, "1"]
    assert book["clocks"]["receive_utc_ns"] == "0"
    assert [ref["record_ordinal"] for ref in book["parent_disposition_refs"]] == [0, 1, 3]
    assert [row["row_index"] for row in book["source_rows"]] == [0, 2]
    links = decoded(result.crosswalk_bytes)
    assert links[0]["observation_id"] == links[1]["observation_id"]
    assert links[1]["payload_row_index"] == 1
    assert links[1]["row_index"] == 2
    assert links[0]["source_lexemes"]["price_lexeme"] == "0.500"


def test_source_hashes_use_original_line_including_lf_and_not_reserialization():
    original = make_request()
    text = original["source_events_jsonl"]
    first, rest = text.split("\n", 1)
    original["source_events_jsonl"] = " " + first + " \n" + rest
    request = encode_request(original)
    result = map_synthetic_spot_transcript(request)
    link = decoded(result.crosswalk_bytes)[0]
    assert link["event_sha256"] == hashlib.sha256((" " + first + " \n").encode()).hexdigest()
    baseline = map_synthetic_spot_transcript(encode_request())
    assert link["event_sha256"] != decoded(baseline.crosswalk_bytes)[0]["event_sha256"]
    assert (
        decoded(result.observations_bytes)[0]["observation_id"]
        != decoded(baseline.observations_bytes)[0]["observation_id"]
    )


def test_trade_seed_insert_and_recorded_conflicts_remain_distinct_occurrences():
    _, result = mapped()
    rows, links = decoded(result.observations_bytes), decoded(result.crosswalk_bytes)
    seed, insert = rows[2], rows[3]
    assert seed["payload"]["trade_id"] == insert["payload"]["trade_id"]
    assert seed["payload"]["trade_role"] == "PARTIAL_SEED"
    assert insert["payload"]["trade_role"] == "INSERT"
    assert seed["payload"]["trade_id_scope"] != insert["payload"]["trade_id_scope"]
    assert links[3]["source_flags"] == {"duplicate_trade_id": True, "conflicting_trade_id": True}
    assert links[2]["source_flags"] == {"duplicate_trade_id": False, "conflicting_trade_id": False}
    assert links[3]["class"] == "MAPPED_NEW_TRADE"


def test_recorded_duplicate_without_conflict_keeps_both_flags_as_recorded():
    events = source_rows()
    events[3]["conflicting_trade_id"] = False
    _, result = mapped(events)
    assert decoded(result.crosswalk_bytes)[3]["source_flags"] == {
        "duplicate_trade_id": True,
        "conflicting_trade_id": False,
    }


def test_instrument_rules_preserve_null_zero_negative_and_lexemes_without_asof_invention():
    _, result = mapped()
    rows, links = decoded(result.observations_bytes), decoded(result.crosswalk_bytes)
    rules = rows[4]["payload"]["rules"]
    assert [r["name"] for r in rules] == [
        "price_tick_USDT_per_BTC",
        "order_lot_BTC",
        "order_minimum_BTC",
        "source_underlying_to_position_multiplier",
        "min_notional_USDT",
    ]
    assert rules[1]["value"] == rational(1, 10000)
    assert rules[2]["value"] is None and rules[2]["knowledge"] == "UNKNOWN"
    assert rules[3]["value"] == rational(0)
    assert rules[4]["value"] == rational(-1)
    assert all(r["effective_at_ns"] is None and r["effective_coverage"] == "UNKNOWN" for r in rules)
    assert links[4]["source_lexemes"]["observed_fields"] == source_rows()[4]["observed_fields"]
    assert rows[5]["payload"]["source_action"] == "delete"
    assert rows[5]["payload"]["rules"] == []
    assert rows[5]["payload"]["current_scope_validity"] == "UNKNOWN"


def test_order_lot_and_order_minimum_are_scaled_from_native_amounts_to_btc():
    events = source_rows()
    events[4]["observed_fields"].update(lotSize="-2500", minOrderQty="20000")
    _, result = mapped(events)
    rules = {
        rule["name"]: rule["value"]
        for rule in decoded(result.observations_bytes)[4]["payload"]["rules"]
    }
    assert rules["order_lot_BTC"] == rational(-1, 40000)
    assert rules["order_minimum_BTC"] == rational(1, 5000)


@pytest.mark.parametrize(
    "price,size", [("0", 0), ("-0.50", 1), ("0.25", 1), ("0.5", 1), ("2e-3", 3)]
)
def test_observation_mapping_does_not_apply_price_orderlot_or_settlement_filters(price, size):
    events = [event(size=size, price=price)]
    parents = [disposition(), disposition("row", "applied", row=0)]
    _, result = mapped(events, parents)
    assert result.manifest_document["outcome"] == "FULL_MAPPED"
    row = decoded(result.observations_bytes)[0]
    assert row["payload"]["rows"][0]["quantity_btc"] == rational(size, 100000000)


def test_opaque_union_and_disconnect_with_nonapplied_row_emit_control_then_boundary():
    parents = parent_rows()
    parents[-1:] = [
        disposition(status="disconnect", line=7),
        disposition("row", "unsupported", line=7, row=0),
    ]
    parents[0]["uninterpreted_fields"] = ["alpha"]
    parents[2]["uninterpreted_fields"] = ["beta"]
    _, result = mapped(parents=parents)
    rows = decoded(result.observations_bytes)
    assert rows[1]["payload"]["uninterpreted_field_names"] == ["alpha", "beta"]
    assert [row["kind"] for row in rows[-2:]] == ["source_control", "segment_boundary"]
    assert [row["source_group"]["line_number"] for row in rows[-2:]] == [7, 7]
    for row in (rows[1], rows[-2], rows[-1]):
        assert row["clocks"]["receive_utc_ns"] is None
        assert row["clocks"]["receive_time_state"] == "UNKNOWN"
        assert row["source_rows"] == []
    assert rows[-1]["payload"]["requires_actual_partial"] is True
    assert rows[-1]["payload"]["new_segment_ordinal"] == 1


def test_every_retained_disconnect_starts_the_next_segment():
    parents = [*parent_rows(), disposition(status="disconnect", line=8)]
    _, result = mapped(parents=parents)
    assert [
        row["payload"]["new_segment_ordinal"]
        for row in decoded(result.observations_bytes)
        if row["kind"] == "segment_boundary"
    ] == [1, 2]


@pytest.mark.parametrize("status", ["control", "unsupported", "rejected", "parsed"])
def test_parent_only_opaque_carriers_are_retained_without_inferred_state_effect(status):
    parents = parent_rows()
    parents[-2] = disposition(status=status, line=6)
    _, result = mapped(parents=parents)
    control = decoded(result.observations_bytes)[-2]
    assert control["kind"] == "source_control"
    assert control["payload"]["parent_status"] == status
    assert control["payload"]["state_effect"] == "UNKNOWN"
    assert control["payload"]["recorded_table"] is None
    assert control["payload"]["recorded_action"] is None


def test_complete_carrier_suffix_keeps_all_prefix_record_and_crosswalk_bytes():
    raw, before = mapped()
    events, parents = source_rows(), parent_rows()
    events.append(event("trade", "insert", line=8, price="2"))
    parents.extend([disposition(line=8), disposition("row", "applied", line=8, row=0)])
    new_raw, after = mapped(events, parents)
    assert raw != new_raw
    assert after.observations_bytes.startswith(before.observations_bytes)
    assert after.crosswalk_bytes.startswith(before.crosswalk_bytes)
    assert after.manifest_bytes != before.manifest_bytes


def change_product(events, name):
    if name == "INVALID_UTC_CALENDAR":
        events[0]["receive_timestamp"] = "1970-02-30T00:00:00Z"
    elif name == "UTC_NS_MISMATCH":
        events[0]["receive_timestamp_ns"] = "1"
    elif name == "UTC_OUT_OF_RANGE":
        for row in events[:2]:
            row["receive_timestamp"] = "0001-01-01T00:00:00Z"
            row["receive_timestamp_ns"] = "-62135596800000000000"
    elif name == "CARRIER_RECEIVE_TIME_MISMATCH":
        events[1]["receive_timestamp"] = "1970-01-01T00:00:00.000000001Z"
        events[1]["receive_timestamp_ns"] = "1"
    elif name == "PRIMARY_TIME_MISMATCH":
        events[0]["exchange_primary_time_field"] = "timestamp"
    elif name == "PRODUCT_RATIONAL_LIMIT":
        events[1]["price"] = "9" * 80
    elif name == "NONPOSITIVE_TRADE_PRICE":
        events[2]["price"] = "0"
    else:
        events[2].update(
            native_size="0",
            quantity_btc=rational(0),
            order_lot_ratio=rational(0),
            order_grid_integral=True,
        )


@pytest.mark.parametrize(
    "code",
    [
        "INVALID_UTC_CALENDAR",
        "UTC_NS_MISMATCH",
        "UTC_OUT_OF_RANGE",
        "CARRIER_RECEIVE_TIME_MISMATCH",
        "PRIMARY_TIME_MISMATCH",
        "PRODUCT_RATIONAL_LIMIT",
        "NONPOSITIVE_TRADE_PRICE",
        "NONPOSITIVE_TRADE_QUANTITY",
    ],
)
def test_known_product_failure_rejects_whole_carrier_but_preserves_complete_accounting(code):
    events = source_rows()
    change_product(events, code)
    _, result = mapped(events)
    report, links = result.manifest_document, decoded(result.crosswalk_bytes)
    assert report["outcome"] == "COMPLETE_ACCOUNTED_WITH_REJECTIONS"
    assert report["accounting"]["source_events"] == report["accounting"]["crosswalk_records"] == 6
    rejected = [row for row in links if row["class"] == "REJECTED_WITH_REASON"]
    assert len(rejected) == (1 if code.startswith("NONPOSITIVE") else 2)
    assert all(
        row["rejection_reason"] == code
        and row["observation_id"] is None
        and row["payload_row_index"] is None
        for row in rejected
    )
    assert len(links) == 6
    assert report["gates"]["DataReady"] is False


def test_product_numbers_may_use_all_256_bits_but_not_257():
    # 2**256 is the smallest number that needs 257 bits.
    largest = "115792089237316195423570985008687907853269984665640564039457584007913129639935"
    too_large = "115792089237316195423570985008687907853269984665640564039457584007913129639936"
    parents = [disposition(), disposition("row", "applied", row=0)]
    _, result = mapped([event(price=largest)], parents)
    book = decoded(result.observations_bytes)[0]
    assert book["payload"]["rows"][0]["price"] == {"numerator": largest, "denominator": "1"}
    _, result = mapped([event(price=too_large)], parents)
    assert result.manifest_document["rejections"]["samples"] == [
        {"carrier_ordinal": 0, "code": "PRODUCT_RATIONAL_LIMIT"}
    ]


def test_one_bad_last_book_row_never_leaves_a_half_snapshot_or_adopted_crosswalk():
    events = source_rows()
    events[1]["price"] = "9" * 80
    _, result = mapped(events)
    assert not any(row["kind"] == "book_batch" for row in decoded(result.observations_bytes))
    first, second = decoded(result.crosswalk_bytes)[:2]
    assert first["class"] == second["class"] == "REJECTED_WITH_REASON"
    assert second["source_lexemes"]["price_lexeme"] == "9" * 80
    assert first["rejection_reason"] == second["rejection_reason"]


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("tickSize", "9" * 80, "PRODUCT_RATIONAL_LIMIT"),
        ("timestamp", "1970-02-30T00:00:00Z", "INVALID_UTC_CALENDAR"),
    ],
)
def test_instrument_representation_failure_retains_original_fields_without_inventing_a_control(
    field, value, reason
):
    events = source_rows()
    events[4]["observed_fields"][field] = value
    _, result = mapped(events)
    links = decoded(result.crosswalk_bytes)
    assert links[4]["class"] == "REJECTED_WITH_REASON"
    assert links[4]["rejection_reason"] == reason
    assert links[4]["source_lexemes"]["observed_fields"][field] == value
    assert result.manifest_document["accounting"]["source_control"] == 2
    assert result.manifest_document["accounting"]["instrument_rule"] == 1


def test_missing_rule_is_not_backfilled_and_present_null_remains_an_unknown_observation():
    events = source_rows()
    events[4]["observed_fields"].pop("lotSize")
    _, result = mapped(events)
    rules = decoded(result.observations_bytes)[4]["payload"]["rules"]
    assert "order_lot_BTC" not in {rule["name"] for rule in rules}
    minimum = next(rule for rule in rules if rule["name"] == "order_minimum_BTC")
    assert minimum["value"] is None and minimum["knowledge"] == "UNKNOWN"
    original_fields = decoded(result.crosswalk_bytes)[4]["source_lexemes"]["observed_fields"]
    assert "lotSize" not in original_fields
    assert "minOrderQty" in original_fields and original_fields["minOrderQty"] is None


def test_all_rejected_without_opaque_evidence_has_an_empty_observation_stream():
    row = event(price="9" * 80)
    _, result = mapped([row], [disposition(), disposition("row", "applied", row=0)])
    assert result.observations_bytes == b""
    assert len(decoded(result.crosswalk_bytes)) == 1
    assert result.manifest_document["accounting"]["observations"] == 0
    assert result.manifest_document["outcome"] == "COMPLETE_ACCOUNTED_WITH_REJECTIONS"


def test_rejection_priority_is_global_not_dependent_on_which_book_row_failed_first():
    events = source_rows()
    events[0]["price"] = "9" * 80
    events[1]["exchange_timestamp"] = "1970-02-30T00:00:00Z"
    events[1]["exchange_timestamp_ns"] = "1"
    _, result = mapped(events)
    assert result.manifest_document["rejections"]["samples"][0]["code"] == "INVALID_UTC_CALENDAR"


@pytest.mark.parametrize(
    "mode", ["missing_ns", "missing_lexeme", "wrong_primary", "invalid_with_valid_transact"]
)
def test_native_pair_errors_are_product_group_refusals_without_fallback_or_imputation(mode):
    events = source_rows()
    row = events[0]
    if mode == "missing_ns":
        row["exchange_timestamp"] = "1970-01-01T00:00:00Z"
    elif mode == "missing_lexeme":
        row["exchange_timestamp_ns"] = "0"
    elif mode == "wrong_primary":
        row["exchange_primary_time_field"] = "transactTime"
    else:
        row.update(
            exchange_timestamp="1970-02-30T00:00:00Z",
            exchange_timestamp_ns="0",
            exchange_transact_time="1970-01-01T00:00:00Z",
            exchange_transact_time_ns="0",
        )
    _, result = mapped(events)
    assert result.manifest_document["outcome"] == "COMPLETE_ACCOUNTED_WITH_REJECTIONS"
    assert all(
        row["class"] == "REJECTED_WITH_REASON" for row in decoded(result.crosswalk_bytes)[:2]
    )


def test_rejected_sample_cap_retains_exact_counts_without_truncating_source_accounting():
    events = [event(line=i, price="9" * 80) for i in range(1, 34)]
    parents = [
        row
        for i in range(1, 34)
        for row in (disposition(line=i), disposition("row", "applied", line=i, row=0))
    ]
    _, result = mapped(events, parents)
    rejection = result.manifest_document["rejections"]
    assert rejection["carriers"] == rejection["source_events"] == 33
    assert len(rejection["samples"]) == 32
    assert rejection["truncated"] is True
    assert result.observations_bytes == b""
    assert len(decoded(result.crosswalk_bytes)) == 33


@pytest.mark.parametrize(
    "mode",
    [
        "duplicate_parent",
        "row_gap",
        "row_before_parent",
        "missing_applied",
        "nonapplied_event",
        "unmatched_applied",
        "event_reorder",
        "event_duplicate",
        "mixed_kind",
        "mixed_action",
        "overlapping_carrier",
        "raw_hash_change",
        "coordinate_conflict",
        "carrier_reappearance",
    ],
)
def test_source_topology_failures_refuse_whole_input_and_do_not_return_partial_artifacts(mode):
    events, parents = source_rows(), parent_rows()
    if mode == "duplicate_parent":
        parents.insert(1, copy.deepcopy(parents[0]))
    elif mode == "row_gap":
        parents[2]["origin"]["row_index"] = 9
    elif mode == "row_before_parent":
        parents[0], parents[1] = parents[1], parents[0]
    elif mode == "missing_applied":
        parents.pop(3)
    elif mode == "nonapplied_event":
        parents[1]["status"] = "filtered_symbol"
    elif mode == "unmatched_applied":
        parents[2]["status"] = "applied"
    elif mode == "event_reorder":
        events[0], events[2] = events[2], events[0]
    elif mode == "event_duplicate":
        events.insert(1, copy.deepcopy(events[0]))
    elif mode == "mixed_kind":
        events[1] = event("trade", "partial", line=1, row=2)
    elif mode == "mixed_action":
        events[1]["action"] = "update"
    elif mode == "overlapping_carrier":
        parents[4]["origin"]["byte_offset"] = 1
    elif mode == "raw_hash_change":
        parents[4]["origin"]["raw_sha256"] = "b" * 64
    elif mode == "coordinate_conflict":
        events[0]["origin"]["line_sha256"] = "b" * 64
    else:
        parents.append(copy.deepcopy(parents[0]))
    with pytest.raises(SpotSourceMappingValidationError):
        mapped(events, parents)


@pytest.mark.parametrize(
    "field,value",
    [
        ("quantity_btc", rational(3, 10000)),
        ("order_lot_ratio", rational(3)),
        ("order_grid_integral", True),
    ],
)
def test_source_unit_relation_mismatch_is_not_a_product_rejection(field, value):
    events = source_rows()
    events[0][field] = value
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        mapped(events)
    assert caught.value.code == "SOURCE_RELATION"


def test_artifacts_may_fill_the_combined_limit_but_not_pass_it(monkeypatch):
    assert spot_source_mapping._MAX_ARTIFACT_BYTES == 1048576
    _, result = mapped()
    size = sum(
        len(raw)
        for raw in (result.observations_bytes, result.crosswalk_bytes, result.manifest_bytes)
    )
    monkeypatch.setattr(spot_source_mapping, "_MAX_ARTIFACT_BYTES", size)
    assert mapped()[1] == result
    monkeypatch.setattr(spot_source_mapping, "_MAX_ARTIFACT_BYTES", size - 1)
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        mapped()
    assert caught.value.code == "OUTPUT_LIMIT"


def test_unexamined_malformed_tail_never_yields_a_partial_source_manifest():
    request = make_request()
    request["source_events_jsonl"] += '{"schema":"bad"}\n'
    with pytest.raises(SpotSourceMappingValidationError):
        map_synthetic_spot_transcript(encode_request(request))


def test_original_nonapplied_status_gets_its_reserved_bucket_not_other_reason():
    parents = parent_rows()
    parents[2]["status"] = "not_applied_atomic_message"
    _, result = mapped(parents=parents)
    report = result.manifest_document
    assert report["accounting"]["atomic_not_applied_rows"] == 1
    assert report["accounting"]["other_reason_rows"] == 0


def test_immutable_artifacts_and_deep_copy_manifest_cannot_be_replaced_by_caller_reports():
    _, result = mapped()
    before = result.manifest_bytes
    result.manifest_document["gates"]["DataReady"] = True
    assert result.manifest_bytes == before
    assert result.manifest_document["gates"]["DataReady"] is False
    with pytest.raises(FrozenInstanceError):
        result._manifest = b"forged"
    with pytest.raises(SpotSourceMappingValidationError):
        SyntheticSpotDerivation()
