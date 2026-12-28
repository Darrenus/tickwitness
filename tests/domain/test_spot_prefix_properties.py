"""Literal synthetic state oracles and complete-carrier metamorphic properties.

These tests do not generate an expected state by running a second reducer.
The old mapper supplies verified input observations, not an expected book.
"""

import copy
import hashlib
import json

import pytest
from spot_mapping_fixtures import disposition
from spot_prefix_fixtures import (
    book_event,
    clean_rows,
    encode_lines,
    encode_request,
    instrument_event,
    make_request,
    parents_for,
    rational,
)

from tickwitness.domain.data_evidence.spot_prefix_query import (
    SpotPrefixQueryValidationError,
    query_synthetic_spot_prefix,
)
from tickwitness.domain.data_evidence.spot_source_mapping import map_synthetic_spot_transcript
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    SpotSourceMappingValidationError,
)


def bundle(document=None):
    raw = encode_request(document)
    mapped = map_synthetic_spot_transcript(raw)
    return raw, mapped


def evaluate(document=None, *, prefix=6, ceiling=1000):
    raw, mapped = bundle(document)
    core = query_synthetic_spot_prefix(
        raw,
        mapped.observations_bytes,
        mapped.crosswalk_bytes,
        mapped.manifest_bytes,
        carrier_prefix=prefix,
        utc_ceiling_ns=ceiling,
    )
    return core, mapped


def literal_levels(projection):
    return [
        (row["level_id"], row["side"], row["price"], row["quantity_btc"])
        for row in projection["book"]["levels"]
    ]


@pytest.mark.parametrize(
    ("prefix", "expected"),
    [
        (
            1,
            [
                ("1", "Buy", rational(100), rational(1, 10000)),
                ("2", "Sell", rational(101), rational(1, 5000)),
            ],
        ),
        (
            2,
            [
                ("1", "Buy", rational(100), rational(1, 10000)),
                ("2", "Sell", rational(101), rational(1, 5000)),
                ("3", "Buy", rational(98), rational(1, 10000)),
            ],
        ),
        (
            3,
            [
                ("1", "Buy", rational(99), rational(3, 20000)),
                ("2", "Sell", rational(101), rational(1, 5000)),
                ("3", "Buy", rational(98), rational(1, 10000)),
            ],
        ),
        (
            4,
            [
                ("1", "Buy", rational(99), rational(3, 20000)),
                ("3", "Buy", rational(98), rational(1, 10000)),
            ],
        ),
        (
            5,
            [
                ("1", "Buy", rational(99), rational(3, 20000)),
                ("3", "Buy", rational(98), rational(1, 10000)),
            ],
        ),
        (
            6,
            [
                ("1", "Buy", rational(99), rational(3, 20000)),
                ("3", "Buy", rational(98), rational(1, 10000)),
            ],
        ),
    ],
)
def test_original_transcript_matches_literal_maps_and_last_write_lineage(prefix, expected):
    core, mapped = evaluate(prefix=prefix, ceiling=prefix * 100)
    value = core["projection"]
    assert value["decision"] == "MODEL_AVAILABLE"
    assert value["book_status"] == "READY"
    assert literal_levels(value) == expected
    observations = [json.loads(line) for line in mapped.observations_bytes.splitlines()]
    assert value["book"]["snapshot_observation_id"] == observations[0]["observation_id"]
    for row in value["book"]["levels"]:
        writer = (
            2 if row["level_id"] == "1" and prefix >= 3 else (1 if row["level_id"] == "3" else 0)
        )
        assert row["last_observation_id"] == observations[writer]["observation_id"]
        assert row["last_payload_row_index"] == (1 if row["level_id"] == "2" else 0)
    counts = value["accounting"]
    assert counts["carriers_selected"] == counts["carriers_scanned"] == prefix
    assert counts["book_batches_selected"] == counts["book_batches_applied"] == min(prefix, 4)
    assert len(value["transition_audit"]) == prefix
    assert value["findings"] == {"total": 0, "items": [], "truncated": False}
    if prefix < 5:
        assert value["last_instrument_observation"] is None
        assert value["observed_tombstone"] is None
    else:
        assert value["last_instrument_observation"] == observations[prefix - 1]
        assert value["observed_tombstone"] is (prefix == 6)
    assert core["gates"]["actual_historical_PIT"] == "NOT_QUALIFIED"
    assert core["gates"]["executable"] is False


@pytest.mark.parametrize("suffix_receive", [0, 100, 999999])
def test_valid_complete_suffix_preserves_whole_core_not_full_input_identity(suffix_receive):
    original = clean_rows()[:2]
    base = make_request(events=original)
    extended = make_request(
        events=[*original, book_event("partial", 2, 99, price="-1", receive_ns=suffix_receive)]
    )
    first, first_mapped = evaluate(base, prefix=1, ceiling=100)
    second, second_mapped = evaluate(extended, prefix=1, ceiling=100)
    assert first == second
    assert first["projection_id"] == second["projection_id"]
    assert first_mapped.request_sha256 != second_mapped.request_sha256
    assert first_mapped.manifest_bytes != second_mapped.manifest_bytes


def test_equal_receive_does_not_include_an_unselected_complete_carrier():
    events = [book_event("partial", 1, 1), book_event("insert", 2, 2, receive_ns=100)]
    document = make_request(events=events)
    first, _ = evaluate(document, prefix=1, ceiling=100)
    second, _ = evaluate(document, prefix=2, ceiling=100)
    assert [row["level_id"] for row in first["projection"]["book"]["levels"]] == ["1"]
    assert [row["level_id"] for row in second["projection"]["book"]["levels"]] == ["1", "2"]


def test_zero_signed_prices_same_price_ids_and_zero_quantity_are_not_order_filters():
    events = [
        book_event("partial", 1, 10, price="-2.5", size=0),
        book_event("partial", 1, 2, price="0", size=1, row=1),
        book_event("partial", 1, 3, price="0", size=2, row=2),
        book_event("update", 2, 2, price="-0.5", size=0),
    ]
    core, _ = evaluate(make_request(events=events), prefix=2)
    assert literal_levels(core["projection"]) == [
        ("2", "Buy", rational(-1, 2), rational(0)),
        ("3", "Buy", rational(0), rational(1, 50000000)),
        ("10", "Buy", rational(-5, 2), rational(0)),
    ]
    assert core["projection"]["decision"] == "MODEL_AVAILABLE"


def test_soft_atomic_failure_waits_then_a_complete_partial_restores_only_the_model():
    events = [
        book_event("partial", 1, 1),
        book_event("insert", 2, 3),
        book_event("insert", 2, 1, row=1),
        book_event("update", 3, 1),
        book_event("partial", 4, 9, price="-1", size=0),
    ]
    document = make_request(events=events)
    invalid, _ = evaluate(document, prefix=2)
    waiting, _ = evaluate(document, prefix=3)
    recovered, _ = evaluate(document, prefix=4)
    assert invalid["projection"]["book"] is None
    assert invalid["projection"]["book_status"] == "INVALIDATED"
    assert invalid["projection"]["accounting"]["book_batches_applied"] == 1
    assert waiting["projection"]["book_status"] == "INVALIDATED"
    assert waiting["projection"]["accounting"]["book_batches_soft_invalidated"] == 1
    assert waiting["projection"]["accounting"]["book_batches_waiting_for_partial"] == 1
    assert literal_levels(recovered["projection"]) == [("9", "Buy", rational(-1), rational(0))]
    assert recovered["projection"]["decision"] == "MODEL_AVAILABLE"


@pytest.mark.parametrize("side", ["Buy", "Sell"])
def test_same_batch_id_is_global_and_never_quietly_deduplicated(side):
    events = [book_event("partial", 1, 1), book_event("partial", 1, 1, side=side, row=1)]
    core, _ = evaluate(make_request(events=events), prefix=1)
    value = core["projection"]
    assert value["book_status"] == "INVALIDATED"
    assert value["book"] is None
    assert value["findings"]["items"] == [{"carrier_ordinal": 0, "code": "DUPLICATE_LEVEL_ID"}]


def test_explicit_delete_ignores_recorded_quantity_and_can_leave_known_empty_map():
    events = [book_event("partial", 1, 1), book_event("delete", 2, 1, size=98765)]
    core, mapped = evaluate(make_request(events=events), prefix=2)
    value = core["projection"]
    assert value["book_status"] == "READY"
    assert value["book"]["levels"] == []
    first = json.loads(mapped.observations_bytes.splitlines()[0])
    assert value["book"]["snapshot_observation_id"] == first["observation_id"]


@pytest.mark.parametrize(
    ("replacement", "expected_code"),
    [({"price": "99"}, "DELETE_PRICE_MISMATCH"), ({"side": "Sell"}, "SIDE_MISMATCH")],
)
def test_delete_requires_side_and_current_exact_price(replacement, expected_code):
    removal = book_event("delete", 2, 1)
    removal.update(replacement)
    core, _ = evaluate(make_request(events=[book_event("partial", 1, 1), removal]), prefix=2)
    assert core["projection"]["book"] is None
    assert core["projection"]["book_status"] == "INVALIDATED"
    assert core["projection"]["findings"]["items"][-1]["code"] == expected_code


def test_whole_instrument_record_replaces_missing_fields_and_survives_soft_book_failure():
    events = [
        book_event("partial", 1, 1),
        instrument_event(2),
        instrument_event(3, observed_fields={"symbol": "XBT_USDT", "minNotional": None}),
        book_event("update", 4, 99),
    ]
    core, mapped = evaluate(make_request(events=events), prefix=4)
    observations = [json.loads(line) for line in mapped.observations_bytes.splitlines()]
    value = core["projection"]
    assert value["book_status"] == "INVALIDATED"
    assert value["last_instrument_observation"] == observations[2]
    assert value["observed_tombstone"] is False
    assert len(value["last_instrument_observation"]["payload"]["rules"]) == 1
    rule = value["last_instrument_observation"]["payload"]["rules"][0]
    assert rule["name"] == "min_notional_USDT" and rule["value"] is None
    assert rule["effective_at_ns"] is None


def test_same_carrier_opaque_partial_is_atomic_and_a_later_snapshot_cannot_wash_it():
    events = [book_event("partial", 1, 1), book_event("partial", 2, 2)]
    parents = parents_for(events)
    parents[0]["uninterpreted_fields"] = ["original_opaque"]
    core, _ = evaluate(make_request(events=events, parents=parents), prefix=2)
    value = core["projection"]
    assert value["decision"] == "NOT_EVALUABLE" and value["book_status"] == "UNKNOWN"
    assert (
        value["book"] is value["last_instrument_observation"] is value["observed_tombstone"] is None
    )
    assert value["accounting"]["book_batches_applied"] == 0
    assert value["accounting"]["book_batches_suppressed_sticky"] == 2
    assert all(row["book_effect"] == "SUPPRESSED_STICKY" for row in value["transition_audit"])


def test_parent_only_control_does_not_hide_a_later_selected_known_future_receive():
    events = [book_event("partial", 2, 1)]
    parents = [disposition(line=1, uninterpreted_fields=["original_opaque"]), *parents_for(events)]
    with pytest.raises(SpotPrefixQueryValidationError) as caught:
        evaluate(make_request(events=events, parents=parents), prefix=2, ceiling=199)
    assert caught.value.code == "CUTOFF_CONFLICT"


@pytest.mark.parametrize("ceiling", [99, 100])
def test_zero_observation_rejected_carrier_remains_in_cursor_and_receive_prepass(ceiling):
    document = make_request(events=[book_event("partial", 1, 1, price="9" * 80)])
    if ceiling == 99:
        with pytest.raises(SpotPrefixQueryValidationError) as caught:
            evaluate(document, prefix=1, ceiling=ceiling)
        assert caught.value.code == "CUTOFF_CONFLICT"
    else:
        core, mapped = evaluate(document, prefix=1, ceiling=ceiling)
        assert mapped.observations_bytes == b""
        assert core["projection"]["accounting"]["rejected_carriers"] == 1
        assert core["projection"]["book_status"] == "UNKNOWN"
        assert core["projection"]["decision"] == "NOT_EVALUABLE"


def test_receive_regression_stays_unknown_after_later_clean_partial():
    events = [
        book_event("partial", 1, 1, receive_ns=300),
        book_event("partial", 2, 2, receive_ns=200),
        book_event("partial", 3, 3, receive_ns=400),
    ]
    core, _ = evaluate(make_request(events=events), prefix=3)
    assert core["projection"]["book_status"] == "UNKNOWN"
    assert core["projection"]["book"] is None
    assert any(
        row["code"] == "VENDOR_RECEIVE_REGRESSION"
        for row in core["projection"]["findings"]["items"]
    )


def test_empty_projection_has_no_tail_facts_but_still_verifies_all_four_inputs():
    core, mapped = evaluate(prefix=0, ceiling=-1)
    value = core["projection"]
    assert value["decision"] == value["book_status"] == "EMPTY"
    assert value["book"] is value["last_instrument_observation"] is None
    assert value["transition_audit"] == []
    assert all(number == 0 for number in value["accounting"].values())
    raw = encode_request()
    with pytest.raises(SpotPrefixQueryValidationError) as caught:
        query_synthetic_spot_prefix(
            raw,
            mapped.observations_bytes + b"{}\n",
            mapped.crosswalk_bytes,
            mapped.manifest_bytes,
            carrier_prefix=0,
            utc_ceiling_ns=-1,
        )
    assert caught.value.code == "INVALID_MAPPING_BUNDLE"


def test_projection_identity_is_canonical_and_outputs_share_no_mutable_gate_containers():
    first, _ = evaluate(prefix=4, ceiling=400)
    second, _ = evaluate(prefix=4, ceiling=400)
    unsigned = copy.deepcopy(first)
    projection_id = unsigned.pop("projection_id")
    canonical = json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()
    assert (
        projection_id
        == hashlib.sha256(
            b"tickwitness.synthetic-spot-prefix-projection-id.v1\n" + canonical
        ).hexdigest()
    )
    first["gates"]["M1"] = "MUTATED_ONLY_IN_TEST"
    first["projection"]["book"]["levels"].clear()
    assert second["gates"]["M1"] == "DISABLED"
    assert len(second["projection"]["book"]["levels"]) == 2


def test_valued_instrument_delete_is_outside_the_inherited_closed_source_shape():
    raw, mapped = bundle()
    document = json.loads(raw)
    events = [json.loads(line) for line in document["source_events_jsonl"].splitlines()]
    events[-1]["kind"] = "instrument"
    events[-1]["observed_fields"] = {"symbol": "XBT_USDT", "tickSize": "2"}
    document["source_events_jsonl"] = encode_lines(events)
    with pytest.raises(SpotSourceMappingValidationError):
        map_synthetic_spot_transcript(encode_request(document))
    with pytest.raises(SpotPrefixQueryValidationError) as caught:
        query_synthetic_spot_prefix(
            encode_request(document),
            mapped.observations_bytes,
            mapped.crosswalk_bytes,
            mapped.manifest_bytes,
            carrier_prefix=6,
            utc_ceiling_ns=600,
        )
    assert caught.value.code == "INVALID_MAPPING_BUNDLE"
