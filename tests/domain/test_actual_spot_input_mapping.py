"""Independent whole-input oracles; local drafts never confer source authority."""

import hashlib
import json
from dataclasses import FrozenInstanceError, is_dataclass

import pytest

import tickwitness.domain.data_evidence.actual_spot_input_mapping as mapping_module
from tickwitness.domain.data_evidence.actual_spot_input_grouping import (
    ActualInputCarrier,
    ActualInputGrouping,
)
from tickwitness.domain.data_evidence.actual_spot_input_mapping import (
    ActualInputMapping,
    map_actual_inputs,
)
from tickwitness.domain.data_evidence.actual_spot_source_mapping import (
    ActualCarrierResult,
    ActualCarrierValidationError,
    DtoLine,
)

PROFILE = "authored.whole-input.v1"
INT64_MAX = (1 << 63) - 1
MIB = 1024 * 1024


def encoded(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        + "\n"
    ).encode("ascii")


def claim(index):
    return {
        "raw_path": "authored-raw.ndjson",
        "raw_sha256": "a" * 64,
        "byte_offset": 31 + index * 100,
        "byte_length": 83,
        "line_number": 2 + index,
        "line_sha256": format(index, "x") * 64,
    }


def source(group, row=0, *, kind="book", price="0.5"):
    action = "partial"
    if kind == "trade":
        action = "insert"
    elif kind == "instrument_delete":
        action = "delete"
    value = {
        "schema": "tardis-bitmex-offline-source-event/v2",
        "kind": kind,
        "action": action,
        "symbol": "XBT_USDT",
        "origin": dict(group, row_index=row),
        "receive_timestamp": "1970-01-01T00:00:00Z",
        "receive_timestamp_ns": "0",
        "clock_basis": "vendor_receive_order",
        "exchange_timestamp": None,
        "exchange_timestamp_ns": None,
        "exchange_transact_time": None,
        "exchange_transact_time_ns": None,
        "exchange_primary_time": None,
        "exchange_primary_time_ns": None,
        "exchange_primary_time_field": None,
    }
    if kind in {"book", "trade"}:
        value.update(
            side="Buy",
            price=price,
            native_size="3",
            quantity_btc={"numerator": "3", "denominator": "100000000"},
            order_lot_ratio={"numerator": "3", "denominator": "10000"},
            order_grid_integral=False,
        )
    if kind == "book":
        value["native_id"] = "19"
    elif kind == "trade":
        value.update(
            trade_id="authored-trade",
            new_trade=True,
            duplicate_trade_id=False,
            conflicting_trade_id=False,
        )
    return value


def parent(group, *, row=None, status="parsed", names=()):
    value = {
        "schema": "tardis-bitmex-offline-disposition/v2",
        "kind": "line" if row is None else "row",
        "origin": dict(group, row_index=row),
        "status": status,
    }
    if row is None and status in {"parsed", "control", "unsupported"}:
        value["uninterpreted_fields"] = list(names)
    elif row is not None and status != "unsupported":
        value["uninterpreted_fields"] = list(names)
    return value


def source_ref(ordinal, row, raw):
    return {
        "source_event_ordinal": ordinal,
        "row_index": row,
        "event_sha256": hashlib.sha256(raw).hexdigest(),
    }


def parent_ref(ordinal, raw):
    return {
        "file": "dispositions.jsonl",
        "record_ordinal": ordinal,
        "record_sha256": hashlib.sha256(raw).hexdigest(),
    }


def expected_draft(group, payload, refs, parents, rows):
    """Author every field; rows/ordinals are literal inputs, never parsed by production."""
    return encoded(
        {
            "format_id": "tickwitness.internal.actual-carrier-draft.v1",
            "source_profile_semantics_id": PROFILE,
            "payload": payload,
            "source_group": group,
            "source_rows": refs,
            "parent_disposition_refs": parents,
            "clocks": {
                "policy_id": "spot.vendor-receive-order-uncalibrated.v1",
                "receive_utc_ns": "0" if rows else None,
                "receive_utc_lexeme": "1970-01-01T00:00:00Z" if rows else None,
                "receive_time_state": "RECORDED_VENDOR_PROXY" if rows else "UNKNOWN",
                "receive_monotonic_ns": None,
                "native_rows": [
                    {
                        "row_index": row,
                        "timestamp_lexeme": None,
                        "timestamp_ns": None,
                        "transact_time_lexeme": None,
                        "transact_time_ns": None,
                        "primary_field": None,
                        "primary_ns": None,
                    }
                    for row in rows
                ],
                "clock_offset_ns": None,
                "clock_accuracy": "UNKNOWN",
            },
        }
    )


def expected_link(
    group, ref, status, disposition, indices, first, counts, *, reason=None, causal=None
):
    rows, applied, filtered, unsupported, atomic, other = counts
    return encoded(
        {
            "format_id": "tickwitness.internal.actual-carrier-link.v1",
            "entry_kind": "PARENT_CARRIER",
            "source_group": group,
            "parent_ref": ref,
            "line_status": status,
            "disposition": disposition,
            "reason_code": reason,
            "causal_source_row_index": causal,
            "draft_record_indices": indices,
            "parent_rows": {"first_ordinal": first, "count": rows},
            "row_accounting": {
                "rows": rows,
                "applied": applied,
                "filtered_symbol": filtered,
                "unsupported": unsupported,
                "atomic_not_applied": atomic,
                "other_reason": other,
            },
        }
    )


def expected_atom(group, ref, joined, disposition, index, *, reason=None, causal=None, flags=None):
    return encoded(
        {
            "format_id": "tickwitness.internal.actual-carrier-link.v1",
            "entry_kind": "SOURCE_ATOM",
            "source_group": group,
            "source_event_ref": ref,
            "parent_row_ref": joined,
            "disposition": disposition,
            "reason_code": reason,
            "causal_source_row_index": causal,
            "draft_record_index": index,
            "source_flags": flags,
        }
    )


def observed(result):
    return (
        result.status,
        result.draft_records,
        result.carrier_link,
        result.atom_links,
        result.reason_code,
        result.causal_source_row_index,
        result.next_segment,
    )


def assert_refusal(events, parents, code, **context):
    with pytest.raises(ActualCarrierValidationError) as caught:
        map_actual_inputs(events, parents, source_profile_semantics_id=PROFILE, **context)
    assert caught.value.code == code
    assert caught.value.args == (code,)
    assert str(caught.value) == code


def test_literal_six_carriers_keep_global_origins_local_indices_rejections_and_segments():
    groups = [claim(index) for index in range(6)]
    values = [
        source(groups[0]),
        source(groups[0], 2),
        source(groups[2], price="0"),
        source(groups[4], kind="trade"),
        source(groups[4], 1, kind="trade"),
        source(groups[5], kind="instrument_delete"),
    ]
    source_lines = [encoded(value) for value in values]
    source_lines[0] = b" \t" + source_lines[0][:-1] + b" \t\n"
    parent_values = [
        parent(groups[0]),
        parent(groups[0], row=0, status="applied"),
        parent(groups[0], row=1, status="filtered_symbol"),
        parent(groups[0], row=2, status="applied"),
        parent(groups[1], status="disconnect"),
        parent(groups[2]),
        parent(groups[2], row=0, status="applied"),
        parent(groups[3], status="control", names=("alpha", "zeta")),
        parent(groups[3], row=0, status="unsupported"),
        parent(groups[4]),
        parent(groups[4], row=0, status="applied"),
        parent(groups[4], row=1, status="applied"),
        parent(groups[5]),
        parent(groups[5], row=0, status="applied"),
    ]
    parent_lines = [encoded(value) for value in parent_values]
    result = map_actual_inputs(
        b"".join(source_lines),
        b"".join(parent_lines),
        source_profile_semantics_id=PROFILE,
        segment_before=7,
    )
    assert tuple(
        (
            tuple((line.ordinal, line.raw) for line in group.events),
            tuple((line.ordinal, line.raw) for line in group.parents),
        )
        for group in result.grouping.carriers
    ) == (
        (tuple(enumerate(source_lines[:2])), tuple(enumerate(parent_lines[:4]))),
        ((), ((4, parent_lines[4]),)),
        (((2, source_lines[2]),), ((5, parent_lines[5]), (6, parent_lines[6]))),
        ((), ((7, parent_lines[7]), (8, parent_lines[8]))),
        (((3, source_lines[3]), (4, source_lines[4])), tuple(enumerate(parent_lines[9:12], 9))),
        (((5, source_lines[5]),), ((12, parent_lines[12]), (13, parent_lines[13]))),
    )
    assert result.grouping.source_event_count == 6
    assert result.grouping.parent_disposition_count == 14
    sr = [source_ref(i, row, source_lines[i]) for i, row in enumerate((0, 2, 0, 0, 1, 0))]
    pr = [parent_ref(i, raw) for i, raw in enumerate(parent_lines)]
    book = {
        "variant": "book_batch",
        "action": "partial",
        "target_symbol": "XBT_USDT",
        "completeness": "COMPLETE_CARRIER",
        "rows": [
            {
                "source_row_index": row,
                "level_id": "19",
                "side": "Buy",
                "price": {"numerator": "1", "denominator": "2"},
                "price_state": "RECORDED_OR_SOURCE_RESOLVED",
                "quantity_btc": {"numerator": "3", "denominator": "100000000"},
                "quantity_state": "RECORDED_OR_SOURCE_RESOLVED",
            }
            for row in (0, 2)
        ],
    }
    boundary = {
        "variant": "segment_boundary",
        "reason": "DISCONNECT",
        "scope": "BOOK_AND_INSTRUMENT",
        "boundary_time_state": "UNKNOWN",
        "state_effect": "INVALIDATE",
        "observed_from": "PARENT_DISPOSITION",
        "new_segment_ordinal": 8,
        "requires_actual_partial": True,
    }
    control = {
        "variant": "source_control",
        "parent_status": "control",
        "scope": "UNKNOWN",
        "recorded_table": None,
        "recorded_action": None,
        "uninterpreted_field_names": ["alpha", "zeta"],
        "native_payload_state": "NOT_RECORDED",
        "state_effect": "UNKNOWN",
    }
    scope = PROFILE + "/" + hashlib.sha256(encoded(groups[4])).hexdigest()
    trades = [
        {
            "variant": "new_trade",
            "source_row_index": row,
            "side": "Buy",
            "price": {"numerator": "1", "denominator": "2"},
            "quantity_btc": {"numerator": "3", "denominator": "100000000"},
            "trade_id": "authored-trade",
            "trade_id_scope": scope,
            "trade_role": "INSERT",
        }
        for row in (0, 1)
    ]
    instrument = {
        "variant": "instrument_rule",
        "source_row_index": 0,
        "source_action": "delete",
        "action_state": "RECORDED",
        "rules": [],
        "current_scope_validity": "UNKNOWN",
        "asof_qualification": "UNKNOWN",
    }
    zero = (0, 0, 0, 0, 0, 0)
    expected = (
        (
            "MAPPED_CARRIER",
            (expected_draft(groups[0], book, sr[:2], [pr[0], pr[1], pr[3]], (0, 2)),),
            expected_link(
                groups[0], pr[0], "parsed", "SOURCE_BACKED_CARRIER", [0], 1, (3, 2, 1, 0, 0, 0)
            ),
            (
                expected_atom(groups[0], sr[0], pr[1], "MAPPED_BOOK_BATCH", 0),
                expected_atom(groups[0], sr[1], pr[3], "MAPPED_BOOK_BATCH", 0),
            ),
            None,
            None,
            7,
        ),
        (
            "MAPPED_CARRIER",
            (expected_draft(groups[1], boundary, [], [pr[4]], ()),),
            expected_link(groups[1], pr[4], "disconnect", "DISCONNECT_BOUNDARY", [0], None, zero),
            (),
            None,
            None,
            8,
        ),
        (
            "REJECTED_CARRIER",
            (),
            expected_link(
                groups[2],
                pr[5],
                "parsed",
                "REJECTED_CARRIER",
                [],
                6,
                (1, 1, 0, 0, 0, 0),
                reason="NONPOSITIVE_PRICE",
                causal=0,
            ),
            (
                expected_atom(
                    groups[2],
                    sr[2],
                    pr[6],
                    "REJECTED_WITH_REASON",
                    None,
                    reason="NONPOSITIVE_PRICE",
                    causal=0,
                ),
            ),
            "NONPOSITIVE_PRICE",
            0,
            8,
        ),
        (
            "MAPPED_CARRIER",
            (expected_draft(groups[3], control, [], [pr[7]], ()),),
            expected_link(
                groups[3], pr[7], "control", "OPAQUE_SOURCE_CONTROL", [0], 8, (1, 0, 0, 1, 0, 0)
            ),
            (),
            None,
            None,
            8,
        ),
        (
            "MAPPED_CARRIER",
            (
                expected_draft(groups[4], trades[0], [sr[3]], [pr[9], pr[10]], (0,)),
                expected_draft(groups[4], trades[1], [sr[4]], [pr[9], pr[11]], (1,)),
            ),
            expected_link(
                groups[4], pr[9], "parsed", "SOURCE_BACKED_CARRIER", [0, 1], 10, (2, 2, 0, 0, 0, 0)
            ),
            tuple(
                expected_atom(
                    groups[4],
                    sr[index + 3],
                    pr[index + 10],
                    "MAPPED_NEW_TRADE",
                    index,
                    flags={"duplicate_trade_id": False, "conflicting_trade_id": False},
                )
                for index in (0, 1)
            ),
            None,
            None,
            8,
        ),
        (
            "MAPPED_CARRIER",
            (expected_draft(groups[5], instrument, [sr[5]], [pr[12], pr[13]], (0,)),),
            expected_link(
                groups[5], pr[12], "parsed", "SOURCE_BACKED_CARRIER", [0], 13, (1, 1, 0, 0, 0, 0)
            ),
            (expected_atom(groups[5], sr[5], pr[13], "RETAINED_INSTRUMENT_RULE", 0),),
            None,
            None,
            8,
        ),
    )
    assert tuple(map(observed, result.carrier_results)) == expected
    assert result.next_segment == 8


@pytest.mark.parametrize("segment", [0, 17, INT64_MAX])
def test_empty_input_validates_context_and_returns_exact_immutable_empty_result(segment):
    result = map_actual_inputs(
        b"", b"", source_profile_semantics_id=PROFILE, segment_before=segment
    )
    assert result.grouping == ActualInputGrouping(())
    assert result.carrier_results == ()
    assert result.next_segment == segment
    assert type(result.grouping) is ActualInputGrouping
    assert type(result.carrier_results) is tuple
    assert is_dataclass(result) and not hasattr(result, "__dict__")
    for field, value in (("grouping", None), ("carrier_results", ()), ("next_segment", 1)):
        with pytest.raises(FrozenInstanceError):
            setattr(result, field, value)
    for name in ("accepted", "authority", "manifest", "crosswalk", "observation", "completion"):
        assert not hasattr(result, name)


def test_empty_input_still_uses_whole_grouping_without_invoking_a_carrier(monkeypatch):
    grouping = ActualInputGrouping(())
    calls = []

    def authored_grouping(events_raw, parents_raw):
        calls.append((events_raw, parents_raw))
        return grouping

    def forbidden_mapper(*args, **kwargs):
        raise AssertionError("empty whole grouping has no carrier to map")

    monkeypatch.setattr(mapping_module, "group_actual_inputs", authored_grouping)
    monkeypatch.setattr(mapping_module, "map_actual_carrier", forbidden_mapper)
    result = map_actual_inputs(b"", b"", source_profile_semantics_id=PROFILE)
    assert calls == [(b"", b"")]
    assert result.grouping is grouping
    assert result.carrier_results == ()
    assert result.next_segment == 0


@pytest.mark.parametrize("profile", ["A", "a" * 128, "0_A.B:C-D"])
def test_literal_ascii_profile_grammar_includes_its_exact_length_boundary(profile):
    result = map_actual_inputs(b"", b"", source_profile_semantics_id=profile)
    assert result.carrier_results == ()
    assert result.next_segment == 0


@pytest.mark.parametrize(
    "profile", [None, True, b"safe", 4, "", "-bad", "has space", "é", "a" * 129]
)
def test_empty_input_cannot_bypass_strict_profile_validation(profile):
    with pytest.raises(ActualCarrierValidationError, match=r"^INVALID_CONTEXT$"):
        map_actual_inputs(b"", b"", source_profile_semantics_id=profile)


@pytest.mark.parametrize("segment", [-1, True, False, 1.0, "1", None, 1 << 63])
def test_empty_input_cannot_bypass_exact_nonbool_int64_segment_validation(segment):
    assert_refusal(b"", b"", "INVALID_CONTEXT", segment_before=segment)


def test_profile_str_subclasses_are_not_context_credentials():
    class Profile(str):
        pass

    with pytest.raises(ActualCarrierValidationError, match=r"^INVALID_CONTEXT$"):
        map_actual_inputs(b"", b"", source_profile_semantics_id=Profile(PROFILE))


@pytest.mark.parametrize("context", ["profile", "segment"])
def test_invalid_context_is_rejected_before_even_invalid_whole_input(context, monkeypatch):
    calls = []

    def forbidden_grouping(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("context is checked before grouping")

    monkeypatch.setattr(mapping_module, "group_actual_inputs", forbidden_grouping)
    profile, segment = ("", 0) if context == "profile" else (PROFILE, True)
    with pytest.raises(ActualCarrierValidationError, match=r"^INVALID_CONTEXT$"):
        map_actual_inputs(
            b"private-invalid-tail",
            b"private-invalid-tail",
            source_profile_semantics_id=profile,
            segment_before=segment,
        )
    assert calls == []


@pytest.mark.parametrize("stream", ["events", "parents"])
@pytest.mark.parametrize("value", [bytearray(), memoryview(b""), "", None])
def test_whole_input_requires_original_exact_immutable_bytes(stream, value):
    events, parents = (value, b"") if stream == "events" else (b"", value)
    assert_refusal(events, parents, "INVALID_CONTEXT")


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("events_tail", "SOURCE_SCHEMA_FAILURE"),
        ("parents_tail", "SOURCE_SCHEMA_FAILURE"),
        ("event_unknown_key", "SOURCE_SCHEMA_FAILURE"),
        ("parent_unknown_key", "SOURCE_SCHEMA_FAILURE"),
        ("missing_join", "SOURCE_JOIN_FAILURE"),
        ("global_identity", "SOURCE_TOPOLOGY_FAILURE"),
        ("parent_reappearance", "SOURCE_TOPOLOGY_FAILURE"),
        ("source_reappearance", "SOURCE_TOPOLOGY_FAILURE"),
        ("source_bytes", "SOURCE_LIMIT"),
        ("parent_bytes", "SOURCE_LIMIT"),
    ],
)
def test_late_failure_is_atomic_before_any_carrier_mapping(fault, code, monkeypatch):
    first, last = claim(0), claim(1)
    events = [source(first), source(last)]
    parents = [
        parent(first),
        parent(first, row=0, status="applied"),
        parent(last),
        parent(last, row=0, status="applied"),
    ]
    if fault == "event_unknown_key":
        events[-1]["unknown"] = "private-authored-marker"
    elif fault == "parent_unknown_key":
        parents[-1]["unknown"] = "private-authored-marker"
    elif fault == "missing_join":
        parents[-1]["status"] = "filtered_symbol"
    elif fault == "global_identity":
        last["raw_sha256"] = "f" * 64
        events[-1] = source(last)
        parents[-2:] = [parent(last), parent(last, row=0, status="applied")]
    elif fault == "parent_reappearance":
        parents.append(parent(first))
    elif fault == "source_reappearance":
        events.append(source(first, 1))
    events_raw, parents_raw = b"".join(map(encoded, events)), b"".join(map(encoded, parents))
    if fault == "events_tail":
        events_raw += b'{"private-authored-marker":\n'
    elif fault == "parents_tail":
        parents_raw += b'{"private-authored-marker":\n'
    elif fault == "source_bytes":
        events_raw = b" " * (8 * MIB + 1)
    elif fault == "parent_bytes":
        parents_raw = b" " * (16 * MIB + 1)
    calls = []

    def forbidden_mapper(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("whole supplied input must validate before any mapping")

    monkeypatch.setattr(mapping_module, "map_actual_carrier", forbidden_mapper)
    assert_refusal(events_raw, parents_raw, code)
    assert calls == []


def test_mapper_receives_original_global_lines_and_exact_prior_returned_segment(monkeypatch):
    originals = [encoded(parent(claim(index), status="disconnect")) for index in range(3)]
    calls = []
    returned = [
        ActualCarrierResult("MAPPED_CARRIER", (b"one",), b"link-one", (), None, None, 19),
        ActualCarrierResult("REJECTED_CARRIER", (), b"link-two", (), "NONPOSITIVE_PRICE", 0, 19),
        ActualCarrierResult("MAPPED_CARRIER", (b"three",), b"link-three", (), None, None, 27),
    ]

    def authored_mapper(events, parents, *, source_profile_semantics_id, segment_before):
        calls.append((events, parents, source_profile_semantics_id, segment_before))
        return returned[len(calls) - 1]

    monkeypatch.setattr(mapping_module, "map_actual_carrier", authored_mapper)
    result = map_actual_inputs(
        b"", b"".join(originals), source_profile_semantics_id=PROFILE, segment_before=11
    )
    assert calls == [
        ((), (DtoLine(0, originals[0]),), PROFILE, 11),
        ((), (DtoLine(1, originals[1]),), PROFILE, 19),
        ((), (DtoLine(2, originals[2]),), PROFILE, 19),
    ]
    assert result.carrier_results == tuple(returned)
    pairs = zip(result.carrier_results, returned, strict=True)
    assert all(actual is expected for actual, expected in pairs)
    assert result.next_segment == 27


def test_real_disconnect_overflow_refuses_whole_result_without_wrapping():
    parents = encoded(parent(claim(0), status="disconnect"))
    assert_refusal(b"", parents, "SOURCE_LIMIT", segment_before=INT64_MAX)


@pytest.mark.parametrize(("extra_draft", "extra_atom"), [(0, 0), (1, 0), (0, 1)])
def test_cumulative_draft_and_link_budgets_have_separate_inclusive_16mib_boundaries(
    extra_draft, extra_atom, monkeypatch
):
    parents = b"".join(encoded(parent(claim(index), status="control")) for index in range(2))
    draft = b"d" * (8 * MIB)
    carrier_link = b"c" * (4 * MIB)
    atom_link = b"a" * (4 * MIB)
    returned = [
        ActualCarrierResult("MAPPED_CARRIER", (draft,), carrier_link, (atom_link,), None, None, 0),
        ActualCarrierResult(
            "MAPPED_CARRIER",
            (draft + b"d" * extra_draft,),
            carrier_link,
            (atom_link + b"a" * extra_atom,),
            None,
            None,
            0,
        ),
    ]
    calls = []

    def authored_mapper(*args, **kwargs):
        calls.append((args, kwargs))
        return returned[len(calls) - 1]

    monkeypatch.setattr(mapping_module, "map_actual_carrier", authored_mapper)
    if extra_draft or extra_atom:
        assert_refusal(b"", parents, "SOURCE_LIMIT")
    else:
        result = map_actual_inputs(b"", parents, source_profile_semantics_id=PROFILE)
        assert result.carrier_results == tuple(returned)
        draft_total = sum(len(raw) for item in result.carrier_results for raw in item.draft_records)
        link_total = sum(
            len(item.carrier_link) + sum(map(len, item.atom_links))
            for item in result.carrier_results
        )
        assert draft_total == 16 * MIB
        assert link_total == 16 * MIB
    assert len(calls) == 2


def test_rejection_links_spend_budget_and_overflow_stops_later_carriers(monkeypatch):
    parents = b"".join(encoded(parent(claim(index), status="control")) for index in range(3))
    huge = b"x" * (8 * MIB)
    returned = [
        ActualCarrierResult("REJECTED_CARRIER", (), huge, (huge,), "NONPOSITIVE_PRICE", 0, 0),
        ActualCarrierResult("MAPPED_CARRIER", (b"draft",), b"one-byte-over", (), None, None, 0),
    ]
    calls = []

    def authored_mapper(*args, **kwargs):
        calls.append((args, kwargs))
        assert len(calls) <= 2, "overflow cannot continue into later carriers"
        return returned[len(calls) - 1]

    monkeypatch.setattr(mapping_module, "map_actual_carrier", authored_mapper)
    assert_refusal(b"", parents, "SOURCE_LIMIT")
    assert len(calls) == 2


def direct_values():
    raw = encoded(parent(claim(0), status="control"))
    grouping = ActualInputGrouping((ActualInputCarrier((), (DtoLine(0, raw),)),))
    local = ActualCarrierResult("MAPPED_CARRIER", (b"draft",), b"link", (), None, None, 0)
    return grouping, local


def test_direct_result_is_deeply_immutable_but_never_a_validation_credential():
    grouping, local = direct_values()
    result = ActualInputMapping(grouping, (local,), 0)
    for value in (result, result.grouping, result.grouping.carriers[0], local):
        assert is_dataclass(value) and not hasattr(value, "__dict__")
        assert not hasattr(value, "accepted") and not hasattr(value, "authority")
    with pytest.raises(FrozenInstanceError):
        result.grouping = ActualInputGrouping(())
    with pytest.raises(FrozenInstanceError):
        result.carrier_results = ()
    with pytest.raises(FrozenInstanceError):
        local.draft_records = ()
    with pytest.raises(FrozenInstanceError):
        result.grouping.carriers[0].parents[0].raw = b"changed"
    detached = list(result.carrier_results)
    detached.clear()
    assert result.carrier_results == (local,)
    assert local.draft_records == (b"draft",)


@pytest.mark.parametrize(
    "shape",
    [
        "grouping_object",
        "grouping_subclass",
        "result_list",
        "result_tuple_subclass",
        "result_object",
        "result_subclass",
        "missing_result",
        "extra_result",
        "negative_segment",
        "bool_segment",
        "float_segment",
        "overflow_segment",
    ],
)
def test_direct_result_requires_exact_immutable_shapes_alignment_and_nonbool_int64(shape):
    class GroupingSubclass(ActualInputGrouping):
        pass

    class ResultSubclass(ActualCarrierResult):
        pass

    class TupleSubclass(tuple):
        pass

    grouping, local = direct_values()
    results, segment = (local,), 0
    if shape == "grouping_object":
        grouping = object()
    elif shape == "grouping_subclass":
        grouping = GroupingSubclass(grouping.carriers)
    elif shape == "result_list":
        results = [local]
    elif shape == "result_tuple_subclass":
        results = TupleSubclass((local,))
    elif shape == "result_object":
        results = (object(),)
    elif shape == "result_subclass":
        results = (ResultSubclass("MAPPED_CARRIER", (), b"", (), None, None, 0),)
    elif shape == "missing_result":
        results = ()
    elif shape == "extra_result":
        results = (local, local)
    elif shape == "negative_segment":
        segment = -1
    elif shape == "bool_segment":
        segment = True
    elif shape == "float_segment":
        segment = 0.0
    elif shape == "overflow_segment":
        segment = 1 << 63
    with pytest.raises(ActualCarrierValidationError, match=r"^INVALID_CONTEXT$"):
        ActualInputMapping(grouping, results, segment)
