"""Original synthetic DTO fixtures; no market/source file or execution identity."""

import json
from fractions import Fraction

CONTRACT_SHA256 = "3dc298dd5601d47bee21f48b2eb21e0a6d0240d0a44b34b23e8b00b1a36aeb31"
PRODUCT_SPOT_CONTRACT_SHA256 = "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61"
SOURCE_SCHEMA = "tickwitness.synthetic-spot-source-event.v2"
PARENT_SCHEMA = "tickwitness.synthetic-spot-source-disposition.v2"


def rational(numerator, denominator=1):
    value = Fraction(numerator, denominator)
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def origin(line=1, row=0):
    return {
        "raw_path": "synthetic-fixture.ndjson",
        "raw_sha256": "a" * 64,
        "byte_offset": (line - 1) * 1000,
        "byte_length": 1000,
        "line_number": line,
        "line_sha256": f"{line:064x}",
        "row_index": row,
    }


def event(kind="book", action="partial", line=1, row=0, size=3, price="0.500"):
    result = {
        "schema": SOURCE_SCHEMA,
        "kind": kind,
        "action": action,
        "symbol": "XBT_USDT",
        "origin": origin(line, row),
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
        lot = Fraction(size, 10000)
        result.update(
            side="Buy",
            price=price,
            native_size=str(size),
            quantity_btc=rational(size, 100000000),
            order_lot_ratio=rational(size, 10000),
            order_grid_integral=lot.denominator == 1,
        )
    if kind == "book":
        result["native_id"] = "7"
    elif kind == "trade":
        result.update(
            trade_id="original-trade",
            new_trade=action == "insert",
            duplicate_trade_id=False,
            conflicting_trade_id=False,
        )
    elif kind == "instrument":
        result["observed_fields"] = {
            "symbol": "XBT_USDT",
            "tickSize": "0.500",
            "lotSize": "10000",
            "underlyingToPositionMultiplier": "0",
            "minOrderQty": None,
            "minNotional": "-1.00",
            "timestamp": "1970-01-01T00:00:00Z",
        }
    return result


def disposition(kind="line", status="parsed", line=1, row=None, **extra):
    result = {
        "schema": PARENT_SCHEMA,
        "kind": kind,
        "origin": origin(line, row),
        "status": status,
    }
    if kind == "line" and status in {"parsed", "control", "unsupported"}:
        result["uninterpreted_fields"] = []
    elif kind == "line" and status == "rejected":
        result["reason"] = "original_synthetic_reason"
    elif kind == "row" and status != "unsupported":
        result["uninterpreted_fields"] = []
    result.update(extra)
    return result


def encode_jsonl(rows):
    return "".join(
        json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
        for row in rows
    )


def source_rows():
    first = event()
    second = event(line=1, row=2, size=1, price="-2.50")
    second.update(
        side="Sell",
        exchange_timestamp="1970-01-01T00:00:00.000000001Z",
        exchange_timestamp_ns="1",
        exchange_primary_time="1970-01-01T00:00:00.000000001Z",
        exchange_primary_time_ns="1",
        exchange_primary_time_field="timestamp",
    )
    seed = event("trade", "partial", line=2, price="10.00")
    trade = event("trade", "insert", line=3, size=2, price="10.0")
    trade.update(duplicate_trade_id=True, conflicting_trade_id=True)
    return [
        first,
        second,
        seed,
        trade,
        event("instrument", "update", line=4),
        event("instrument_delete", "delete", line=5),
    ]


def parent_rows():
    return [
        disposition(line=1),
        disposition("row", "applied", line=1, row=0),
        disposition("row", "filtered_symbol", line=1, row=1),
        disposition("row", "applied", line=1, row=2),
        disposition(line=2),
        disposition("row", "applied", line=2, row=0),
        disposition(line=3),
        disposition("row", "applied", line=3, row=0),
        disposition(line=4),
        disposition("row", "applied", line=4, row=0),
        disposition(line=5),
        disposition("row", "applied", line=5, row=0),
        disposition(line=6, uninterpreted_fields=["synthetic_control"]),
        disposition(status="disconnect", line=7),
    ]


def make_request(*, events=None, parents=None, case_id="original_case"):
    return {
        "format_id": "tickwitness.synthetic-spot-source-mapping.v1",
        "schema_version": 1,
        "contract_sha256": CONTRACT_SHA256,
        "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
        "source_role": "ORIGINAL_SYNTHETIC",
        "case_id": case_id,
        "source_events_jsonl": encode_jsonl(source_rows() if events is None else events),
        "parent_dispositions_jsonl": encode_jsonl(parent_rows() if parents is None else parents),
    }


def encode_request(document=None):
    return json.dumps(
        make_request() if document is None else document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")
