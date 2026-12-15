#!/usr/bin/env python3
"""Pinned, fixed synthetic native child. No market, model, product protocol or ledger."""

import argparse
import hashlib
import importlib
import json
import os
import re
import resource
import sys
from decimal import Decimal, localcontext
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace

ADMISSION_ID = "r1-01-spot-feasibility-20261215-v1"
MIB = 1024 * 1024
COUNTERS = (
    "construct_intents",
    "construct_returns",
    "run_intents",
    "run_returns",
    "submit_intents",
    "submit_returns",
)
THREAD_NAMES = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "NUMEXPR_MAX_THREADS",
    "RAYON_NUM_THREADS",
)
CONFIG = {
    "kind": "spot_cash_fixture_config_v1",
    "schema_version": 1,
    "native_version": "1.231.0",
    "fixture_time_ns": 1_000_000_000,
    "instrument": {
        "id": "BTCUSDTFIXTURE.SIM",
        "symbol": "BTCUSDTFIXTURE",
        "base": "BTC",
        "quote": "USDT",
        "price_precision": 2,
        "price_increment": "0.01",
        "size_precision": 8,
        "size_increment": "0.00000001",
        "minimum_quantity": "0.00000001",
        "maker_fee": "0",
        "taker_fee": "0.01",
    },
    "venue": {
        "id": "SIM",
        "account_type": "CASH",
        "oms_type": "NETTING",
        "account_base_currency": None,
        "book_type": "L1_MBP",
        "seed": 7,
        "slippage": "0",
        "latency_ns": 0,
    },
    "quote": {
        "bid": "99.00",
        "ask": "100.00",
        "bid_size": "1.00000000",
        "ask_size": "1.00000000",
        "count": 3,
        "step_ns": 1_000_000_000,
    },
    "order": {"type": "MARKET", "side": "BUY", "base_quantity": "0.01000000"},
    "cases": [{"id": "C01", "BTC": "1", "USDT": "10"}, {"id": "C02", "BTC": "1", "USDT": "0.50"}],
    "maximum_engine_runs": 2,
    "maximum_order_submits": 2,
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def decimal_text(value):
    return format(Decimal(str(value)), "f")


def empty_case(case_id):
    return {
        "id": case_id,
        "counters": {key: 0 for key in COUNTERS},
        "before": None,
        "after": None,
        "quotes": [],
        "submitted": False,
        "order_id": None,
        "events": [],
        "fills": [],
        "hypotheses": None,
        "status": "NOT_RUN",
    }


def native_api():
    names = {
        "backtest.engine": ["BacktestEngine"],
        "backtest.models": ["FillModel", "LatencyModel"],
        "config": ["BacktestEngineConfig", "LoggingConfig", "StrategyConfig"],
        "model.currencies": ["BTC", "USDT"],
        "model.data": ["QuoteTick"],
        "model.enums": ["AccountType", "BookType", "OmsType", "OrderSide"],
        "model.identifiers": ["InstrumentId", "Symbol", "TraderId", "Venue"],
        "model.instruments": ["CurrencyPair"],
        "model.objects": ["Money", "Price", "Quantity"],
        "trading.strategy": ["Strategy"],
    }
    api = SimpleNamespace()
    for suffix, symbols in names.items():
        module = importlib.import_module("nautilus_trader." + suffix)
        for symbol in symbols:
            setattr(api, symbol, getattr(module, symbol))
    return api


def account_snapshot(strategy, api, venue):
    account = strategy.cache.account_for_venue(venue)
    if account is None:
        raise ValueError("Synthetic CASH account missing")
    return {
        name: {
            key: decimal_text(getattr(account, method)(currency).as_decimal())
            for key, method in (
                ("total", "balance_total"),
                ("free", "balance_free"),
                ("locked", "balance_locked"),
            )
        }
        for name, currency in (("BTC", api.BTC), ("USDT", api.USDT))
    }


def hypotheses(case):
    if len(case["fills"]) != 1:
        return {"Q": False, "B": False}
    fill = case["fills"][0]
    after = {key: Decimal(value["total"]) for key, value in case["after"].items()}
    unlocked = all(
        Decimal(row["locked"]) == 0 and Decimal(row["free"]) == Decimal(row["total"])
        for snapshot in (case["before"], case["after"])
        for row in snapshot.values()
    )
    fill_events = [event for event in case["events"] if event["kind"] == "OrderFilled"]
    event_matches = len(fill_events) == 1 and all(
        fill_events[0][key] == fill[key] for key in ("order_id", "ts_event", "ts_init")
    )
    common = (
        completed_case(case)
        and event_matches
        and unlocked
        and Decimal(fill["price"]) == Decimal("100")
        and Decimal(fill["quantity"]) == Decimal("0.01")
        and fill["liquidity"] == "TAKER"
        and not any(e["kind"] in ("OrderDenied", "OrderRejected") for e in case["events"])
    )
    q = (
        common
        and fill["commission_currency"] == "USDT"
        and Decimal(fill["commission"]) == Decimal("0.01")
        and after == {"BTC": Decimal("1.01"), "USDT": Decimal("8.99")}
    )
    b = (
        common
        and fill["commission_currency"] == "BTC"
        and Decimal(fill["commission"]) == Decimal("0.0001")
        and after == {"BTC": Decimal("1.0099"), "USDT": Decimal("9")}
    )
    return {"Q": q, "B": b}


def funding_reason(reason):
    if type(reason) is not str or len(reason) > 2048:
        return False
    prefix = "CUM_NOTIONAL_EXCEEDS_FREE_BALANCE:"
    field = "cum_notional"
    if not reason.startswith(prefix):
        prefix = "NOTIONAL_EXCEEDS_FREE_BALANCE:"
        field = "balance_impact"
    match = re.fullmatch(
        prefix + r" free=([0-9]+(?:\.[0-9]+)?) USDT, " + field + r"=(-?[0-9]+(?:\.[0-9]+)?) USDT",
        reason,
    )
    if match is None:
        return False
    free, needed = Decimal(match.group(1)), Decimal(match.group(2))
    return free == Decimal("0.50") and (
        needed > free if field == "cum_notional" else needed < -free
    )


def completed_case(case):
    counts = case["counters"]
    if (
        not all(v == 1 for v in counts.values())
        or case["quotes"] != [CONFIG["fixture_time_ns"] + i * 1_000_000_000 for i in range(3)]
        or not case["submitted"]
        or not case["order_id"]
        or case["before"] is None
        or case["after"] is None
    ):
        return False
    start = "10" if case["id"] == "C01" else "0.50"
    if {key: Decimal(value["total"]) for key, value in case["before"].items()} != {
        "BTC": Decimal("1"),
        "USDT": Decimal(start),
    }:
        return False
    for snapshot in (case["before"], case["after"]):
        for row in snapshot.values():
            if not (
                Decimal(row["total"]) >= 0
                and Decimal(row["locked"]) == 0
                and Decimal(row["free"]) == Decimal(row["total"])
            ):
                return False
    if any(
        not event["event_id"] or event["order_id"] != case["order_id"] for event in case["events"]
    ):
        return False
    for event in case["events"] + case["fills"]:
        if event["order_id"] != case["order_id"] or any(
            type(event[key]) is not int
            or not CONFIG["fixture_time_ns"]
            <= event[key]
            <= CONFIG["fixture_time_ns"] + 2_000_000_000
            for key in ("ts_event", "ts_init")
        ):
            return False
    return True


def funding_rejection(case):
    rejected = [e for e in case["events"] if e["kind"] in ("OrderDenied", "OrderRejected")]
    return (
        completed_case(case)
        and not case["fills"]
        and len(rejected) == 1
        and not any(e["kind"] == "OrderFilled" for e in case["events"])
        and case["before"] == case["after"]
        and funding_reason(rejected[0]["reason"])
    )


def run_case(api, case, funded, progress):
    iid, venue = api.InstrumentId.from_str(CONFIG["instrument"]["id"]), api.Venue("SIM")
    counts = case["counters"]
    case["status"] = "UNKNOWN"

    class FixedBuy(api.Strategy):
        def __init__(self):
            super().__init__(
                api.StrategyConfig(
                    strategy_id="SpotFixture-001",
                    order_id_tag="001",
                    use_uuid_client_order_ids=False,
                    log_events=False,
                    log_commands=False,
                )
            )
            self.callback_error = None

        def on_start(self):
            self.subscribe_quote_ticks(iid)

        def on_quote_tick(self, tick):
            try:
                case["quotes"].append(tick.ts_event)
                if case["submitted"]:
                    return
                cached = self.cache.quote_tick(iid)
                if (
                    cached is None
                    or str(cached.bid_price) != "99.00"
                    or str(cached.ask_price) != "100.00"
                ):
                    raise ValueError("First valid fixture quote was not cached")
                case["before"] = account_snapshot(self, api, venue)
                case["submitted"] = True
                order = self.order_factory.market(
                    instrument_id=iid,
                    order_side=api.OrderSide.BUY,
                    quantity=api.Quantity.from_str("0.01000000"),
                )
                if getattr(order, "is_quote_quantity", False):
                    raise ValueError("Fixture order unexpectedly uses quote quantity")
                case["order_id"] = str(order.client_order_id)
                counts["submit_intents"] += 1
                progress("submit_intent", case)
                self.submit_order(order)
                counts["submit_returns"] += 1
                progress("submit_returned", case)
            except Exception as error:
                self.callback_error = error
                raise

        def on_order_event(self, event):
            case["events"].append(
                {
                    "kind": type(event).__name__,
                    "event_id": str(event.id),
                    "order_id": str(event.client_order_id),
                    "ts_event": event.ts_event,
                    "ts_init": event.ts_init,
                    "reason": str(event.reason) if hasattr(event, "reason") else None,
                }
            )

        def on_order_filled(self, event):
            case["fills"].append(
                {
                    "order_id": str(event.client_order_id),
                    "trade_id": str(event.trade_id),
                    "price": decimal_text(event.last_px),
                    "quantity": decimal_text(event.last_qty),
                    "commission": decimal_text(event.commission.as_decimal()),
                    "commission_currency": str(event.commission.currency),
                    "liquidity": event.liquidity_side.name,
                    "ts_event": event.ts_event,
                    "ts_init": event.ts_init,
                }
            )

    engine = None
    counts["construct_intents"] += 1
    progress("engine_construction_intent", case)
    try:
        engine = api.BacktestEngine(
            config=api.BacktestEngineConfig(
                trader_id=api.TraderId("TICKWITNESS-001"),
                logging=api.LoggingConfig(bypass_logging=True),
                run_analysis=False,
            )
        )
        counts["construct_returns"] += 1
        progress("engine_construction_returned", case)
        engine.add_venue(
            venue=venue,
            oms_type=api.OmsType.NETTING,
            account_type=api.AccountType.CASH,
            base_currency=None,
            starting_balances=[
                api.Money.from_str(funded["BTC"] + " BTC"),
                api.Money.from_str(funded["USDT"] + " USDT"),
            ],
            book_type=api.BookType.L1_MBP,
            fill_model=api.FillModel(prob_fill_on_limit=1.0, prob_slippage=0.0, random_seed=7),
            latency_model=api.LatencyModel(
                base_latency_nanos=0,
                insert_latency_nanos=0,
                update_latency_nanos=0,
                cancel_latency_nanos=0,
            ),
            use_message_queue=True,
            use_random_ids=False,
            trade_execution=True,
            bar_execution=False,
            queue_position=False,
            liquidity_consumption=True,
        )
        engine.add_instrument(
            api.CurrencyPair(
                instrument_id=iid,
                raw_symbol=api.Symbol("BTCUSDTFIXTURE"),
                base_currency=api.BTC,
                quote_currency=api.USDT,
                price_precision=2,
                size_precision=8,
                price_increment=api.Price.from_str("0.01"),
                size_increment=api.Quantity.from_str("0.00000001"),
                lot_size=api.Quantity.from_str("0.00000001"),
                min_quantity=api.Quantity.from_str("0.00000001"),
                margin_init=Decimal("0"),
                margin_maint=Decimal("0"),
                maker_fee=Decimal("0"),
                taker_fee=Decimal("0.01"),
                ts_event=CONFIG["fixture_time_ns"],
                ts_init=CONFIG["fixture_time_ns"],
            )
        )
        engine.add_data(
            [
                api.QuoteTick(
                    instrument_id=iid,
                    bid_price=api.Price.from_str("99.00"),
                    ask_price=api.Price.from_str("100.00"),
                    bid_size=api.Quantity.from_str("1.00000000"),
                    ask_size=api.Quantity.from_str("1.00000000"),
                    ts_event=CONFIG["fixture_time_ns"] + i * 1_000_000_000,
                    ts_init=CONFIG["fixture_time_ns"] + i * 1_000_000_000,
                )
                for i in range(3)
            ]
        )
        strategy = FixedBuy()
        engine.add_strategy(strategy)
        counts["run_intents"] += 1
        progress("engine_run_intent", case)
        engine.run()
        counts["run_returns"] += 1
        progress("engine_run_returned", case)
        if strategy.callback_error is not None:
            raise strategy.callback_error
        case["after"] = account_snapshot(strategy, api, venue)
        if case["before"] is None:
            raise ValueError("Fixture never observed a valid first quote")
        if case["id"] == "C01":
            case["hypotheses"] = hypotheses(case)
            passed = case["hypotheses"]["Q"] != case["hypotheses"]["B"]
        else:
            passed = funding_rejection(case)
        case["status"] = "PASS" if passed else "FAIL"
        progress("case_observed", case, case)
        if not passed:
            raise ValueError("Fixed case failed its preregistered observations")
    finally:
        if engine is not None:
            engine.dispose()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--config-sha256", required=True)
    args = parser.parse_args(argv)
    root = args.out
    if (
        not root.is_absolute()
        or root.resolve() != root
        or not root.is_dir()
        or root.is_symlink()
        or root.stat().st_uid != os.getuid()
        or re.fullmatch(r"[0-9a-f]{40}", args.source) is None
        or re.fullmatch(r"[0-9a-f]{64}", args.config_sha256) is None
    ):
        raise ValueError(
            "Worker requires the original owned root and exact source/config identities"
        )
    result = {
        "kind": "spot_cash_probe_result_v1",
        "schema_version": 1,
        "admission_id": ADMISSION_ID,
        "source_sha": args.source,
        "config_sha256": args.config_sha256,
        "native_version": "UNKNOWN",
        "process": {
            "pid": os.getpid(),
            "parent_pid": os.getppid(),
            "process_group": os.getpgrp(),
            "session_id": os.getsid(0),
        },
        "environment": {
            "python": sys.version.split()[0],
            "platform": sys.platform,
            "machine": os.uname().machine,
        },
        "resources": {
            "cpu": list(resource.getrlimit(resource.RLIMIT_CPU)),
            "address_space": list(resource.getrlimit(resource.RLIMIT_AS)),
            "file": list(resource.getrlimit(resource.RLIMIT_FSIZE)),
            "core": list(resource.getrlimit(resource.RLIMIT_CORE)),
            "threads": {name: os.environ.get(name) for name in THREAD_NAMES},
        },
        "precision": None,
        "money": [],
        "counters": {key: 0 for key in COUNTERS},
        "cases": [empty_case("C01"), empty_case("C02")],
        "error": None,
        "synthetic_probe": "FAIL",
    }

    def progress(phase, case=None, observation=None):
        result["counters"] = {
            key: sum(c["counters"][key] for c in result["cases"]) for key in COUNTERS
        }
        row = {
            "phase": phase,
            "case": None if case is None else case["id"],
            "counters": dict(result["counters"]),
            "observation": observation,
        }
        raw = canonical(row) + b"\n"
        if len(raw) > MIB:
            raise ValueError("Progress record exceeds 1 MiB")
        descriptor = os.open(
            root / "progress.jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600
        )
        with os.fdopen(descriptor, "ab") as stream:
            if os.fstat(stream.fileno()).st_size + len(raw) > MIB:
                raise ValueError("Cumulative progress exceeds 1 MiB")
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())

    if (root / "result.json").exists() or (root / "result.pending").exists():
        raise ValueError("A committed or partial result cannot be executed again")
    phase = "input"
    try:
        admission_raw = (root / "admission.json").read_bytes()
        launch_raw = (root / "launch.json").read_bytes()
        if len(admission_raw) > MIB or len(launch_raw) > MIB:
            raise ValueError("Worker admission evidence exceeds limit")
        admission, launch = json.loads(admission_raw), json.loads(launch_raw)
        if (
            admission.get("admission_id") != ADMISSION_ID
            or admission.get("source_sha") != args.source
            or admission.get("config_sha256") != args.config_sha256
            or admission.get("output_root") != str(root)
            or admission.get("reserved_cases") != ["C01", "C02"]
            or launch.get("admission_sha256") != hashlib.sha256(admission_raw).hexdigest()
            or launch.get("source_sha") != args.source
            or launch.get("launch_intent") is not True
        ):
            raise ValueError("Worker lacks the original admitted launch")
        config_raw = (root / "config.json").read_bytes()
        if len(config_raw) > 65536 or hashlib.sha256(config_raw).hexdigest() != args.config_sha256:
            raise ValueError("Worker configuration identity mismatch")
        if config_raw != canonical(CONFIG):
            raise ValueError("Worker requires the exact frozen synthetic configuration")
        progress("worker_initialized")
        phase = "dependency"
        result["native_version"] = metadata.version("nautilus_trader")
        if result["native_version"] != "1.231.0":
            raise ValueError("Pinned native version differs")
        api = native_api()
        progress("native_import_returned")
        result["precision"] = {"BTC": api.BTC.precision, "USDT": api.USDT.precision}
        with localcontext() as ctx:
            ctx.prec = 50
            unit = Decimal(1).scaleb(-api.USDT.precision)
            for factor in ("0.49", "0.50", "0.51", "1.50"):
                value = unit * Decimal(factor)
                observation = {"input": decimal_text(value), "value": None, "error": None}
                try:
                    observation["value"] = decimal_text(api.Money(value, api.USDT).as_decimal())
                except Exception as error:
                    observation["error"] = (type(error).__name__ + ": " + str(error))[:512]
                result["money"].append(observation)
            progress("money_observed", observation=result["money"])
            for case, funded in zip(result["cases"], CONFIG["cases"], strict=True):
                phase = case["id"]
                run_case(api, case, funded, progress)
        result["synthetic_probe"] = "PASS"
    except Exception as error:
        result["error"] = {
            "phase": phase,
            "type": type(error).__name__,
            "message": str(error)[:512],
        }
        progress("worker_failure", observation=result["error"])
    result["counters"] = {key: sum(c["counters"][key] for c in result["cases"]) for key in COUNTERS}
    raw = canonical(result)
    if len(raw) > MIB:
        raise ValueError("Result exceeds 1 MiB")
    with (root / "result.pending").open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(root / "result.pending", root / "result.json")
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return 0 if result["synthetic_probe"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
