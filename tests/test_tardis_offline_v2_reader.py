"""Synthetic offline-reader controls; no real source input, network or native execution."""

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
    "tardis_offline_v2_reader_controls", ROOT / "scripts/tardis_offline_v2.py"
)
reader = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = reader
SPEC.loader.exec_module(reader)


def book(action="partial", rows=None):
    if rows is None:
        rows = [
            {"symbol": "XBT_USDT", "id": 11, "side": "Buy", "size": 123, "price": 100.5},
            {"symbol": "XBT_USDT", "id": 12, "side": "Sell", "size": 10000, "price": 101},
        ]
    message = {"table": "orderBookL2", "action": action, "data": rows}
    if action == "partial":
        message.update(keys=["symbol", "id", "side"], filter={"symbol": "XBT_USDT"})
    return message


def instrument(action="partial", **overrides):
    row = {
        "symbol": "XBT_USDT",
        "tickSize": 0.5,
        "lotSize": 10000,
        "underlyingToPositionMultiplier": 100000000,
    }
    row.update(overrides)
    result = {"table": "instrument", "action": action, "data": [row]}
    if action == "partial":
        result["keys"] = ["symbol"]
    return result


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


class OfflineV2ReaderTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.paths = [self.root / f"raw-{offset:02d}.ndjson" for offset in range(10)]
        for path in self.paths:
            path.write_bytes(b"")
        self.config = json.loads(
            (ROOT / "research/spikes/tardis_offline_v2/config.json").read_bytes()
        )
        self.metadata = {
            "id": "XBT_USDT",
            "exchange": "bitmex",
            "type": "spot",
            "baseCurrency": "BTC",
            "quoteCurrency": "USDT",
            "availableSince": "2022-05-17T00:00:00Z",
            "availableTo": "2026-09-22T00:00:00Z",
            "priceIncrement": 0.5,
            "amountIncrement": 10000,
            "minTradeAmount": 10000,
            "contractMultiplier": 0.00000001,
            "changes": [],
        }
        self.serial = 0

    def line(self, message, index=0, offset=0, terminator=b"\n"):
        timestamp = f"2026-07-01T00:{offset:02d}:00.{index + 1:07d}Z"
        return (
            timestamp.encode()
            + b" "
            + json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode()
            + terminator
        )

    def put(self, *messages, offset=0):
        raw = b"".join(
            b"\n" if message is None else self.line(message, index, offset)
            for index, message in enumerate(messages)
        )
        self.paths[offset].write_bytes(raw)
        return raw

    def sized_line(self, message, size, index=1):
        message = copy.deepcopy(message)
        message["padding"] = ""
        minimum = self.line(message, index)
        self.assertLessEqual(len(minimum), size)
        message["padding"] = "x" * (size - len(minimum))
        raw = self.line(message, index)
        self.assertEqual(len(raw), size)
        return raw

    def inspect(self, *, digest_only=False, paths=None):
        self.serial += 1
        self.output = self.root / f"output-{self.serial}"
        return reader.inspect_offline_v2(
            self.paths if paths is None else paths,
            json.dumps(self.metadata).encode(),
            self.output,
            self.config,
            digest_only=digest_only,
        )

    def records(self, name):
        return [json.loads(line) for line in (self.output / name).read_bytes().splitlines()]

    def events(self):
        return self.records("source-events.jsonl")

    def dispositions(self):
        return self.records("dispositions.jsonl")

    def test_source_bootstrap_exact_quantities_and_all_readiness_gates_stay_closed(self):
        raw = self.put(book(), instrument(), trade())
        report = self.inspect()
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["schema"], reader.SCHEMA)
        self.assertEqual(report["counts"]["lines"], 3)
        self.assertEqual(report["counts"]["rows"], 4)
        self.assertTrue(report["all_ten_files_parsed"])
        self.assertTrue(report["all_raw_lines_accounted"])
        self.assertTrue(report["all_message_rows_accounted"])
        self.assertTrue(report["current_target_instrument_valid"])
        first = self.events()[0]
        self.assertEqual(first["quantity_btc"], {"numerator": "123", "denominator": "100000000"})
        self.assertEqual(first["order_lot_ratio"], {"numerator": "123", "denominator": "10000"})
        self.assertEqual(first["origin"]["raw_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertIsNone(first["exchange_primary_time"])
        self.assertEqual(report["counts"]["order_grid_remainders"], 2)
        for key in (
            "data_ready",
            "product_spot_profile_ready",
            "replay_qualified",
            "protocol_admitted",
            "model_access",
            "M1_enabled",
            "external_human_complete",
        ):
            self.assertIs(report[key], False)
        for key in ("clock_accuracy", "clock_offset", "native_sequence", "capture_completeness"):
            self.assertEqual(report[key], "UNKNOWN")

    def test_legacy_default_and_one_mib_rejection_are_unchanged(self):
        self.put(book())
        self.paths[0].write_bytes(self.line(book()) + self.sized_line(instrument(), 1377637))
        legacy_config = json.loads(
            (ROOT / "research/spikes/tardis_sample/config.json").read_bytes()
        )
        self.assertEqual(legacy_config["limits"]["line_bytes"], 1048576)
        result = reader.legacy.inspect_sample(
            self.paths, json.dumps(self.metadata).encode(), self.root / "legacy", legacy_config
        )
        self.assertEqual(result["schema"], "tardis-bitmex-source-inspection/v1")
        self.assertEqual(result["failure"], "line_bytes_limit")
        self.assertEqual(result["counts"]["semantic_errors"], 1)
        self.assertEqual(result["errors"][0]["origin"]["observed_prefix_bytes"], 1048577)
        self.assertEqual(self.inspect()["status"], "PASS")

    def test_synthetic_global_instrument_frame_1377637_bytes_target_last(self):
        message = instrument()
        message["data"] = [
            {"symbol": f"OTHER-{index}", "lotSize": -3, "underlyingToPositionMultiplier": -1}
            for index in range(400)
        ] + message["data"]
        raw = self.line(book()) + self.sized_line(message, 1377637)
        self.paths[0].write_bytes(raw)
        result = self.inspect()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["filtered_rows"], 400)
        self.assertEqual(result["counts"]["rows"], 403)
        self.assertEqual(result["counts"]["row_dispositions"], 403)
        event = self.events()[-1]
        self.assertEqual(event["origin"]["row_index"], 400)
        self.assertEqual(event["origin"]["byte_length"], 1377637)

    def test_chunk_boundaries_utf8_crlf_and_multiple_records_keep_exact_origins(self):
        self.config["limits"]["read_chunk_bytes"] = 7
        first = self.line(book(), terminator=b"\r\n")
        second = self.line({"info": "汉字🧪"}, 1, terminator=b"\r\n")
        third = self.line(instrument(), 2, terminator=b"")
        raw = first + second + third
        self.paths[0].write_bytes(raw)
        result = self.inspect()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["lines"], 3)
        self.assertEqual(result["counts"]["disconnects"], 0)
        lines = [row for row in self.dispositions() if row["kind"] == "line"]
        self.assertEqual(
            [row["origin"]["byte_offset"] for row in lines], [0, len(first), len(first + second)]
        )
        self.assertEqual(
            [row["origin"]["byte_length"] for row in lines], [len(first), len(second), len(third)]
        )
        self.assertEqual(lines[-1]["origin"]["line_sha256"], hashlib.sha256(third).hexdigest())

    def test_exact_two_mib_frame_is_allowed(self):
        self.paths[0].write_bytes(self.line(book()) + self.sized_line(instrument(), 2097152))
        self.assertEqual(self.inspect()["status"], "PASS")

    def test_two_mib_plus_one_stops_with_bounded_prefix_and_no_later_semantics(self):
        oversized = self.sized_line(instrument(), 2097252, index=0)
        self.paths[0].write_bytes(oversized + self.line(book(), 1))
        original_fdopen = reader.os.fdopen
        parse_reads = []

        class ChunkReader:
            def __init__(self, file):
                self.file = file
                self.parsing = False

            def __getattr__(self, name):
                return getattr(self.file, name)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return self.file.__exit__(*args)

            def seek(self, *args):
                self.parsing = True
                return self.file.seek(*args)

            def read(self, size):
                if size > 65536:
                    raise AssertionError("logical I/O chunk exceeded frozen bound")
                data = self.file.read(size)
                if self.parsing:
                    parse_reads.append(len(data))
                return data

            def readline(self, *_):
                raise AssertionError("v2 must use bounded chunks")

        with patch.object(
            reader.os, "fdopen", side_effect=lambda *a, **k: ChunkReader(original_fdopen(*a, **k))
        ):
            result = self.inspect()
        self.assertEqual(result["failure"], "line_bytes_limit")
        self.assertEqual(sum(parse_reads), 2097153)
        self.assertEqual(result["counts"]["lines"], 1)
        self.assertEqual(result["counts"]["line_dispositions"], 1)
        self.assertEqual(result["counts"]["converted_events"], 0)
        origin = result["errors"][0]["origin"]
        self.assertFalse(origin["line_complete"])
        self.assertEqual(origin["observed_prefix_bytes"], 2097153)
        self.assertEqual(origin["full_line_sha256"], "UNKNOWN")
        self.assertEqual(origin["subsequent_input"], "NOT_EVALUATED")

    def test_non_target_updates_before_bootstraps_do_not_fail_or_erase_book(self):
        other_instrument = {
            "table": "instrument",
            "action": "update",
            "data": [{"symbol": "OTHER", "lotSize": -1}],
        }
        other_book = book("update", [{"symbol": "OTHER", "size": -1}])
        self.put(other_book, book(), other_instrument, instrument())
        result = self.inspect()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["semantic_errors"], 0)
        self.assertEqual(result["counts"]["filtered_rows"], 2)
        self.assertTrue(result["final_book_valid"])

    def test_other_partial_preserves_target_but_global_absence_resets_only_instrument(self):
        other = instrument(symbol="OTHER", lotSize=-5)
        other["filter"] = {"symbol": "OTHER"}
        self.put(book(), instrument(), other)
        self.assertEqual(self.inspect()["status"], "PASS")
        del other["filter"]
        self.put(book(), instrument(), other)
        result = self.inspect()
        self.assertEqual(result["status"], "PARTIAL")
        self.assertTrue(result["final_book_valid"])
        self.assertTrue(result["instrument_observed"])
        self.assertFalse(result["current_target_instrument_valid"])
        self.assertEqual(result["instrument_crosscheck"]["lotSize"], "UNKNOWN")
        self.assertEqual(result["instrument_historical_crosscheck"]["lotSize"], "MATCH")

    def test_global_partial_without_target_never_bootstraps_target(self):
        self.put(book(), instrument(symbol="OTHER", lotSize=-1))
        result = self.inspect()
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["instrument_observed"])
        self.assertTrue(result["all_message_rows_accounted"])

    def test_instrument_update_requires_actual_target_partial(self):
        self.put(book(), instrument("update"))
        result = self.inspect()
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("instrument_before_partial", [error["code"] for error in result["errors"]])
        self.assertFalse(result["current_target_instrument_valid"])

    def test_instrument_partial_keys_are_required_unique_and_exact(self):
        for keys in (None, [], ["symbol", "symbol"], ["id"]):
            with self.subTest(keys=keys):
                message = instrument()
                if keys is None:
                    del message["keys"]
                else:
                    message["keys"] = keys
                self.put(book(), message)
                result = self.inspect()
                self.assertEqual(result["status"], "FAIL")
                self.assertEqual(result["errors"][0]["code"], "instrument_partial_keys")
                self.assertEqual(result["counts"]["converted_events"], 2)

    def test_duplicate_target_instrument_rejects_all_target_rows_atomically(self):
        message = instrument()
        message["data"] *= 2
        self.put(book(), message)
        result = self.inspect()
        self.assertEqual(result["errors"][0]["code"], "instrument_duplicate_symbol")
        self.assertEqual(result["counts"]["converted_events"], 2)
        self.assertTrue(result["all_message_rows_accounted"])
        self.assertFalse(result["instrument_observed"])

    def test_null_and_absent_optional_instrument_rules_stay_unknown(self):
        message = instrument(underlyingToPositionMultiplier=None, minNotional=None)
        del message["data"][0]["lotSize"]
        self.put(book(), message)
        result = self.inspect()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["instrument_crosscheck"]["lotSize"], "UNKNOWN")
        self.assertEqual(
            result["instrument_crosscheck"]["underlyingToPositionMultiplier"], "UNKNOWN"
        )
        self.assertEqual(result["min_notional_as_of"], "UNKNOWN")

    def test_target_negative_and_mismatched_multiplier_refuse_without_abs_or_repair(self):
        for value in (-100000000, 1000):
            with self.subTest(value=value):
                self.put(book(), instrument(underlyingToPositionMultiplier=value))
                result = self.inspect()
                self.assertEqual(result["status"], "FAIL")
                self.assertFalse(result["current_target_instrument_valid"])
                self.assertEqual(result["counts"]["converted_events"], 2)

    def test_native_primary_names_fallback_and_preserves_both_hundred_ns_fields(self):
        event = trade(timestamp=None, transactTime="2026-07-01T00:00:00.0000001Z")
        self.put(book(), instrument(), event)
        result = self.inspect()
        output = self.events()[-1]
        self.assertEqual(result["status"], "PASS")
        self.assertIsNone(output["exchange_timestamp"])
        self.assertEqual(output["exchange_primary_time_field"], "transactTime")
        self.assertEqual(output["exchange_primary_time_ns"], "1782864000000000100")
        event = trade(transactTime="2026-06-30T23:59:59.9999999Z")
        self.put(book(), instrument(), event)
        self.inspect()
        output = self.events()[-1]
        self.assertEqual(output["exchange_primary_time_field"], "timestamp")
        self.assertEqual(
            int(output["exchange_timestamp_ns"]) - int(output["exchange_transact_time_ns"]), 200
        )

    def test_invalid_published_timestamp_is_not_repaired_with_transact_time(self):
        self.put(
            book(), instrument(), trade(timestamp="invalid", transactTime="2026-07-01T00:00:00Z")
        )
        result = self.inspect()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["errors"][0]["code"], "timestamp_format")
        self.assertEqual(result["counts"]["trade_insert_rows"], 0)

    def test_disconnect_erases_current_matches_and_requires_new_target_snapshots(self):
        self.put(book(), instrument(), None, instrument("update", symbol="OTHER", lotSize=-1))
        result = self.inspect()
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["counts"]["semantic_errors"], 0)
        self.assertFalse(result["final_book_valid"])
        self.assertFalse(result["current_target_instrument_valid"])
        self.assertEqual(result["instrument_crosscheck"]["tickSize"], "UNKNOWN")
        self.put(book(), instrument(), None, book(), instrument())
        self.assertEqual(self.inspect()["status"], "PASS")

    def test_book_atomic_rejection_does_not_emit_valid_prefix_or_keep_stale_matches(self):
        rows = [
            {"symbol": "XBT_USDT", "id": 99, "side": "Buy", "size": 1, "price": 90},
            {"symbol": "XBT_USDT", "id": 11, "side": "Buy", "size": 1, "price": 100.5},
        ]
        self.put(book(), instrument(), book("insert", rows))
        result = self.inspect()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["counts"]["converted_events"], 3)
        self.assertTrue(result["all_message_rows_accounted"])
        self.assertFalse(result["final_book_valid"])
        self.assertEqual(result["instrument_crosscheck"]["lotSize"], "UNKNOWN")
        self.assertIn("not_applied_atomic_message", [row["status"] for row in self.dispositions()])

    def test_update_price_lookup_delete_zero_and_large_integer_id_remain_exact(self):
        identifier = 9007199254740993
        initial = book(
            rows=[
                {"symbol": "XBT_USDT", "id": identifier, "side": "Buy", "size": 123, "price": 100.5}
            ]
        )
        update = {"symbol": "XBT_USDT", "id": identifier, "side": "Buy", "size": 125}
        deletion = {key: update[key] for key in ("symbol", "id", "side")}
        self.put(initial, instrument(), book("update", [update]), book("delete", [deletion]))
        result = self.inspect()
        self.assertEqual(result["status"], "PASS")
        events = self.events()
        self.assertEqual(events[0]["native_id"], str(identifier))
        self.assertEqual(events[-2]["price"], "100.5")
        self.assertEqual(events[-1]["quantity_btc"], {"numerator": "0", "denominator": "1"})

    def test_trade_seed_zero_inserts_duplicates_and_conflicts_are_separate(self):
        self.put(book(), instrument(), trade("partial"))
        result = self.inspect()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["trade_mapping"], "NOT_EVALUATED")
        self.put(book(), instrument(), trade("partial"), trade(), trade(size=10002))
        result = self.inspect()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["counts"]["trade_insert_rows"], 2)
        self.assertEqual(result["counts"]["duplicate_trade_ids"], 2)
        self.assertEqual(result["counts"]["conflicting_trade_ids"], 1)
        self.assertTrue(self.events()[-1]["conflicting_trade_id"])

    def test_missing_symbol_and_nonobject_rows_are_rejected_not_filtered(self):
        for row in ({"lotSize": 1}, None):
            with self.subTest(row=row):
                message = instrument()
                message["data"] = [row]
                self.put(book(), message)
                result = self.inspect()
                self.assertEqual(result["status"], "FAIL")
                self.assertEqual(result["counts"]["filtered_rows"], 0)
                self.assertTrue(result["all_message_rows_accounted"])

    def test_unknown_fields_controls_and_unsupported_rows_are_explicit(self):
        message = instrument(extra_field="retained only in synthetic source")
        self.put(
            book(),
            message,
            {"info": "control"},
            {"table": "unknown", "action": "insert", "data": [{"symbol": "OTHER"}]},
        )
        result = self.inspect()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["counts"]["unsupported_rows"], 1)
        self.assertTrue(result["all_raw_lines_accounted"])
        self.assertTrue(result["all_message_rows_accounted"])
        self.assertIn("control", [row["status"] for row in self.dispositions()])
        self.assertTrue(
            any("extra_field" in row.get("uninterpreted_fields", []) for row in self.dispositions())
        )

    def test_line_and_row_limits_stop_without_claiming_complete_accounting(self):
        self.put(book(), instrument())
        self.config["limits"]["lines"] = 1
        result = self.inspect()
        self.assertEqual(result["failure"], "lines_limit")
        self.assertFalse(result["all_raw_lines_accounted"])
        self.config["limits"]["lines"] = 100000
        self.config["limits"]["rows"] = 1
        result = self.inspect()
        self.assertEqual(result["failure"], "rows_limit")
        self.assertEqual(result["counts"]["row_dispositions"], 0)
        self.assertFalse(result["all_message_rows_accounted"])

    def test_event_and_disposition_limits_enforce_identically_in_digest_mode(self):
        self.put(book(), instrument(), trade())
        self.config["limits"]["converted_events"] = 1
        written = self.inspect()
        digest = self.inspect(digest_only=True)
        self.assertEqual(written["failure"], "converted_events_limit")
        self.assertEqual(
            reader.deterministic_projection(written), reader.deterministic_projection(digest)
        )
        self.assertFalse(self.output.exists())
        self.config["limits"]["converted_events"] = 10000
        self.config["limits"]["dispositions_bytes"] = 1
        written = self.inspect()
        digest = self.inspect(digest_only=True)
        self.assertEqual(written["failure"], "output_bytes_limit")
        self.assertEqual(
            reader.deterministic_projection(written), reader.deterministic_projection(digest)
        )

    def test_digest_only_is_write_free_and_matches_closed_file_bytes_and_hashes(self):
        self.put(book(), instrument(), trade())
        written = self.inspect()
        first_output = self.output
        snapshots = {path.name: path.read_bytes() for path in first_output.iterdir()}
        with (
            patch.object(Path, "mkdir", side_effect=AssertionError("digest mode mkdir")),
            patch.object(Path, "open", side_effect=AssertionError("digest mode write")),
        ):
            digest = reader.inspect_offline_v2(
                self.paths,
                json.dumps(self.metadata).encode(),
                first_output,
                self.config,
                digest_only=True,
            )
        self.assertEqual(written, digest)
        self.assertEqual(
            {path.name: path.read_bytes() for path in first_output.iterdir()}, snapshots
        )
        for name, hash_key, size_key in (
            ("source-events.jsonl", "source_events_sha256", "source_event_bytes"),
            ("dispositions.jsonl", "dispositions_sha256", "disposition_bytes"),
        ):
            self.assertEqual(hashlib.sha256(snapshots[name]).hexdigest(), digest[hash_key])
            self.assertEqual(len(snapshots[name]), digest[size_key])

    def test_determinism_projection_keeps_verdicts_and_excludes_added_runtime(self):
        self.put(book(), instrument())
        report = self.inspect(digest_only=True)
        changed = copy.deepcopy(report)
        changed["runtime_seconds"] = 0.01
        self.assertEqual(
            reader.deterministic_projection(report), reader.deterministic_projection(changed)
        )
        changed["status"] = "FAIL"
        self.assertNotEqual(
            reader.deterministic_projection(report), reader.deterministic_projection(changed)
        )
        changed["status"] = report["status"]
        changed["failure"] = "new_failure"
        self.assertNotEqual(
            reader.deterministic_projection(report), reader.deterministic_projection(changed)
        )

    def test_profile_schema_or_excessive_limit_refuses_before_output_open(self):
        self.config["schema"] = "tardis-bitmex-offline-inspection/v200"
        with self.assertRaisesRegex(reader.InspectionFailure, "offline_profile"):
            self.inspect()
        self.assertFalse(self.output.exists())
        self.config["schema"] = reader.SCHEMA
        self.config["limits"]["line_bytes"] = 2097153
        with self.assertRaisesRegex(reader.InspectionFailure, "offline_profile_limits"):
            self.inspect()
        self.assertFalse(self.output.exists())

    def test_unsafe_numeric_json_and_native_amounts_are_not_coerced(self):
        self.put(book(), instrument(), trade(size=True))
        self.assertEqual(self.inspect()["errors"][0]["code"], "native_integer")
        for token, code in ((b"NaN", "nonfinite_json"), (b"1e999999", "numeric_exponent")):
            with self.subTest(token=token):
                self.paths[0].write_bytes(b'2026-07-01T00:00:00Z {"info":' + token + b"}\n")
                self.assertEqual(self.inspect()["failure"], code)
        self.paths[0].write_bytes(b'2026-07-01T00:00:00Z {"info":1,"info":2}\n')
        self.assertEqual(self.inspect()["failure"], "duplicate_json_key")

    def test_receive_minute_membership_and_regression_remain_failures(self):
        self.put(book(), instrument())
        self.paths[1].write_bytes(b'2026-07-01T00:00:59Z {"info":"wrong minute"}\n')
        self.assertEqual(self.inspect()["failure"], "receive_outside_minute")
        self.paths[1].write_bytes(b"")
        raw = self.put(book(), instrument())
        self.paths[0].write_bytes(raw + b'2026-07-01T00:00:00Z {"info":"older"}\n')
        self.assertEqual(self.inspect()["failure"], "receive_order_regression")

    def test_short_write_is_not_counted_or_hashed_as_committed_output(self):
        class ShortFile:
            def write(self, _data):
                return 1

            def flush(self):
                pass

            def close(self):
                pass

        with patch.object(Path, "open", return_value=ShortFile()):
            sink = reader.CanonicalSink(self.root / "short", 10000)
            with self.assertRaisesRegex(reader.InspectionFailure, "short_write"):
                sink.append({"probe": "synthetic"})
            self.assertEqual(sink.bytes, 0)
            self.assertEqual(sink.records, 0)
            self.assertEqual(sink.digest.hexdigest(), hashlib.sha256(b"").hexdigest())
            sink.close()


if __name__ == "__main__":
    unittest.main()
