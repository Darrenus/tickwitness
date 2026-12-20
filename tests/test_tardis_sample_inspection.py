"""Synthetic receive-order controls; no network, native engine or project DTOs."""

import copy
import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "tardis_source_inspection_controls", ROOT / "scripts/tardis_sample_inspection.py"
)
inspector = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = inspector
SPEC.loader.exec_module(inspector)


def book(action="partial", rows=None):
    if rows is None:
        rows = [
            {"symbol": "XBT_USDT", "id": 11, "side": "Buy", "size": 123, "price": 100.5},
            {"symbol": "XBT_USDT", "id": 12, "side": "Sell", "size": 10000, "price": 101},
        ]
    result = {"table": "orderBookL2", "action": action, "data": rows}
    if action == "partial":
        result.update(keys=["symbol", "id", "side"], filter={"symbol": "XBT_USDT"})
    return result


def instrument(**overrides):
    row = {
        "symbol": "XBT_USDT",
        "tickSize": 0.5,
        "lotSize": 10000,
        "underlyingToPositionMultiplier": 100000000,
    }
    row.update(overrides)
    return {"table": "instrument", "action": "partial", "keys": ["symbol"], "data": [row]}


def trade(action="insert", **overrides):
    row = {
        "symbol": "XBT_USDT",
        "side": "Buy",
        "size": 10001,
        "price": 100.5,
        "trdMatchID": "synthetic-trade",
        "timestamp": "2026-07-01T00:00:00.0000001Z",
    }
    row.update(overrides)
    return {"table": "trade", "action": action, "data": [row]}


class SourceInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.paths = [self.root / f"raw-{offset:02d}.ndjson" for offset in range(10)]
        for path in self.paths:
            path.write_bytes(b"")
        self.config = json.loads((ROOT / "research/spikes/tardis_sample/config.json").read_bytes())
        self.metadata = {
            "id": "XBT_USDT",
            "exchange": "bitmex",
            "type": "spot",
            "baseCurrency": "BTC",
            "quoteCurrency": "USDT",
            "active": False,
            "availableSince": "2022-05-17T00:00:00Z",
            "availableTo": "2026-09-22T00:00:00Z",
            "priceIncrement": 0.5,
            "amountIncrement": 10000,
            "minTradeAmount": 10000,
            "contractMultiplier": 0.00000001,
            "changes": [],
        }

    def put(self, *messages, offset=0):
        raw = b""
        for index, message in enumerate(messages):
            timestamp = f"2026-07-01T00:{offset:02d}:00.{index + 1:07d}Z"
            raw += timestamp.encode() + b" " + json.dumps(message).encode() + b"\n"
        self.paths[offset].write_bytes(raw)
        return raw

    def run_inspection(self, *, paths=None):
        return inspector.inspect_sample(
            self.paths if paths is None else paths,
            json.dumps(self.metadata).encode(),
            self.root / "output",
            self.config,
        )

    def events(self):
        return [
            json.loads(line)
            for line in (self.root / "output/source-events.jsonl").read_bytes().splitlines()
        ]

    def dispositions(self):
        return [
            json.loads(line)
            for line in (self.root / "output/dispositions.jsonl").read_bytes().splitlines()
        ]

    def test_actual_chain_origin_exact_amount_and_unknown_readiness(self):
        raw = self.put(book(), instrument(), trade())
        result = self.run_inspection()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["lines"], 3)
        self.assertEqual(result["counts"]["rows"], 4)
        self.assertTrue(result["all_raw_lines_accounted"])
        self.assertTrue(result["all_message_rows_accounted"])
        self.assertEqual(result["trade_mapping"], "PASS")
        self.assertEqual(result["instrument_crosscheck"]["lotSize"], "MATCH")
        first = self.events()[0]
        self.assertEqual(first["quantity_btc"], {"numerator": "123", "denominator": "100000000"})
        self.assertEqual(first["order_lot_ratio"], {"numerator": "123", "denominator": "10000"})
        self.assertEqual(first["origin"]["raw_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(
            first["origin"]["line_sha256"], hashlib.sha256(raw.splitlines(True)[0]).hexdigest()
        )
        self.assertEqual(first["origin"]["row_index"], 0)
        self.assertEqual(first["origin"]["byte_offset"], 0)
        self.assertIsNone(first["exchange_timestamp"])
        self.assertEqual(result["counts"]["order_grid_remainders"], 2)
        self.assertFalse(result["data_ready"])
        for field in (
            "product_spot_profile_ready",
            "replay_qualified",
            "protocol_admitted",
            "model_access",
            "M1_enabled",
            "external_human_complete",
        ):
            self.assertIs(result[field], False)
        self.assertEqual(result["min_notional_as_of"], "UNKNOWN")

    def test_hundred_nanosecond_precision_and_large_native_id(self):
        rows = [
            {"symbol": "XBT_USDT", "id": 9007199254740993, "side": "Buy", "size": 1, "price": 100}
        ]
        self.put(book(rows=rows), trade())
        self.assertEqual(self.run_inspection()["status"], "PASS")
        events = self.events()
        self.assertEqual(events[0]["native_id"], "9007199254740993")
        self.assertEqual(
            int(events[1]["receive_timestamp_ns"]) - int(events[0]["receive_timestamp_ns"]), 100
        )
        self.assertEqual(events[0]["receive_timestamp"], "2026-07-01T00:00:00.0000001Z")

    def test_update_resolves_prior_price_and_delete_outputs_zero(self):
        row = {"symbol": "XBT_USDT", "id": 11, "side": "Buy", "size": 250}
        self.put(
            book(),
            book("update", [row]),
            book("delete", [{k: row[k] for k in ("symbol", "id", "side")}]),
        )
        result = self.run_inspection()
        self.assertEqual(result["status"], "PASS")
        update, deletion = self.events()[-2:]
        self.assertEqual(update["price"], "100.5")
        self.assertEqual(update["native_size"], "250")
        self.assertEqual(deletion["quantity_btc"], {"numerator": "0", "denominator": "1"})
        self.assertEqual(result["final_book_levels"], {"Buy": 0, "Sell": 1})

    def test_snapshot_replaces_state_instead_of_appending(self):
        self.put(
            book(),
            book(rows=[{"symbol": "XBT_USDT", "id": 99, "side": "Sell", "size": 1, "price": 110}]),
        )
        result = self.run_inspection()
        self.assertEqual(result["counts"]["book_partials"], 2)
        self.assertEqual(result["final_book_levels"], {"Buy": 0, "Sell": 1})

    def test_trailing_newline_does_not_invent_disconnect(self):
        self.put(book())
        result = self.run_inspection()
        self.assertEqual(result["counts"]["disconnects"], 0)
        self.assertEqual(result["counts"]["lines"], 1)

    def test_disconnect_requires_real_new_partial(self):
        raw = self.put(book())
        update = {"symbol": "XBT_USDT", "id": 11, "side": "Buy", "size": 1}
        message = b"2026-07-01T00:00:01Z " + json.dumps(book("update", [update])).encode() + b"\n"
        self.paths[0].write_bytes(raw + b"\n" + message)
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["counts"]["disconnects"], 1)
        self.assertFalse(result["final_book_valid"])
        self.assertIn("book_before_partial", {item["code"] for item in result["errors"]})
        self.assertEqual(len(self.events()), 2)
        self.assertTrue(result["all_raw_lines_accounted"])

    def test_disconnect_then_snapshot_restores_fresh_segment(self):
        first = self.put(book())
        second = b"2026-07-01T00:00:02Z " + json.dumps(book()).encode() + b"\n"
        self.paths[0].write_bytes(first + b"\n" + second)
        result = self.run_inspection()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["book_partials"], 2)
        self.assertEqual(result["counts"]["invalid_segments"], 1)
        self.assertTrue(result["final_book_valid"])

    def test_trade_partial_seed_and_duplicate_insert_are_not_silently_deduplicated(self):
        self.put(book(), trade("partial"), trade(), trade())
        result = self.run_inspection()
        self.assertEqual(result["counts"]["trade_seed_rows"], 1)
        self.assertEqual(result["counts"]["trade_insert_rows"], 2)
        self.assertEqual(result["counts"]["duplicate_trade_ids"], 2)
        self.assertEqual(len([event for event in self.events() if event["kind"] == "trade"]), 3)

    def test_seed_only_does_not_qualify_new_trade_mapping(self):
        self.put(book(), trade("partial"))
        result = self.run_inspection()
        self.assertEqual(result["trade_mapping"], "NOT_EVALUATED")
        self.assertEqual(result["counts"]["trade_insert_rows"], 0)

    def test_conflicting_trade_id_is_a_retained_failure(self):
        self.put(book(), trade(), trade(size=10002))
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["counts"]["conflicting_trade_ids"], 1)
        self.assertTrue(self.events()[-1]["conflicting_trade_id"])

    def test_filter_rows_and_unknown_fields_have_explicit_dispositions(self):
        message = instrument(extra_historical_field="retained-in-raw")
        message["data"].append({"symbol": "OTHER", "tickSize": 999})
        self.put(book(), message)
        result = self.run_inspection()
        self.assertEqual(result["counts"]["filtered_rows"], 1)
        self.assertEqual(result["counts"]["unsupported_fields"], 1)
        row_records = [row for row in self.dispositions() if row["kind"] == "row"]
        self.assertEqual(row_records[-1]["status"], "filtered_symbol")
        self.assertIn("extra_historical_field", row_records[-2]["uninterpreted_fields"])

    def test_invalid_batch_does_not_emit_successful_prefix_rows(self):
        rows = [
            {"symbol": "XBT_USDT", "id": 99, "side": "Buy", "size": 1, "price": 90},
            {"symbol": "XBT_USDT", "id": 11, "side": "Buy", "size": 1, "price": 100.5},
        ]
        self.put(book(), book("insert", rows))
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(self.events()), 2)
        statuses = [row["status"] for row in self.dispositions() if row["kind"] == "row"]
        self.assertIn("not_applied_atomic_message", statuses)
        self.assertIn("book_duplicate_key", statuses)
        self.assertTrue(result["all_message_rows_accounted"])

    def test_crossed_prices_are_retained_as_observations(self):
        message = book()
        message["data"][1]["price"] = 100
        self.put(message)
        result = self.run_inspection()
        self.assertEqual(result["counts"]["overlapping_book_messages"], 1)
        self.assertEqual(len(self.events()), 2)
        self.assertEqual(result["final_book_levels"], {"Buy": 1, "Sell": 1})

    def test_duplicate_partial_keys_and_missing_row_symbol_refuse(self):
        message = book()
        message["keys"] = ["symbol", "id", "side", "id"]
        self.put(message)
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(self.events()), 0)

    def test_missing_required_symbol_is_not_a_filtered_row(self):
        message = book()
        del message["data"][0]["symbol"]
        self.put(message)
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("row_symbol_required", {row["code"] for row in result["errors"]})

    def test_json_duplicate_key_is_not_overwritten(self):
        raw = self.put(book())
        self.paths[0].write_bytes(raw.replace(b'"size": 123', b'"size": 123, "size": 124'))
        result = self.run_inspection()
        self.assertEqual(result["failure"], "duplicate_json_key")
        self.assertEqual(len(self.events()), 0)

    def test_nonfinite_and_excessive_exponent_fail_before_arithmetic(self):
        self.paths[0].write_bytes(b'2026-07-01T00:00:00Z {"data":[],"x":1e999999}\n')
        result = self.run_inspection()
        self.assertEqual(result["failure"], "numeric_exponent")

    def test_nonfinite_unknown_field_is_not_silently_accepted(self):
        self.paths[0].write_bytes(b'2026-07-01T00:00:00Z {"data":[],"x":NaN}\n')
        self.assertEqual(self.run_inspection()["failure"], "nonfinite_json")

    def test_null_data_is_not_reclassified_as_control(self):
        self.put({"table": "orderBookL2", "action": "partial", "data": None})
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("data_not_array", {row["code"] for row in result["errors"]})

    def test_bool_native_size_is_not_integer_one(self):
        self.put(trade(size=True), book())
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("native_integer", {row["code"] for row in result["errors"]})

    def test_receive_timestamp_must_belong_to_its_requested_minute(self):
        self.put(book(), offset=0)
        self.paths[1].write_bytes(b'2026-07-01T00:00:59Z {"info":"wrong-minute"}\n')
        result = self.run_inspection()
        self.assertEqual(result["failure"], "receive_outside_minute")
        self.assertFalse(result["all_ten_files_parsed"])

    def test_global_receive_order_does_not_sort_or_hide_regression(self):
        raw = self.put(book())
        self.paths[0].write_bytes(raw + b'2026-07-01T00:00:00Z {"info":"older"}\n')
        result = self.run_inspection()
        self.assertEqual(result["failure"], "receive_order_regression")

    def test_instrument_mismatch_does_not_adopt_latest(self):
        self.put(book(), instrument(lotSize=1000))
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["instrument_crosscheck"]["lotSize"], "UNKNOWN")

    def test_null_optional_instrument_rules_remain_unknown(self):
        self.put(book(), instrument(underlyingToPositionMultiplier=None, minNotional=None))
        result = self.run_inspection()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["instrument_crosscheck"]["lotSize"], "MATCH")
        self.assertEqual(
            result["instrument_crosscheck"]["underlyingToPositionMultiplier"], "UNKNOWN"
        )
        self.assertEqual(result["instrument_crosscheck"]["minNotional"], "UNKNOWN")

    def test_metadata_changes_are_resolved_as_of_the_fixed_window(self):
        self.metadata["priceIncrement"] = 1
        self.metadata["changes"] = [{"until": "2026-08-01T00:00:00Z", "priceIncrement": 0.5}]
        self.put(book())
        result = self.run_inspection()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["metadata_changes_complete"], "UNKNOWN")

    def test_metadata_perpetual_identity_refuses_before_raw(self):
        self.metadata["type"] = "perpetual"
        self.put(book())
        result = self.run_inspection()
        self.assertEqual(result["failure"], "metadata_identity")
        self.assertEqual(result["counts"]["raw_files"], 0)

    def test_empty_files_and_empty_arrays_have_distinct_meaning(self):
        self.put({"table": "trade", "action": "insert", "data": []})
        result = self.run_inspection()
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["counts"]["lines"], 1)
        self.assertEqual(result["counts"]["rows"], 0)
        self.assertFalse(result["bootstrap_observed"])

    def test_fewer_original_files_are_partial_without_fabricated_coverage(self):
        self.put(book())
        result = self.run_inspection(paths=self.paths[:2])
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["all_ten_files_parsed"])

    def test_unknown_table_rows_are_all_disposed_and_not_replayed(self):
        self.put(book(), {"table": "mystery", "action": "insert", "data": [{"symbol": "XBT_USDT"}]})
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["counts"]["unsupported_rows"], 1)
        self.assertTrue(result["all_message_rows_accounted"])

    def test_limits_preserve_prefix_and_explicit_failure(self):
        self.config = copy.deepcopy(self.config)
        self.config["limits"]["converted_events"] = 1
        self.put(book())
        result = self.run_inspection()
        self.assertEqual(result["failure"], "converted_events_limit")
        self.assertEqual(len(self.events()), 1)
        self.assertFalse(result["all_message_rows_accounted"])

    def test_oversized_line_has_bounded_prefix_origin_and_one_rejection(self):
        first = self.put(book())
        limit = self.config["limits"]["line_bytes"]
        self.assertEqual(limit, 1048576)
        oversized = (
            b'2026-07-01T00:00:01Z {"table":"instrument","action":"partial","padding":"'
            + b"x" * (limit + 200)
            + b'","data":[]}\n'
        )
        following = b"2026-07-01T00:00:02Z " + json.dumps(trade()).encode() + b"\n"
        original = first + oversized + following
        self.paths[0].write_bytes(original)
        self.put(book(), offset=1)
        readlines = []
        original_fdopen = inspector.os.fdopen

        class BoundedLineReader:
            def __init__(self, file):
                self.file = file
                self.exceeded = False

            def __getattr__(self, name):
                return getattr(self.file, name)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return self.file.__exit__(*args)

            def readline(self, size):
                if self.exceeded:
                    raise AssertionError("oversized line remainder must not be inspected")
                line = self.file.readline(size)
                readlines.append((size, len(line)))
                self.exceeded = len(line) > limit
                return line

        def tracked_fdopen(*args, **kwargs):
            return BoundedLineReader(original_fdopen(*args, **kwargs))

        with patch.object(inspector.os, "fdopen", side_effect=tracked_fdopen):
            result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["failure"], "line_bytes_limit")
        self.assertEqual(result["counts"]["semantic_errors"], 1)
        self.assertEqual(result["counts"]["lines"], 2)
        self.assertEqual(result["counts"]["line_dispositions"], 2)
        self.assertEqual(readlines, [(limit + 1, len(first)), (limit + 1, limit + 1)])
        records = self.dispositions()
        rejected = [row for row in records if row["kind"] == "line" and row["status"] == "rejected"]
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["reason"], "line_bytes_limit")
        origin = rejected[0]["origin"]
        self.assertEqual(result["errors"], [{"code": "line_bytes_limit", "origin": origin}])
        self.assertEqual(origin["raw_path"], "raw-00.ndjson")
        self.assertEqual(origin["raw_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(origin["line_number"], 2)
        self.assertEqual(origin["byte_offset"], len(first))
        self.assertEqual(origin["observed_prefix_bytes"], limit + 1)
        self.assertEqual(
            origin["observed_prefix_sha256"], hashlib.sha256(oversized[: limit + 1]).hexdigest()
        )
        for field in ("byte_length", "line_sha256", "full_line_length", "full_line_sha256"):
            self.assertEqual(origin[field], "UNKNOWN")
        self.assertFalse(origin["line_complete"])
        self.assertEqual(origin["unread_line_remainder"], "NOT_EVALUATED")
        self.assertEqual(origin["subsequent_input"], "NOT_EVALUATED")
        self.assertEqual(len(self.events()), 2)
        self.assertEqual(result["counts"]["trade_insert_rows"], 0)
        self.assertEqual(result["counts"]["raw_files"], 0)
        self.assertFalse(result["all_ten_files_parsed"])
        self.assertFalse(result["all_raw_lines_accounted"])

    def test_side_level_limit_prevents_excess_state(self):
        self.config["limits"]["levels_per_side"] = 1
        message = book()
        extra = {"symbol": "XBT_USDT", "id": 13, "side": "Buy", "size": 1, "price": 90}
        message["data"].append(extra)
        self.put(message)
        result = self.run_inspection()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(self.events()), 0)
        self.assertEqual(result["final_book_levels"], {"Buy": 0, "Sell": 0})

    def test_physical_file_hash_detects_any_input_identity_change(self):
        raw = self.put(book())
        result = self.run_inspection()
        self.assertEqual(result["raw_inputs"][0]["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["raw_inputs"][0]["bytes"], len(raw))
        self.assertEqual(
            result["source_events_sha256"],
            hashlib.sha256((self.root / "output/source-events.jsonl").read_bytes()).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
