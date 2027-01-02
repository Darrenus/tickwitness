"""Literal bounded-book oracles over independently verified original synthetic carriers."""

import copy
import hashlib
import json
from pathlib import Path

import pytest
from spot_mapping_fixtures import (
    CONTRACT_SHA256,
    PRODUCT_SPOT_CONTRACT_SHA256,
    disposition,
    event,
)
from spot_prefix_fixtures import (
    book_event,
    encode_request,
    instrument_event,
    make_request,
    parents_for,
    rational,
    timed,
)

from tickwitness.domain.data_evidence import spot_prefix_query as domain
from tickwitness.domain.data_evidence.spot_source_mapping import (
    map_synthetic_spot_transcript,
)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def mapped(events=None, parents=None):
    request = encode_request(make_request(events=events, parents=parents))
    bundle = map_synthetic_spot_transcript(request)
    return request, bundle


def evaluate(events=None, parents=None, *, prefix=None, ceiling=1_000_000):
    request, bundle = mapped(events, parents)
    selected = len(bundle.manifest_document["carrier_inventory"]) if prefix is None else prefix
    core = domain.query_synthetic_spot_prefix(
        request,
        bundle.observations_bytes,
        bundle.crosswalk_bytes,
        bundle.manifest_bytes,
        carrier_prefix=selected,
        utc_ceiling_ns=ceiling,
    )
    return core, bundle


def projected(events=None, parents=None, **cutoffs):
    return evaluate(events, parents, **cutoffs)[0]["projection"]


def records(bundle):
    return [json.loads(line) for line in bundle.observations_bytes.splitlines()]


def level(identity, side, price, quantity, observation, index):
    return {
        "level_id": str(identity),
        "side": side,
        "price": rational(price),
        "quantity_btc": rational(quantity, 100_000_000),
        "last_observation_id": observation,
        "last_payload_row_index": index,
    }


def assert_conserved(projection):
    counts = projection["accounting"]
    assert counts["carriers_selected"] == counts["carriers_scanned"]
    assert counts["observations_selected"] == sum(
        counts[key]
        for key in (
            "book_batches_selected",
            "instrument_observations_selected",
            "nonstate_observations",
            "opaque_controls",
            "segment_boundaries",
        )
    )
    assert counts["book_batches_selected"] == sum(
        counts[key]
        for key in (
            "book_batches_applied",
            "book_batches_soft_invalidated",
            "book_batches_waiting_for_partial",
            "book_batches_suppressed_sticky",
        )
    )
    assert counts["instrument_observations_selected"] == (
        counts["instrument_observations_observed"]
        + counts["instrument_observations_suppressed_sticky"]
    )


def test_clean_four_action_model_has_literal_levels_and_original_write_lineage():
    core, bundle = evaluate(prefix=4)
    projection = core["projection"]
    rows = records(bundle)
    assert projection["decision"] == "MODEL_AVAILABLE"
    assert projection["book_status"] == "READY"
    assert projection["book"] == {
        "snapshot_observation_id": rows[0]["observation_id"],
        "levels": [
            level(1, "Buy", 99, 15000, rows[2]["observation_id"], 0),
            level(3, "Buy", 98, 10000, rows[1]["observation_id"], 0),
        ],
    }
    assert projection["last_instrument_observation"] is None
    assert projection["observed_tombstone"] is None
    assert projection["accounting"] == {
        "carriers_selected": 4,
        "carriers_scanned": 4,
        "observations_selected": 4,
        "source_events_selected": 5,
        "parent_dispositions_selected": 9,
        "book_batches_selected": 4,
        "book_batches_applied": 4,
        "book_batches_soft_invalidated": 0,
        "book_batches_waiting_for_partial": 0,
        "book_batches_suppressed_sticky": 0,
        "instrument_observations_selected": 0,
        "instrument_observations_observed": 0,
        "instrument_observations_suppressed_sticky": 0,
        "nonstate_observations": 0,
        "opaque_controls": 0,
        "segment_boundaries": 0,
        "rejected_carriers": 0,
    }
    assert [row["book_effect"] for row in projection["transition_audit"]] == [
        "APPLIED_PARTIAL",
        "APPLIED_INSERT",
        "APPLIED_UPDATE",
        "APPLIED_DELETE",
    ]
    assert projection["findings"] == {"total": 0, "items": [], "truncated": False}
    assert_conserved(projection)


def test_initial_snapshot_retains_distinct_same_price_ids_numeric_order_and_zero_quantity():
    events = [
        book_event("partial", 1, 10, price="-0.5", size=0),
        book_event("partial", 1, 2, price="-0.50", size=1, row=1),
    ]
    projection, bundle = evaluate(events)
    observation = records(bundle)[0]["observation_id"]
    assert projection["projection"]["book"]["levels"] == [
        {
            **level(2, "Buy", 0, 1, observation, 1),
            "price": rational(-1, 2),
        },
        {
            **level(10, "Buy", 0, 0, observation, 0),
            "price": rational(-1, 2),
        },
    ]


@pytest.mark.parametrize("price", ["0", "-1.25", "0.5"])
def test_zero_quantity_update_is_not_an_implicit_delete_or_money_filter(price):
    events = [book_event("partial", 1, 1), book_event("update", 2, 1, price=price, size=0)]
    projection = projected(events)
    stored = projection["book"]["levels"][0]
    assert stored["quantity_btc"] == rational(0)
    assert stored["price"] == rational(
        {"0": 0, "-1.25": -5, "0.5": 1}[price], {"0": 1, "-1.25": 4, "0.5": 2}[price]
    )
    assert projection["book_status"] == "READY"


def test_explicit_delete_ignores_recorded_quantity_and_retains_empty_snapshot_anchor():
    events = [book_event("partial", 1, 1), book_event("delete", 2, 1, size=54321)]
    core, bundle = evaluate(events)
    assert core["projection"]["book"] == {
        "levels": [],
        "snapshot_observation_id": records(bundle)[0]["observation_id"],
    }
    assert core["projection"]["decision"] == "MODEL_AVAILABLE"


@pytest.mark.parametrize("action", ["partial", "insert", "update", "delete"])
def test_duplicate_level_id_even_equal_soft_invalidates_whole_batch(action):
    events = [
        book_event("partial", 1, 1),
        book_event(action, 2, 1),
        book_event(action, 2, 1, row=1),
    ]
    projection = projected(events)
    assert projection["book_status"] == "INVALIDATED"
    assert projection["book"] is None
    assert projection["transition_audit"][-1]["finding_codes"] == ["DUPLICATE_LEVEL_ID"]
    assert projection["accounting"]["book_batches_soft_invalidated"] == 1
    assert_conserved(projection)


@pytest.mark.parametrize(
    ("action", "identity", "side", "price", "code"),
    [
        ("insert", 1, "Buy", "100", "INSERT_EXISTING_LEVEL"),
        ("update", 99, "Sell", "50", "MISSING_LEVEL"),
        ("delete", 99, "Sell", "50", "MISSING_LEVEL"),
        ("update", 1, "Sell", "50", "SIDE_MISMATCH"),
        ("delete", 1, "Sell", "50", "SIDE_MISMATCH"),
        ("delete", 1, "Buy", "99", "DELETE_PRICE_MISMATCH"),
    ],
)
def test_illegal_delta_is_atomic_and_uses_declared_error_priority(
    action, identity, side, price, code
):
    events = [
        book_event("partial", 1, 1),
        book_event("partial", 1, 2, row=1),
        book_event(action, 2, 3 if action == "insert" else 2, price="100"),
        book_event(action, 2, identity, side=side, price=price, row=1),
    ]
    # The first delta row is legal; it must never survive the second row's failure.
    projection = projected(events)
    assert projection["book"] is None
    assert projection["book_status"] == "INVALIDATED"
    assert projection["transition_audit"][-1]["finding_codes"] == [code]


@pytest.mark.parametrize("action", ["insert", "update", "delete"])
def test_duplicate_batch_has_priority_over_missing_bootstrap(action):
    events = [book_event(action, 1, 1), book_event(action, 1, 1, row=1)]
    projection = projected(events)
    assert projection["book_status"] == "INVALIDATED"
    assert projection["accounting"]["book_batches_waiting_for_partial"] == 0
    assert projection["transition_audit"][0]["finding_codes"] == ["DUPLICATE_LEVEL_ID"]


@pytest.mark.parametrize("action", ["update", "delete"])
def test_missing_level_takes_priority_over_an_earlier_wrong_side_or_delete_price(action):
    events = [
        book_event("partial", 1, 1),
        book_event(action, 2, 1, side="Sell", price="99"),
        book_event(action, 2, 99, row=1),
    ]
    projection = projected(events)
    assert projection["transition_audit"][-1]["finding_codes"] == ["MISSING_LEVEL"]


@pytest.mark.parametrize("initial", ["UNINITIALIZED", "INVALIDATED"])
def test_nonpartial_without_snapshot_waits_preserving_prior_status(initial):
    events = []
    if initial == "INVALIDATED":
        events.extend([book_event("partial", 1, 1), book_event("partial", 1, 1, row=1)])
    events.append(book_event("insert", 2 if events else 1, 2))
    projection = projected(events)
    assert projection["book_status"] == initial
    assert projection["book"] is None
    assert projection["accounting"]["book_batches_waiting_for_partial"] == 1
    assert projection["accounting"]["book_batches_soft_invalidated"] == (
        int(initial == "INVALIDATED")
    )
    assert projection["transition_audit"][-1]["book_effect"] == "BOOTSTRAP_REQUIRED"


def test_partial_can_restore_soft_invalid_book_but_never_reuses_old_levels():
    events = [
        book_event("partial", 1, 1),
        book_event("insert", 2, 1),
        book_event("update", 3, 1),
        book_event("partial", 4, 9, price="2", size=3),
    ]
    core, bundle = evaluate(events)
    projection = core["projection"]
    observation = records(bundle)[-1]["observation_id"]
    assert projection["book"] == {
        "levels": [level(9, "Buy", 2, 3, observation, 0)],
        "snapshot_observation_id": observation,
    }
    assert projection["accounting"]["book_batches_soft_invalidated"] == 1
    assert projection["accounting"]["book_batches_waiting_for_partial"] == 1
    assert projection["accounting"]["book_batches_applied"] == 2


def test_second_partial_replaces_every_level_and_the_snapshot_of_a_filled_book():
    events = [
        book_event("partial", 1, 1),
        book_event("partial", 1, 2, row=1),
        book_event("partial", 2, 9, side="Sell", price="2", size=3),
    ]
    core, bundle = evaluate(events)
    observation = records(bundle)[1]["observation_id"]
    assert core["projection"]["book"] == {
        "levels": [level(9, "Sell", 2, 3, observation, 0)],
        "snapshot_observation_id": observation,
    }


def test_same_carrier_partial_and_filtered_row_are_atomic_sticky_not_a_partial_book():
    events = [
        book_event("partial", 1, 1),
        book_event("partial", 1, 2, row=2),
        book_event("partial", 2, 9),
    ]
    parents = [
        disposition(line=1),
        disposition("row", "applied", line=1, row=0),
        disposition("row", "filtered_symbol", line=1, row=1),
        disposition("row", "applied", line=1, row=2),
        *parents_for(events[2:]),
    ]
    projection = projected(events, parents)
    assert projection["book_status"] == "UNKNOWN"
    assert projection["book"] is None
    assert projection["last_instrument_observation"] is None
    assert projection["transition_audit"][0]["book_effect"] == "SUPPRESSED_STICKY"
    assert projection["transition_audit"][0]["finding_codes"] == [
        "UNKNOWN_RECEIVE_TIME",
        "OPAQUE_SOURCE_CONTROL",
    ]
    assert projection["accounting"]["book_batches_applied"] == 0
    assert projection["accounting"]["book_batches_suppressed_sticky"] == 2


@pytest.mark.parametrize("status", ["control", "disconnect", "parsed"])
def test_untimed_parent_only_carrier_is_counted_and_later_partial_cannot_wash_it(status):
    events = [book_event("partial", 2, 2)]
    parents = [disposition(status=status, line=1), *parents_for(events)]
    projection = projected(events, parents)
    assert projection["book_status"] == "UNKNOWN"
    assert projection["book"] is None
    assert projection["accounting"]["carriers_selected"] == 2
    assert projection["accounting"]["parent_dispositions_selected"] == 3
    assert projection["accounting"]["book_batches_suppressed_sticky"] == 1
    if status == "disconnect":
        assert projection["accounting"]["segment_boundaries"] == 1
        assert "UNTIMED_SEGMENT_BOUNDARY" in projection["transition_audit"][0]["finding_codes"]
    else:
        assert projection["accounting"]["opaque_controls"] == 1
    assert_conserved(projection)


def test_rejected_carrier_with_no_observations_is_sticky_and_accounted_not_skipped():
    events = [book_event("partial", 1, 1, price="9" * 80)]
    core, bundle = evaluate(events)
    assert bundle.observations_bytes == b""
    projection = core["projection"]
    assert projection["book_status"] == "UNKNOWN"
    assert projection["accounting"]["rejected_carriers"] == 1
    assert projection["accounting"]["source_events_selected"] == 1
    assert projection["accounting"]["observations_selected"] == 0
    assert projection["transition_audit"][0]["finding_codes"] == ["REJECTED_CARRIER"]


def test_known_future_receive_in_rejected_carrier_conflicts_even_after_earlier_sticky():
    events = [book_event("partial", 2, 1, price="9" * 80, receive_ns=201)]
    parents = [disposition(status="disconnect", line=1), *parents_for(events)]
    with pytest.raises(domain.SpotPrefixQueryValidationError) as failure:
        evaluate(events, parents, ceiling=200)
    assert failure.value.code == "CUTOFF_CONFLICT"
    assert failure.value.field_pointer == "/utc_ceiling_ns"


def test_every_receive_in_time_mismatch_rejected_carrier_is_prepassed_without_a_representative():
    events = [
        book_event("partial", 1, 1, receive_ns=100),
        book_event("partial", 1, 2, row=1, receive_ns=101),
    ]
    with pytest.raises(domain.SpotPrefixQueryValidationError, match="CUTOFF_CONFLICT"):
        evaluate(events, ceiling=100)


def test_receive_above_the_ceiling_is_found_behind_an_unlocatable_atom():
    events = [
        book_event("partial", 1, 1, receive_ns=100),
        book_event("partial", 1, 2, row=1, receive_ns=101),
    ]
    events[0]["receive_timestamp"] = "1970-02-30T00:00:00Z"
    with pytest.raises(domain.SpotPrefixQueryValidationError, match="CUTOFF_CONFLICT"):
        evaluate(events, ceiling=100)
    assert projected(events, ceiling=101)["book_status"] == "UNKNOWN"


def test_equal_time_uses_prefix_cursor_and_does_not_admit_later_carrier():
    events = [
        book_event("partial", 1, 1, receive_ns=100),
        book_event("insert", 2, 2, receive_ns=100),
    ]
    first = projected(events, prefix=1, ceiling=100)
    second = projected(events, prefix=2, ceiling=100)
    assert [row["level_id"] for row in first["book"]["levels"]] == ["1"]
    assert [row["level_id"] for row in second["book"]["levels"]] == ["1", "2"]


def test_receive_regression_is_not_sorted_or_recovered_by_later_partial():
    events = [
        book_event("partial", 1, 1, receive_ns=200),
        book_event("update", 2, 1, receive_ns=100),
        book_event("partial", 3, 9, receive_ns=300),
    ]
    projection = projected(events)
    assert projection["book_status"] == "UNKNOWN"
    assert projection["transition_audit"][1]["finding_codes"] == ["VENDOR_RECEIVE_REGRESSION"]
    assert projection["accounting"]["book_batches_applied"] == 1
    assert projection["accounting"]["book_batches_suppressed_sticky"] == 2


@pytest.mark.parametrize(
    "middle,price,last,codes",
    [
        (200, "100", 250, [[], ["VENDOR_RECEIVE_REGRESSION"], []]),
        (400, "9" * 80, 300, [[], ["REJECTED_CARRIER"], []]),
    ],
    ids=["last_not_highest", "rejected_carrier_is_not_the_last"],
)
def test_regression_is_measured_against_the_last_valid_receive(middle, price, last, codes):
    events = [
        book_event("partial", 1, 1, receive_ns=300),
        book_event("partial", 2, 1, price=price, receive_ns=middle),
        book_event("partial", 3, 1, receive_ns=last),
    ]
    assert [row["finding_codes"] for row in projected(events)["transition_audit"]] == codes


def test_unknown_carrier_does_not_erase_previous_known_receive_for_regression():
    events = [
        book_event("partial", 1, 1, receive_ns=200),
        book_event("partial", 3, 9, receive_ns=100),
    ]
    parents = [
        *parents_for(events[:1]),
        disposition(status="control", line=2),
        *parents_for(events[1:]),
    ]
    projection = projected(events, parents)
    assert projection["transition_audit"][2]["finding_codes"] == ["VENDOR_RECEIVE_REGRESSION"]
    assert projection["book_status"] == "UNKNOWN"


def test_bad_receive_pair_is_unknown_never_replaced_by_native_clock():
    value = book_event("partial", 1, 1, receive_ns=100)
    value["receive_timestamp_ns"] = "101"
    value.update(
        exchange_timestamp="1970-01-01T00:00:00Z",
        exchange_timestamp_ns="0",
        exchange_primary_time="1970-01-01T00:00:00Z",
        exchange_primary_time_ns="0",
        exchange_primary_time_field="timestamp",
    )
    projection = projected([value], ceiling=50)
    assert projection["book_status"] == "UNKNOWN"
    assert projection["transition_audit"][0]["finding_codes"] == [
        "REJECTED_CARRIER",
        "UNKNOWN_RECEIVE_TIME",
    ]


def test_native_exchange_clock_is_not_a_second_query_cutoff():
    value = book_event("partial", 1, 1, receive_ns=100)
    value.update(
        exchange_timestamp="1970-01-01T00:00:01Z",
        exchange_timestamp_ns="1000000000",
        exchange_primary_time="1970-01-01T00:00:01Z",
        exchange_primary_time_ns="1000000000",
        exchange_primary_time_field="timestamp",
    )
    assert projected([value], ceiling=100)["decision"] == "MODEL_AVAILABLE"


def test_whole_last_instrument_record_replaces_without_carry_forward_and_preserves_tombstone():
    events = [
        book_event("partial", 1, 1),
        instrument_event(2),
        instrument_event(3, observed_fields={"symbol": "XBT_USDT", "tickSize": None}),
        instrument_event(4, "delete"),
    ]
    core, bundle = evaluate(events, prefix=3)
    exact = records(bundle)[2]
    assert core["projection"]["last_instrument_observation"] == exact
    assert core["projection"]["observed_tombstone"] is False
    assert len(exact["payload"]["rules"]) == 1
    assert exact["payload"]["rules"][0]["name"] == "price_tick_USDT_per_BTC"
    assert exact["payload"]["rules"][0]["value"] is None
    deleted = projected(events)
    assert deleted["last_instrument_observation"] == records(bundle)[3]
    assert deleted["observed_tombstone"] is True
    assert deleted["last_instrument_observation"]["payload"]["rules"] == []
    assert deleted["last_instrument_observation"]["payload"]["asof_qualification"] == "UNKNOWN"


def test_soft_book_failure_retains_instrument_but_sticky_barrier_clears_it():
    events = [book_event("partial", 1, 1), instrument_event(2), book_event("insert", 3, 1)]
    core, bundle = evaluate(events)
    assert core["projection"]["book_status"] == "INVALIDATED"
    assert core["projection"]["last_instrument_observation"] == records(bundle)[1]
    parents = [*parents_for(events), disposition(status="disconnect", line=4)]
    sticky = projected(events, parents)
    assert sticky["last_instrument_observation"] is None
    assert sticky["observed_tombstone"] is None


def test_instrument_record_after_an_earlier_sticky_carrier_is_counted_but_stays_null():
    events = [book_event("partial", 1, 1), instrument_event(3)]
    parents = [
        *parents_for(events[:1]),
        disposition(status="disconnect", line=2),
        *parents_for(events[1:]),
    ]
    projection = projected(events, parents)
    assert projection["last_instrument_observation"] is None
    assert projection["observed_tombstone"] is None
    audit = projection["transition_audit"]
    assert [row["rule_observations_selected"] for row in audit] == [0, 0, 1]
    # Every carrier starts from the state that the one before it left.
    assert [row["before_state_sha256"] for row in audit[1:]] == [
        row["after_state_sha256"] for row in audit[:-1]
    ]


def test_trade_seed_and_flagged_trade_are_counted_without_dedup_or_book_mutation():
    seed = timed(event("trade", "partial", line=2), 200)
    trade = timed(event("trade", "insert", line=3), 300)
    trade.update(duplicate_trade_id=True, conflicting_trade_id=True)
    events = [book_event("partial", 1, 1), seed, trade]
    projection = projected(events)
    assert projection["book_status"] == "READY"
    assert len(projection["book"]["levels"]) == 1
    assert projection["accounting"]["nonstate_observations"] == 2
    assert projection["accounting"]["source_events_selected"] == 3
    assert projection["accounting"]["book_batches_applied"] == 1


@pytest.mark.parametrize("utc", [-(1 << 63), -1, 0, (1 << 63) - 1])
def test_empty_prefix_still_verifies_but_contains_no_tail_counts_or_state(utc):
    projection = projected(prefix=0, ceiling=utc)
    assert projection["decision"] == projection["book_status"] == "EMPTY"
    assert projection["book"] is None
    assert projection["last_instrument_observation"] is None
    assert projection["observed_tombstone"] is None
    assert projection["cutoff"]["last_carrier_ordinal"] is None
    assert projection["cutoff"]["utc_ceiling_ns"] == str(utc)
    assert set(projection["accounting"].values()) == {0}
    assert projection["transition_audit"] == []


@pytest.mark.parametrize("value", [True, False, 1.0, "1", None, [], {}])
@pytest.mark.parametrize("name", ["carrier_prefix", "utc_ceiling_ns"])
def test_invalid_cutoff_types_precede_any_bundle_processing(name, value):
    arguments = {"carrier_prefix": 0, "utc_ceiling_ns": 0, name: value}
    with pytest.raises(domain.SpotPrefixQueryValidationError) as failure:
        domain.query_synthetic_spot_prefix(b"bad", b"", b"", b"", **arguments)
    assert failure.value.code == "INVALID_CUTOFF_TYPE"
    assert failure.value.field_pointer == "/" + name


@pytest.mark.parametrize("utc", [-(1 << 63) - 1, 1 << 63])
def test_utc_overflow_is_typed_not_wrapped_or_clamped(utc):
    with pytest.raises(domain.SpotPrefixQueryValidationError, match="UTC_RANGE"):
        domain.query_synthetic_spot_prefix(
            b"bad", b"", b"", b"", carrier_prefix=0, utc_ceiling_ns=utc
        )


@pytest.mark.parametrize("prefix", [-1, 7, 1 << 100])
def test_prefix_bound_follows_verification_and_is_not_clamped(prefix):
    with pytest.raises(domain.SpotPrefixQueryValidationError, match="PREFIX_OUT_OF_RANGE"):
        evaluate(prefix=prefix)
    with pytest.raises(domain.SpotPrefixQueryValidationError, match="INVALID_MAPPING_BUNDLE"):
        domain.query_synthetic_spot_prefix(
            b"bad", b"", b"", b"", carrier_prefix=prefix, utc_ceiling_ns=0
        )


@pytest.mark.parametrize("part", ["request", "observations", "crosswalk", "manifest"])
def test_tampered_full_input_is_refused_even_at_empty_prefix(part):
    request, bundle = mapped()
    inputs = {
        "request": request,
        "observations": bundle.observations_bytes,
        "crosswalk": bundle.crosswalk_bytes,
        "manifest": bundle.manifest_bytes,
    }
    inputs[part] += b" "
    with pytest.raises(domain.SpotPrefixQueryValidationError, match="INVALID_MAPPING_BUNDLE"):
        domain.query_synthetic_spot_prefix(**inputs, carrier_prefix=0, utc_ceiling_ns=0)


def test_valid_complete_carrier_suffix_keeps_entire_core_and_projection_id_equal():
    first = [book_event("partial", 1, 1)]
    before, short = evaluate(first, prefix=1)
    after, long = evaluate([*first, instrument_event(2), book_event("insert", 3, 2)], prefix=1)
    assert canonical(before) == canonical(after)
    assert before["projection_id"] == after["projection_id"]
    assert short.manifest_bytes != long.manifest_bytes
    assert short.request_sha256 != long.request_sha256


def test_selected_change_changes_prefix_identity_even_if_later_state_would_match():
    before, _ = evaluate([book_event("partial", 1, 1)], prefix=1)
    after, _ = evaluate([book_event("partial", 1, 1, price="99")], prefix=1)
    assert (
        before["projection"]["prefix_identity_sha256"]
        != (after["projection"]["prefix_identity_sha256"])
    )
    assert before["projection_id"] != after["projection_id"]


def test_prefix_identity_hashes_case_inventory_observations_and_crosswalk():
    events = [
        book_event("partial", 1, 1),
        book_event("partial", 2, 2, price="9" * 80),
        book_event("partial", 3, 3),
    ]
    core, bundle = evaluate(events, prefix=2)
    inventory = bundle.manifest_document["carrier_inventory"]
    links = [json.loads(line) for line in bundle.crosswalk_bytes.splitlines()]
    selected = {
        "mapping_contract_sha256": CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "source_role": "ORIGINAL_SYNTHETIC",
        "case_id": "prefix_original",
        "carrier_prefix": 2,
        "carriers": [
            {
                "inventory": inventory[0],
                "observations": [records(bundle)[0]],
                "crosswalk": [links[0]],
            },
            {"inventory": inventory[1], "observations": [], "crosswalk": [links[1]]},
        ],
    }
    assert (
        core["projection"]["prefix_identity_sha256"]
        == hashlib.sha256(
            b"tickwitness.synthetic-spot-prefix-identity.v1\n" + canonical(selected)
        ).hexdigest()
    )


def test_verified_bundle_is_checked_exactly_once(monkeypatch):
    request, bundle = mapped()
    original = domain.verify_synthetic_spot_bundle
    calls = []

    def verify(*inputs):
        calls.append(inputs)
        return original(*inputs)

    monkeypatch.setattr(domain, "verify_synthetic_spot_bundle", verify)
    domain.query_synthetic_spot_prefix(
        request,
        bundle.observations_bytes,
        bundle.crosswalk_bytes,
        bundle.manifest_bytes,
        carrier_prefix=6,
        utc_ceiling_ns=600,
    )
    assert calls == [
        (request, bundle.observations_bytes, bundle.crosswalk_bytes, bundle.manifest_bytes)
    ]


def test_transition_digest_uses_closed_literal_state_and_sticky_boolean():
    core, bundle = evaluate([book_event("partial", 1, 1)])
    projection = core["projection"]
    initial = {
        "book_status": "UNINITIALIZED",
        "levels": None,
        "snapshot_observation_id": None,
        "last_instrument_observation": None,
        "observed_tombstone": None,
        "sticky": False,
    }
    final = {
        "book_status": "READY",
        "levels": projection["book"]["levels"],
        "snapshot_observation_id": records(bundle)[0]["observation_id"],
        "last_instrument_observation": None,
        "observed_tombstone": None,
        "sticky": False,
    }
    audit = projection["transition_audit"][0]
    assert audit["before_state_sha256"] == hashlib.sha256(canonical(initial)).hexdigest()
    assert audit["after_state_sha256"] == hashlib.sha256(canonical(final)).hexdigest()


def test_findings_sample_is_explicitly_truncated_without_hiding_scanned_carriers():
    events = [book_event("partial", 34, 1)]
    parents = [
        *[disposition(status="disconnect", line=index) for index in range(1, 34)],
        *parents_for(events),
    ]
    projection = projected(events, parents)
    assert projection["accounting"]["carriers_scanned"] == 34
    assert projection["accounting"]["segment_boundaries"] == 33
    assert len(projection["transition_audit"]) == 34
    assert projection["findings"]["total"] == 66
    assert len(projection["findings"]["items"]) == 32
    assert projection["findings"]["truncated"] is True
    assert projection["transition_audit"][-2]["finding_codes"] == [
        "UNKNOWN_RECEIVE_TIME",
        "UNTIMED_SEGMENT_BOUNDARY",
    ]
    assert projection["transition_audit"][-1]["book_effect"] == "SUPPRESSED_STICKY"
    assert_conserved(projection)


def test_exactly_thirty_two_findings_are_complete_and_not_truncated():
    events = [book_event("partial", 17, 1)]
    parents = [
        *[disposition(status="disconnect", line=index) for index in range(1, 17)],
        *parents_for(events),
    ]
    findings = projected(events, parents)["findings"]
    assert findings["total"] == len(findings["items"]) == 32
    assert findings["truncated"] is False


def test_reasons_of_one_carrier_follow_the_declared_order():
    events = [
        book_event("partial", 1, 1, receive_ns=200),
        book_event("partial", 2, 1, receive_ns=100),
    ]
    parents = [
        *parents_for(events),
        disposition("row", "filtered_symbol", line=2, row=1),
        disposition(status="disconnect", line=3),
        disposition("row", "filtered_symbol", line=3, row=0),
    ]
    declared = [
        "REJECTED_CARRIER",
        "UNKNOWN_RECEIVE_TIME",
        "VENDOR_RECEIVE_REGRESSION",
        "OPAQUE_SOURCE_CONTROL",
        "UNTIMED_SEGMENT_BOUNDARY",
    ]
    _, regressed, disconnected = projected(events, parents)["transition_audit"]
    codes = regressed["finding_codes"]
    assert {"VENDOR_RECEIVE_REGRESSION", "OPAQUE_SOURCE_CONTROL"} <= set(codes)
    assert codes == sorted(codes, key=declared.index)
    assert disconnected["finding_codes"] == [
        "UNKNOWN_RECEIVE_TIME",
        "OPAQUE_SOURCE_CONTROL",
        "UNTIMED_SEGMENT_BOUNDARY",
    ]


def test_hash_domains_closed_wire_and_every_gate_match_the_frozen_profile():
    core, _ = evaluate()
    profile_raw = (
        Path(__file__).resolve().parents[2]
        / "research/contracts/synthetic-spot-prefix-query-v1.json"
    ).read_bytes()
    assert hashlib.sha256(profile_raw).hexdigest() == domain.CONTRACT_SHA256
    profile = json.loads(profile_raw)
    assert set(core) == set(profile["core"]["closed_fields"])
    assert set(core["projection"]) == set(profile["core"]["projection_closed_fields"])
    assert set(core["projection"]["accounting"]) == set(profile["core"]["accounting_closed_fields"])
    assert core["gates"].keys() == profile["gates"].keys()
    for key, value in profile["gates"].items():
        assert type(core["gates"][key]) is type(value)
        assert core["gates"][key] == value
    without_id = {key: value for key, value in core.items() if key != "projection_id"}
    assert (
        core["projection_id"]
        == hashlib.sha256(
            b"tickwitness.synthetic-spot-prefix-projection-id.v1\n" + canonical(without_id)
        ).hexdigest()
    )


def test_report_has_no_shared_containers_and_output_limit_never_returns_partial(monkeypatch):
    before, _ = evaluate()
    baseline = copy.deepcopy(before)
    before["gates"]["M1"] = "MUTATED"
    before["projection"]["book"]["levels"].clear()
    after, _ = evaluate()
    assert after == baseline
    monkeypatch.setattr(domain, "MAX_RESULT_BYTES", len(canonical(baseline)))
    assert evaluate()[0] == baseline
    monkeypatch.setattr(domain, "MAX_RESULT_BYTES", len(canonical(baseline)) - 1)
    with pytest.raises(domain.SpotPrefixQueryValidationError, match="OUTPUT_LIMIT"):
        evaluate()


@pytest.mark.parametrize(
    "code,pointer",
    [([], {}), (None, []), ("raw-value", "/secret"), ("CUTOFF_CONFLICT", "/raw_user_value")],
)
def test_error_constructor_never_echoes_arbitrary_values_or_raises_unhashable_typeerror(
    code, pointer
):
    error = domain.SpotPrefixQueryValidationError(code, pointer)
    assert error.code in {"INVALID_MAPPING_BUNDLE", "CUTOFF_CONFLICT"}
    assert error.field_pointer == "/"
    assert str(error).isascii()
    assert "raw" not in str(error) and "secret" not in str(error)
