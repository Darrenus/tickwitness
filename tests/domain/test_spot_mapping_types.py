"""Synthetic source grammar and exact-time oracles, without mapper execution."""

import hashlib
import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from spot_mapping_fixtures import (
    CONTRACT_SHA256,
    PRODUCT_SPOT_CONTRACT_SHA256,
    disposition,
    encode_request,
    event,
    make_request,
)

from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    MAX_REQUEST_BYTES,
    MAX_TRANSPORT_BYTES,
    ExactRational,
    ProductRepresentationError,
    SpotSourceMappingValidationError,
    UtcTime,
    exact_decimal,
    exact_utc_ns,
    parse_synthetic_source_mapping,
)


def parsed(events=None, parents=None):
    return parse_synthetic_source_mapping(
        encode_request(make_request(events=events, parents=parents))
    )


def invalid(document, code=None):
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        parse_synthetic_source_mapping(encode_request(document))
    if code is not None:
        assert caught.value.code == code
    return caught.value


def test_profile_identity_and_limits_are_exact():
    profile = (
        Path(__file__).resolve().parents[2]
        / "research/contracts/synthetic-spot-source-mapping-v1.json"
    )
    assert hashlib.sha256(profile.read_bytes()).hexdigest() == CONTRACT_SHA256
    assert PRODUCT_SPOT_CONTRACT_SHA256.startswith("00acd421")
    assert MAX_REQUEST_BYTES == 256 * 1024
    assert MAX_TRANSPORT_BYTES == 2 * 1024 * 1024 + 4096


def test_all_six_variants_have_immutable_exact_source_values():
    request = encode_request()
    source = parse_synthetic_source_mapping(request)
    assert source.request_sha256 == hashlib.sha256(request).hexdigest()
    assert len(source.events) == 6 and len(source.parents) == 14
    assert source.events[0].priced.price == ExactRational(1, 2)
    assert source.events[1].priced.price == ExactRational(-5, 2)
    assert source.events[0].priced.native_id == source.events[1].priced.native_id == "7"
    assert source.events[3].trade.duplicate_trade_id is True
    assert source.events[3].trade.conflicting_trade_id is True
    assert source.events[0].origin.row_index == 0
    assert source.events[1].origin.row_index == 2
    assert source.events[0].priced.quantity_btc == ExactRational(3, 100000000)
    assert source.events[4].observed_fields[0].name == "lotSize"
    fields = {f.name: f for f in source.events[4].observed_fields}
    assert fields["symbol"].lexeme == "XBT_USDT"
    assert fields["underlyingToPositionMultiplier"].value == ExactRational(0, 1)
    assert fields["minNotional"].value == ExactRational(-1, 1)
    assert fields["minOrderQty"].value is None
    assert fields["timestamp"].value == UtcTime("1970-01-01T00:00:00Z", None)
    with pytest.raises(FrozenInstanceError):
        source.case_id = "changed"
    with pytest.raises(FrozenInstanceError):
        source.events[0].origin.carrier.raw_path = "changed"
    assert isinstance(source.events, tuple) and isinstance(source.parents, tuple)
    assert isinstance(source.events[4].observed_fields, tuple)


def test_original_line_identity_includes_exact_whitespace_and_lf():
    document = make_request()
    lines = document["source_events_jsonl"].splitlines(keepends=True)
    lines[0] = " " + lines[0]
    document["source_events_jsonl"] = "".join(lines)
    raw = encode_request(document) + b" \t\n"
    source = parse_synthetic_source_mapping(raw)
    assert source.request_sha256 == hashlib.sha256(raw).hexdigest()
    assert source.source_events_bytes == document["source_events_jsonl"].encode()
    assert source.events[0].line_sha256 == hashlib.sha256(lines[0].encode()).hexdigest()
    for parent, line in zip(
        source.parents, source.dispositions_bytes.splitlines(keepends=True), strict=True
    ):
        assert parent.line_sha256 == hashlib.sha256(line).hexdigest()


@pytest.mark.parametrize(
    "field,value",
    [
        ("format_id", "tickwitness.spot-observations.v1"),
        ("schema_version", True),
        ("schema_version", "1"),
        ("schema_version", 2),
        ("contract_sha256", "0" * 64),
        ("product_spot_contract_sha256", "0" * 64),
        ("source_role", "development_exposed"),
        ("case_id", "../secret"),
    ],
)
def test_unknown_binding_or_types_are_not_coerced(field, value):
    document = make_request()
    document[field] = value
    invalid(document)


def test_request_only_accepts_closed_fields_and_no_injected_payload_in_diagnostic():
    document = make_request()
    document["PRIVATE_MARKER_9847"] = "SECRET_VALUE_7391"
    error = invalid(document, "UNKNOWN_FIELD_OR_SCHEMA")
    assert "PRIVATE_MARKER" not in str(error) and "SECRET_VALUE" not in str(error)
    assert "<unknown>" in error.field_pointer


@pytest.mark.parametrize(
    "raw,code",
    [
        (b"\xff", "INVALID_UTF8"),
        (b"\xef\xbb\xbf{}", "INVALID_UTF8"),
        (b'{"a":1,"a":2}', "DUPLICATE_JSON_KEY"),
        (b'{"a":1.0}', "INVALID_JSON"),
        (b'{"a":1e1}', "INVALID_JSON"),
        (b'{"a":NaN}', "INVALID_JSON"),
        (b'{"a":Infinity}', "INVALID_JSON"),
        (b'{"a":1234567890123456789012}', "INVALID_SOURCE_LEXEME"),
        (b'{"a":"\\ud800"}', "INVALID_UTF8"),
        (b"[]" * 2, "INVALID_JSON"),
    ],
)
def test_request_lexical_refusal_is_bounded(raw, code):
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        parse_synthetic_source_mapping(raw)
    assert caught.value.code == code


@pytest.mark.parametrize("levels,code", [(15, "UNKNOWN_FIELD_OR_SCHEMA"), (16, "JSON_DEPTH_LIMIT")])
def test_nested_dict_scalar_and_key_depth_has_no_reset_or_extra_layer(levels, code):
    value = 0
    for _ in range(levels):
        value = {"a": value}
    with pytest.raises(SpotSourceMappingValidationError) as caught:
        parse_synthetic_source_mapping(json.dumps(value).encode())
    assert caught.value.code == code


def test_depth_counts_scalar_property_beyond_sixteen():
    # Sixteen containers plus their scalar leaf is depth17, not depth16.
    raw = b"[" * 16 + b"0" + b"]" * 16
    with pytest.raises(SpotSourceMappingValidationError, match="JSON_DEPTH_LIMIT"):
        parse_synthetic_source_mapping(raw)


@pytest.mark.parametrize("field", ["source_events_jsonl", "parent_dispositions_jsonl"])
@pytest.mark.parametrize("mode", ["empty", "missing_lf", "blank", "cr", "bom"])
def test_embedded_stream_framing(field, mode):
    document = make_request()
    value = document[field]
    document[field] = {
        "empty": "",
        "missing_lf": value[:-1],
        "blank": "\n" + value,
        "cr": value.replace("\n", "\r\n"),
        "bom": "\ufeff" + value,
    }[mode]
    invalid(document, "INVALID_JSONL_FRAMING")


def test_malformed_source_tail_refuses_whole_not_partial_source():
    document = make_request()
    document["source_events_jsonl"] += '{"private":\n'
    invalid(document, "INVALID_JSON")


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema", "not-synthetic/v2"),
        ("symbol", "EURUSD"),
        ("clock_basis", "native"),
        ("kind", "unknown"),
        ("native_size", "01"),
        ("native_id", "-1"),
        ("native_size", "9223372036854775808"),
        ("side", "buy"),
        ("order_grid_integral", 0),
        ("price", 0.5),
    ],
)
def test_source_closed_types_and_lexemes(field, value):
    row = event()
    row[field] = value
    invalid(
        make_request(events=[row], parents=[disposition(), disposition("row", "applied", row=0)])
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("row_index", True),
        ("row_index", -1),
        ("byte_length", 0),
        ("raw_path", "/tmp/data"),
        ("raw_sha256", "A" * 64),
    ],
)
def test_origin_values_remain_safe_logical_coordinates(field, value):
    row = event()
    row["origin"][field] = value
    invalid(make_request(events=[row]))


@pytest.mark.parametrize(
    "value",
    [
        {"numerator": "2", "denominator": "4"},
        {"numerator": "0", "denominator": "2"},
        {"numerator": "-1", "denominator": "1"},
        {"numerator": "01", "denominator": "1"},
        {"numerator": "1", "denominator": "0"},
        {"numerator": str(1 << 256), "denominator": "1"},
    ],
)
def test_quantity_rational_input_is_canonical_not_silently_reduced(value):
    row = event()
    row["quantity_btc"] = value
    invalid(make_request(events=[row]), "INVALID_SOURCE_LEXEME")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("0", (0, 1)),
        ("-0.000", (0, 1)),
        ("-2.50", (-5, 2)),
        ("0.00000001", (1, 100000000)),
        ("1.25e+2", (125, 1)),
        ("1e-18", (1, 10**18)),
        ("0.1234567890123456789", (1234567890123456789, 10**19)),
        ("9" * 79, (int("9" * 79), 1)),
    ],
)
def test_decimal_conversion_is_exact_and_does_not_apply_product_bit_limit(text, expected):
    assert exact_decimal(text) == ExactRational(*expected)


@pytest.mark.parametrize(
    "text", ["+1", "01", ".5", "1.", " 1", "NaN", "1e19", "1e-19", "1e999999999999999999", "9" * 81]
)
def test_decimal_grammar_bounds_before_large_integer_or_power(text):
    with pytest.raises(SpotSourceMappingValidationError, match="INVALID_SOURCE_LEXEME"):
        exact_decimal(text)


@pytest.mark.parametrize(
    "lexeme,published",
    [
        ("1970-01-01T00:00:00Z", "0"),
        ("1969-12-31T23:59:59.999999999Z", "-1"),
        ("1970-01-01T00:00:00.000000001Z", "1"),
        ("1970-01-01T00:00:00.5Z", "500000000"),
        ("2000-02-29T00:00:00Z", "951782400000000000"),
        ("2038-01-19T03:14:07Z", "2147483647000000000"),
        ("2262-04-11T23:47:16.854775807Z", "9223372036854775807"),
        ("1677-09-21T00:12:43.145224192Z", "-9223372036854775808"),
    ],
)
def test_exact_utc_oracles_no_float_or_pre_epoch_truncation(lexeme, published):
    assert exact_utc_ns(UtcTime(lexeme, published)) == int(published)


@pytest.mark.parametrize(
    "lexeme,published,code",
    [
        ("1900-02-29T00:00:00Z", "0", "INVALID_UTC_CALENDAR"),
        ("1970-01-01T00:00:60Z", "0", "INVALID_UTC_CALENDAR"),
        ("1970-13-01T00:00:00Z", "0", "INVALID_UTC_CALENDAR"),
        ("1970-01-01T00:00:00Z", "1", "UTC_NS_MISMATCH"),
        ("1970-01-01T00:00:00Z", None, "UTC_NS_MISMATCH"),
        (None, "0", "UTC_NS_MISMATCH"),
        ("2262-04-11T23:47:16.854775808Z", "9223372036854775808", "UTC_OUT_OF_RANGE"),
    ],
)
def test_product_utc_error_is_separate_from_whole_input_refusal(lexeme, published, code):
    with pytest.raises(ProductRepresentationError) as caught:
        exact_utc_ns(UtcTime(lexeme, published))
    assert caught.value.code == code
    assert not isinstance(caught.value, SpotSourceMappingValidationError)


def test_source_utc_semantics_are_not_lost_by_parser():
    row = event()
    row.update(exchange_timestamp="1900-02-29T00:00:00Z", exchange_timestamp_ns=None)
    source = parsed([row], [disposition(), disposition("row", "applied", row=0)])
    assert source.events[0].native_times.timestamp == UtcTime("1900-02-29T00:00:00Z", None)
    with pytest.raises(ProductRepresentationError, match="INVALID_UTC_CALENDAR"):
        exact_utc_ns(source.events[0].native_times.timestamp)


def test_observed_timestamp_has_no_fabricated_published_ns_or_effective_time():
    observation = UtcTime("1970-01-01T00:00:00Z", None)
    assert exact_utc_ns(observation, published_ns_required=False) == 0
    assert observation.ns is None
    with pytest.raises(ProductRepresentationError, match="UTC_NS_MISMATCH"):
        exact_utc_ns(observation)


@pytest.mark.parametrize("mutation", ["new", "conflict", "grid"])
def test_source_flag_relations_refuse_without_reclassifying_product(mutation):
    row = event("trade", "insert")
    if mutation == "new":
        row["new_trade"] = False
    elif mutation == "conflict":
        row["conflicting_trade_id"] = True
    else:
        row["order_grid_integral"] = True
    invalid(make_request(events=[row]), "SOURCE_RELATION")


def test_opaque_status_and_exact_atomic_status_are_retained_not_inferred():
    parents = [disposition(), disposition("row", "not_applied_atomic_message", row=0)]
    result = parsed([event()], parents)
    # Parser owns shapes only; mapper independently rejects this orphan event later.
    assert result.parents[1].status == "not_applied_atomic_message"
    assert result.parents[1].uninterpreted_fields == ()


@pytest.mark.parametrize(
    "parents",
    [
        [disposition(status="disconnect", uninterpreted_fields=[])],
        [disposition(status="rejected") | {"reason": "BAD_REASON"}],
        [disposition(uninterpreted_fields=["z", "a"])],
        [disposition(uninterpreted_fields=["a", "a"])],
        [disposition("row", "unsupported", row=0, uninterpreted_fields=[])],
    ],
)
def test_disposition_closed_status_specific_shapes(parents):
    invalid(make_request(parents=parents))


def test_known_null_absence_and_original_rule_lexemes_remain_distinct():
    row = event("instrument", "update")
    row["observed_fields"] = {"symbol": "XBT_USDT", "lotSize": None, "tickSize": "-0.500"}
    source = parsed([row], [disposition(), disposition("row", "applied", row=0)])
    fields = {f.name: f for f in source.events[0].observed_fields}
    assert "minNotional" not in fields
    assert fields["lotSize"].value is None and fields["lotSize"].lexeme is None
    assert fields["tickSize"].value == ExactRational(-1, 2)
    assert fields["tickSize"].lexeme == "-0.500"


def test_request_and_embedded_byte_caps_are_not_reset():
    with pytest.raises(SpotSourceMappingValidationError, match="INPUT_LIMIT"):
        parse_synthetic_source_mapping(b" " * (MAX_REQUEST_BYTES + 1))
    document = make_request()
    document["source_events_jsonl"] = " " * 196609
    invalid(document, "INPUT_LIMIT")


def test_record_limits_refuse_instead_of_silently_truncating():
    document = make_request()
    document["source_events_jsonl"] = "{}\n" * 257
    invalid(document, "SOURCE_RECORD_LIMIT")
    document = make_request()
    document["parent_dispositions_jsonl"] = "{}\n" * 1025
    invalid(document, "SOURCE_RECORD_LIMIT")


def test_parser_performs_no_filesystem_process_or_network_side_effect(monkeypatch):
    import builtins
    import socket
    import subprocess

    def prohibited(*args, **kwargs):
        raise AssertionError("parser attempted a side effect")

    monkeypatch.setattr(builtins, "open", prohibited)
    monkeypatch.setattr(subprocess, "Popen", prohibited)
    monkeypatch.setattr(socket, "socket", prohibited)
    assert len(parse_synthetic_source_mapping(encode_request()).events) == 6


def test_nested_unknown_key_and_error_constructor_do_not_echo_arbitrary_text():
    row = event()
    row["observed_fields"] = {"SECRET_MARKER_117": "secret"}
    error = invalid(make_request(events=[row]), "UNKNOWN_FIELD_OR_SCHEMA")
    assert "SECRET_MARKER" not in str(error)
    error = SpotSourceMappingValidationError("RAW_SECRET", "/RAW_SECRET")
    assert str(error) == "INVALID_REQUEST at /"
