"""Independent synthetic source DTO examples; no real market input is opened."""

import copy
import hashlib
import json
from pathlib import Path

import pytest

from tickwitness.domain.data_evidence.sealed_dto_audit import (
    ACTUAL_PROFILE_ID,
    DISPOSITIONS_SHA256,
    FORMAT_ID,
    MAX_CHUNK_BYTES,
    MAX_INPUT_BYTES,
    MAX_RECORDS,
    MAX_RESULT_BYTES,
    MAX_TOTAL_BYTES,
    PROFILE_SHA256,
    SOURCE_EVENTS_SHA256,
    SealedDtoAuditValidationError,
    SyntheticDtoAuditBinding,
    audit_sealed_dto_streams,
    audit_synthetic_dto_streams,
)

_REQUEST = "e" * 64
_SCHEMA = "tardis-bitmex-offline-source-event/v2"
_DISPOSITION = "tardis-bitmex-offline-disposition/v2"
_NATIVE = (
    "exchange_timestamp",
    "exchange_timestamp_ns",
    "exchange_transact_time",
    "exchange_transact_time_ns",
    "exchange_primary_time",
    "exchange_primary_time_ns",
    "exchange_primary_time_field",
)


def origin(line=1, row=0):
    return {
        "raw_path": "raw-00.ndjson",
        "raw_sha256": "0" * 64,
        "byte_offset": (line - 1) * 100,
        "byte_length": 100,
        "line_number": line,
        "line_sha256": "1" * 64,
        "row_index": row,
    }


def event(kind="book", action="partial", line=1, row=0):
    result = {
        "schema": _SCHEMA,
        "kind": kind,
        "action": action,
        "symbol": "XBT_USDT",
        "origin": origin(line, row),
        "receive_timestamp": "1970-01-01T00:00:00Z",
        "receive_timestamp_ns": "0",
        "clock_basis": "vendor_receive_order",
        **dict.fromkeys(_NATIVE),
    }
    if kind in {"book", "trade"}:
        result.update(
            {
                "side": "Buy",
                "price": "12.500",
                "native_size": "3",
                "quantity_btc": {"numerator": "3", "denominator": "100000000"},
                "order_lot_ratio": {"numerator": "3", "denominator": "10000"},
                "order_grid_integral": False,
            }
        )
    if kind == "book":
        result["native_id"] = "7"
    elif kind == "trade":
        result.update(
            {
                "trade_id": "synthetic-trade",
                "new_trade": action == "insert",
                "duplicate_trade_id": False,
                "conflicting_trade_id": False,
            }
        )
    elif kind == "instrument":
        result["observed_fields"] = {"symbol": "XBT_USDT", "tickSize": "0.5"}
    return result


def disposition(kind="line", status="parsed", line=1, row=None, **extra):
    result = {"schema": _DISPOSITION, "kind": kind, "origin": origin(line, row), "status": status}
    if status != "disconnect" and not (kind == "row" and status == "unsupported"):
        result["uninterpreted_fields"] = []
    result.update(extra)
    return result


def encoded(rows):
    return b"".join(
        json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        + b"\n"
        for row in rows
    )


def binding_for(source, dispositions, **overrides):
    values = {
        "profile_id": "synthetic-domain-test",
        "source_events_bytes": len(source),
        "source_events_sha256": hashlib.sha256(source).hexdigest(),
        "dispositions_bytes": len(dispositions),
        "dispositions_sha256": hashlib.sha256(dispositions).hexdigest(),
    }
    values.update(overrides)
    return SyntheticDtoAuditBinding(**values)


def chunks(data, size=MAX_CHUNK_BYTES):
    return (data[i : i + size] for i in range(0, len(data), size))


def audit_bytes(source, dispositions, *, binding=None, source_chunks=None, row_chunks=None):
    return audit_synthetic_dto_streams(
        chunks(source) if source_chunks is None else source_chunks,
        chunks(dispositions) if row_chunks is None else row_chunks,
        binding=binding or binding_for(source, dispositions),
        contract_sha256=PROFILE_SHA256,
        request_sha256=_REQUEST,
    )


def audit_rows(events, dispositions):
    return audit_bytes(encoded(events), encoded(dispositions))


def applied_rows(line=1, count=1):
    return [disposition(line=line)] + [
        disposition("row", "applied", line, row=i) for i in range(count)
    ]


def code(report):
    return report["findings"]["samples"][0]["code"]


def test_complete_counts_identity_closed_gates_and_profile_pin():
    report = audit_rows([event()], applied_rows())
    assert report["completion"] == "COMPLETE"
    assert report["format_id"] == FORMAT_ID
    assert report["source_role"] == "synthetic"
    assert report["counts"]["events"] == report["counts"]["joined_events"] == 1
    assert report["counts"]["dispositions"] == 2
    assert report["counts"]["product_records_emitted"] == 0
    assert report["input_immutability"]["status"] == "NOT_EVALUATED"
    path = Path(__file__).parents[2] / "research/contracts/sealed-source-dto-audit-v1.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PROFILE_SHA256
    profile = json.loads(raw)
    assert set(report) == set(profile["report"]["closed_top_fields"])
    expected = profile["report"]["gate_values"]
    assert report["gates"] == expected
    for key, value in expected.items():
        assert type(report["gates"][key]) is type(value)
    assert all(row["hash_status"] == "MATCH" for row in report["inputs"].values())
    assert report["findings"] == {
        "total_observed": 0,
        "samples": [],
        "truncated": False,
        "unexamined_tail": False,
    }


@pytest.mark.parametrize(
    "kind,action,bucket",
    [
        ("book", "partial", "book"),
        ("book", "insert", "book"),
        ("book", "update", "book"),
        ("book", "delete", "book"),
        ("trade", "partial", "trade_seed"),
        ("trade", "insert", "trade_insert"),
        ("instrument", "partial", "instrument"),
        ("instrument", "insert", "instrument"),
        ("instrument", "update", "instrument"),
        ("instrument_delete", "delete", "instrument_delete"),
    ],
)
def test_source_variants_are_observations_without_unit_recalculation(kind, action, bucket):
    row = event(kind, action)
    if kind in {"book", "trade"}:
        row["price"] = "-0.0e+18"
    report = audit_rows([row], applied_rows())
    assert report["completion"] == "COMPLETE"
    assert report["counts"][bucket] == 1
    assert report["gates"]["unit_money_cash_or_native_qualification"] == "NOT_PERFORMED"


@pytest.mark.parametrize("status", ["parsed", "control", "unsupported", "disconnect", "rejected"])
@pytest.mark.parametrize("with_names", [False, True])
def test_line_shapes_and_rejected_two_variants(status, with_names):
    row = disposition(status=status)
    if status == "rejected":
        row["reason"] = "synthetic_rejection"
        if not with_names:
            row.pop("uninterpreted_fields")
    elif status == "disconnect":
        if with_names:
            row["uninterpreted_fields"] = []
    elif with_names:
        row["uninterpreted_fields"] = ["synthetic_field"]
    report = audit_rows([], [row])
    expected = "REFUSED" if status == "disconnect" and with_names else "COMPLETE"
    assert report["completion"] == expected


@pytest.mark.parametrize(
    "status,bucket",
    [
        ("filtered_symbol", "filtered_rows"),
        ("unsupported", "unsupported_rows"),
        ("not_applied_atomic_message", "atomic_not_applied_rows"),
        ("future_valid_reason", "other_reason_rows"),
    ],
)
def test_non_applied_rows_are_counted_without_promoting_unknown_reason(status, bucket):
    rows = [disposition(), disposition("row", status, row=0)]
    report = audit_rows([], rows)
    assert report["completion"] == "COMPLETE"
    assert report["counts"][bucket] == 1
    assert report["counts"]["applied_rows"] == 0
    assert "future_valid_reason" not in json.dumps(report)


def test_event_row_gaps_are_legal_but_parent_rows_remain_contiguous():
    rows = [
        disposition(),
        disposition("row", "filtered_symbol", row=0),
        disposition("row", "applied", row=1),
    ]
    report = audit_rows([event(row=1)], rows)
    assert report["completion"] == "COMPLETE"
    assert report["counts"]["filtered_rows"] == 1


def test_repeated_content_ids_and_carrier_book_atoms_are_not_deduplicated():
    first, second = event(row=0), event(row=1)
    report = audit_rows([first, second], applied_rows(count=2))
    assert report["completion"] == "COMPLETE"
    assert report["counts"]["events"] == 2
    assert report["carrier_inventory"]["book_carriers_by_action"]["partial"] == 1
    assert report["carrier_inventory"]["parent_carriers"] == 1
    assert report["gates"]["full_product_crosswalk"] == "NOT_CREATED"


def test_opaque_zero_event_carrier_is_complete_accounting_but_state_unknown():
    row = disposition(uninterpreted_fields=["private-control-sentinel"])
    report = audit_rows([], [row])
    assert report["completion"] == "COMPLETE"
    assert report["opaque_inventory"]["parsed_zero_event_carriers"] == 1
    assert report["opaque_inventory"]["uninterpreted_name_occurrences"] == 1
    assert report["gates"]["unrecorded_control_values_scope_time"] == "UNKNOWN"
    assert "private-control-sentinel" not in json.dumps(report)


@pytest.mark.parametrize(
    "variant",
    [
        "missing_parent",
        "row_before_line",
        "duplicate_line",
        "row_gap",
        "duplicate_row",
        "missing_event",
        "nonapplied_event",
        "rejected_applied",
        "reversed_carriers",
        "source_reappears",
    ],
)
def test_parent_and_occurrence_conservation_refusals(variant):
    events = [event()]
    rows = applied_rows()
    if variant == "missing_parent":
        rows = []
    elif variant == "row_before_line":
        rows.reverse()
    elif variant == "duplicate_line":
        rows.insert(1, disposition())
    elif variant == "row_gap":
        rows[1]["origin"]["row_index"] = 1
    elif variant == "duplicate_row":
        rows.append(copy.deepcopy(rows[-1]))
    elif variant == "missing_event":
        events = []
    elif variant == "nonapplied_event":
        rows[1]["status"] = "filtered_symbol"
    elif variant == "rejected_applied":
        rows[0] = disposition(status="rejected", reason="bad_message")
    elif variant == "reversed_carriers":
        events.append(event(line=2))
        rows = applied_rows(line=2) + applied_rows(line=1)
    elif variant == "source_reappears":
        events.extend([event(line=2), event(line=1, row=1)])
        rows = applied_rows(count=2) + applied_rows(line=2)
    report = audit_rows(events, rows)
    assert report["completion"] == "REFUSED"
    assert report["count_scope"] == "VALIDATED_PREFIX"
    assert code(report) in {
        "PARENT_DISPOSITION_MISMATCH",
        "ATOM_ROW_ACCOUNTING_MISMATCH",
        "ORIGIN_CONFLICT",
    }
    assert report["gates"]["DataReady"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("raw_sha256", "2" * 64),
        ("byte_length", 101),
        ("line_sha256", "3" * 64),
        ("line_number", 2),
        ("byte_offset", 100),
    ],
)
def test_physical_coordinates_cannot_be_relabelled(field, value):
    rows = applied_rows()
    rows[0]["origin"][field] = value
    report = audit_rows([event()], rows)
    assert report["completion"] == "REFUSED"
    assert code(report) == "ORIGIN_CONFLICT"


@pytest.mark.parametrize(
    "field,value",
    [
        ("price", 1),
        ("price", "1e19"),
        ("price", "01"),
        ("price", "1."),
        ("price", "1" * 81),
        ("native_size", "-1"),
        ("native_size", "01"),
        ("native_size", "9223372036854775808"),
        ("native_id", True),
        ("order_grid_integral", 0),
        ("order_grid_integral", True),
        ("receive_timestamp", "1970-01-01T00:00:00+00:00"),
        ("receive_timestamp_ns", "-0"),
        ("clock_basis", "fabricated"),
        ("schema", "future-source-schema"),
        ("side", "Unknown"),
    ],
)
def test_closed_source_types_and_lexemes(field, value):
    row = event()
    row[field] = value
    report = audit_rows([row], applied_rows())
    assert report["completion"] == "REFUSED"
    assert report["findings"]["samples"][0]["field_pointer"] in {"/" + field, "/symbol"}


@pytest.mark.parametrize(
    "rational",
    [
        {"numerator": "2", "denominator": "4"},
        {"numerator": "0", "denominator": "2"},
        {"numerator": "-1", "denominator": "1"},
        {"numerator": "1", "denominator": "0"},
        {"numerator": "01", "denominator": "1"},
        {"numerator": str(1 << 256), "denominator": "1"},
        {"numerator": 1, "denominator": "1"},
        {"numerator": "1", "denominator": "1", "secret-key-sentinel": "secret-value"},
    ],
)
def test_rational_input_is_not_silently_reduced_or_coerced(rational):
    row = event()
    row["quantity_btc"] = rational
    report = audit_rows([row], applied_rows())
    assert report["completion"] == "REFUSED"
    text = json.dumps(report)
    assert "secret-key-sentinel" not in text and "secret-value" not in text


@pytest.mark.parametrize(
    "source_raw,expected",
    [
        (b"\xff\n", "INVALID_UTF8"),
        (b"\xef\xbb\xbf{}\n", "INVALID_JSONL_FRAMING"),
        (b"\n", "INVALID_JSONL_FRAMING"),
        (b"{}", "INVALID_JSONL_FRAMING"),
        (b"{\n", "MALFORMED_JSON"),
        (b'{"kind":1,"kind":2}\n', "DUPLICATE_JSON_KEY"),
        (b'{"x":1.5}\n', "MALFORMED_JSON"),
        (b'{"x":1e2}\n', "MALFORMED_JSON"),
        (b'{"x":NaN}\n', "MALFORMED_JSON"),
        (b'{"x":-1}\n', "INVALID_FIELD_TYPE"),
        (b'{"x":10000000000000000000}\n', "INVALID_FIELD_TYPE"),
        (b"[" * 33 + b"0" + b"]" * 33 + b"\n", "JSON_DEPTH_LIMIT"),
    ],
)
def test_framing_and_parser_refusals_keep_safe_reports(source_raw, expected):
    report = audit_bytes(source_raw, b"")
    assert report["completion"] == "REFUSED"
    assert code(report) == expected
    assert report["count_scope"] == "VALIDATED_PREFIX"
    assert report["counts"]["events"] == 0
    assert report["counts"]["unmatched_events"] is None


def test_hash_mismatch_is_not_complete_despite_complete_valid_rows():
    source, rows = encoded([event()]), encoded(applied_rows())
    binding = binding_for(source, rows, source_events_sha256="a" * 64)
    report = audit_bytes(source, rows, binding=binding)
    assert report["completion"] == "REFUSED"
    assert code(report) == "INPUT_IDENTITY_MISMATCH"
    assert report["inputs"]["source_events"]["eof_seen"] is True
    assert report["inputs"]["source_events"]["hash_status"] == "MISMATCH"
    assert report["counts"]["events"] == 1
    assert report["findings"]["unexamined_tail"] is True


def test_iterator_error_preserves_validated_source_prefix_without_exception_echo():
    source, rows = encoded([event()]), encoded(applied_rows())

    def broken():
        yield rows[: rows.index(b"\n") + 1]
        raise OSError("private-error-sentinel")

    report = audit_bytes(source, rows, row_chunks=broken())
    assert report["completion"] == "INCOMPLETE"
    assert code(report) == "INPUT_IO_ERROR"
    assert report["counts"]["events"] == 1
    assert report["counts"]["line_dispositions"] == 1
    assert report["counts"]["unmatched_events"] is None
    assert report["inputs"]["dispositions"]["eof_seen"] is False
    assert "private-error-sentinel" not in json.dumps(report)


@pytest.mark.parametrize("chunk", [b"", b"x" * (MAX_CHUNK_BYTES + 1), "not-bytes", True])
def test_invalid_chunk_is_refused_without_parsing(chunk):
    report = audit_bytes(b"", b"", source_chunks=iter([chunk]))
    assert report["completion"] == "REFUSED"
    assert code(report) == "INPUT_LIMIT_EXCEEDED"


def test_utf8_split_and_tiny_chunks_do_not_change_result():
    row = event("trade", "insert")
    row["trade_id"] = "synthetic-\u03bb"
    source = json.dumps(row, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"
    rows = encoded(applied_rows())
    report = audit_bytes(source, rows, source_chunks=chunks(source, 1), row_chunks=chunks(rows, 1))
    normal = audit_bytes(source, rows)
    assert report == normal
    assert report["completion"] == "COMPLETE"
    assert "synthetic-" not in json.dumps(report["findings"])


@pytest.mark.parametrize(
    "overrides",
    [
        {"profile_id": ACTUAL_PROFILE_ID},
        {"source_events_sha256": SOURCE_EVENTS_SHA256},
        {"dispositions_sha256": DISPOSITIONS_SHA256},
        {"source_events_bytes": True},
        {"source_events_bytes": -1},
        {"source_events_bytes": MAX_INPUT_BYTES + 1},
        {"source_events_sha256": "SECRET-BINDING-SENTINEL"},
    ],
)
def test_synthetic_binding_cannot_use_actual_or_invalid_identity(overrides):
    with pytest.raises(SealedDtoAuditValidationError) as caught:
        binding_for(b"", b"", **overrides)
    assert caught.value.code == "INVALID_BINDING"
    assert "SECRET-BINDING-SENTINEL" not in str(caught.value)


def test_invalid_contract_or_request_never_consumes_an_iterator():
    class Untouched:
        def __iter__(self):
            pytest.fail("invalid binding consumed input")

    for contract, request in [("0" * 64, _REQUEST), (PROFILE_SHA256, "secret-request")]:
        with pytest.raises(SealedDtoAuditValidationError):
            audit_sealed_dto_streams(
                Untouched(), Untouched(), contract_sha256=contract, request_sha256=request
            )


def test_actual_entry_has_no_binding_override_and_rejects_fixture_hash():
    report = audit_sealed_dto_streams(
        [], [], contract_sha256=PROFILE_SHA256, request_sha256=_REQUEST
    )
    assert report["completion"] == "REFUSED"
    assert report["source_role"] == "development_exposed"
    assert report["input_profile"] == ACTUAL_PROFILE_ID
    assert report["inputs"]["source_events"]["expected_sha256"] == SOURCE_EVENTS_SHA256
    assert code(report) == "INPUT_IDENTITY_MISMATCH"


def test_error_location_is_bounded_ascii_and_unknown_values_never_reflected():
    row = event()
    row["private-unknown-field-sentinel"] = "private-market-value-sentinel"
    report = audit_rows([row], applied_rows())
    text = json.dumps(report)
    assert "private-unknown-field-sentinel" not in text
    assert "private-market-value-sentinel" not in text
    assert report["findings"]["samples"][0]["field_pointer"] == "/<unknown>"
    error = SealedDtoAuditValidationError(
        "MALFORMED_JSON", "source_events", 1, "/private-secret-value!"
    )
    assert error.field_pointer == "/"
    assert "private-secret" not in str(error)
    assert len(str(error).encode("ascii")) < 512


def test_frozen_limits_and_report_size_have_explicit_units():
    assert MAX_INPUT_BYTES == 16 * 1024 * 1024
    assert MAX_TOTAL_BYTES == 24 * 1024 * 1024
    assert MAX_RECORDS == 100_000
    assert MAX_RESULT_BYTES == 1024 * 1024
    report = audit_rows([event()], applied_rows())
    serialized = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    assert len(serialized) < MAX_RESULT_BYTES


@pytest.mark.parametrize("mode", ["timestamp", "transactTime", "both", "bad_pair", "bad_primary"])
def test_native_time_selection_is_only_recorded_equality(mode):
    row = event()
    raw, ns = "1970-01-01T00:00:00Z", "999"
    if mode in {"timestamp", "both", "bad_pair", "bad_primary"}:
        row["exchange_timestamp"], row["exchange_timestamp_ns"] = raw, ns
        row["exchange_primary_time"], row["exchange_primary_time_ns"] = raw, ns
        row["exchange_primary_time_field"] = "timestamp"
    if mode in {"transactTime", "both"}:
        row["exchange_transact_time"] = "1970-01-02T00:00:00Z"
        row["exchange_transact_time_ns"] = "-1"
        if mode == "transactTime":
            row["exchange_primary_time"] = row["exchange_transact_time"]
            row["exchange_primary_time_ns"] = "-1"
            row["exchange_primary_time_field"] = "transactTime"
    if mode == "bad_pair":
        row["exchange_timestamp_ns"] = None
    elif mode == "bad_primary":
        row["exchange_primary_time_ns"] = "1"
    report = audit_rows([row], applied_rows())
    assert report["completion"] == ("REFUSED" if mode.startswith("bad_") else "COMPLETE")
    assert report["gates"]["PIT_cutoff_or_historical_availability"] == "NOT_EVALUATED"


@pytest.mark.parametrize(
    "second", [event("book", "insert", row=1), event("instrument", "partial", row=1)]
)
def test_whole_carrier_book_candidate_refuses_mixed_variants(second):
    report = audit_rows([event(), second], applied_rows(count=2))
    assert report["completion"] == "REFUSED"
    assert code(report) == "INVALID_VARIANT_RELATION"
    assert report["counts"]["events"] == 1
    assert report["count_scope"] == "VALIDATED_PREFIX"


@pytest.mark.parametrize(
    "arguments",
    [
        ([], {}, {}, []),
        (None, None, True, None),
        ("MALFORMED_JSON", "source_events", 1, "/ascii_private_sentinel"),
        ("MALFORMED_JSON", "source_events", 1, "/origin/ascii_private_sentinel"),
        ("MALFORMED_JSON", "source_events", 1, "/origin/\u0661"),
    ],
)
def test_error_constructor_accepts_no_untrusted_location_components(arguments):
    error = SealedDtoAuditValidationError(*arguments)
    assert error.field_pointer == "/"
    assert error.code in {"MALFORMED_JSON", "INVALID_FIELD_TYPE"}
    assert "ascii_private_sentinel" not in str(error)
    assert str(error).isascii()


def test_error_constructor_keeps_only_known_app_or_numeric_components():
    pointer = "/input_immutability/source_events/final_snapshot/mtime_ns"
    error = SealedDtoAuditValidationError("INPUT_CHANGED", field_pointer=pointer)
    assert error.field_pointer == pointer
    error = SealedDtoAuditValidationError(
        "UNKNOWN_FIELD_OR_SCHEMA", field_pointer="/origin/<unknown>"
    )
    assert error.field_pointer == "/origin/<unknown>"


@pytest.mark.parametrize(
    "changes",
    [
        {"observed_fields": {"symbol": "XBT_USDT", "minNotional": None, "timestamp": None}},
        {"observed_fields": {"symbol": "XBT_USDT", "underlyingToPositionMultiplier": "1e-8"}},
        {"observed_fields": {"symbol": "XBT_USDT", "tickSize": "-0.0000"}},
    ],
)
def test_instrument_observed_absence_null_and_lexemes_are_not_product_rules(changes):
    row = event("instrument")
    row.update(changes)
    report = audit_rows([row], applied_rows())
    assert report["completion"] == "COMPLETE"
    assert report["counts"]["instrument"] == 1
    assert report["gates"]["state_reconstruction"] == "NOT_PERFORMED"


@pytest.mark.parametrize(
    "changes",
    [
        {"new_trade": False},
        {"conflicting_trade_id": True},
        {"duplicate_trade_id": 1},
        {"trade_id": ""},
    ],
)
def test_trade_flags_are_explicit_internal_relations(changes):
    row = event("trade", "insert")
    row.update(changes)
    assert audit_rows([row], applied_rows())["completion"] == "REFUSED"


def test_size_excess_is_counted_and_refused_without_complete_hash_claim():
    source, rows = encoded([event()]), encoded(applied_rows())
    fixed = binding_for(source, rows, source_events_bytes=len(source) - 1)
    report = audit_bytes(source, rows, binding=fixed)
    assert report["completion"] == "REFUSED"
    assert code(report) == "INPUT_LIMIT_EXCEEDED"
    assert report["inputs"]["source_events"]["observed_bytes"] == len(source)
    assert report["inputs"]["source_events"]["hash_status"] == "NOT_EVALUATED"
    assert report["findings"]["unexamined_tail"] is True


def test_source_carrier_reappearance_cannot_be_repaired_by_sorting():
    events = [event(line=1), event(line=2), event(line=1, row=1)]
    report = audit_rows(events, applied_rows(count=2) + applied_rows(line=2))
    assert report["completion"] == "REFUSED"
    assert code(report) == "ORIGIN_CONFLICT"
    assert report["counts"]["events"] == 2


def test_rejected_reason_is_only_an_opaque_occurrence_without_name_or_value_output():
    rows = [disposition(status="rejected", reason="private_reason_sentinel")]
    report = audit_rows([], rows)
    assert report["completion"] == "COMPLETE"
    assert report["opaque_inventory"]["line_rejected"] == 1
    assert report["opaque_inventory"]["other_reason_occurrences"] == 1
    assert report["counts"]["other_reason_rows"] == 0
    assert "private_reason_sentinel" not in json.dumps(report)


def test_duplicate_source_origin_is_an_occurrence_error_not_content_deduplication():
    report = audit_rows([event(), event()], applied_rows())
    assert report["completion"] == "REFUSED"
    assert code(report) == "ATOM_ROW_ACCOUNTING_MISMATCH"
    assert report["counts"]["ambiguous_events"] == 1
    assert report["counts"]["events"] == 1


@pytest.mark.parametrize("names", [["z", "a"], ["same", "same"], [True], "private-name"])
def test_uninterpreted_names_are_closed_sorted_unique_but_never_output(names):
    report = audit_rows([], [disposition(uninterpreted_fields=names)])
    assert report["completion"] == "REFUSED"
    assert "private-name" not in json.dumps(report)


def test_complete_eofs_with_missing_join_report_actual_unmatched_count():
    report = audit_rows([event()], [])
    assert report["completion"] == "REFUSED"
    assert all(item["eof_seen"] for item in report["inputs"].values())
    assert report["counts"]["unmatched_events"] == 1
    assert report["counts"]["joined_events"] == 0
    assert report["findings"]["unexamined_tail"] is False
