#!/usr/bin/env python3
"""One rights-denied, synthetic CASH diagnostic; all native work is in one child."""

import argparse
import hashlib
import json
import os
import re
import resource
import signal
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

ADMISSION_ID = "r1-01-spot-feasibility-20261215-v1"
REPOSITORY = "Darrenus/tickwitness"
BRANCH = "codex/r1-feasibility"
CONTROL_BRANCH = BRANCH + "-controls"
WORKFLOW_PATH = ".github/workflows/docs.yml"
MIB = 1024 * 1024
LIMITS = {
    "wall_seconds": 60,
    "termination_seconds": 2,
    "cpu_seconds": 30,
    "address_space_bytes": 8 * 1024**3,
    "file_bytes": 4 * MIB,
    "result_bytes": MIB,
    "managed_bytes": 16 * MIB,
    "core_bytes": 0,
}
THREADS = {
    name: "1"
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "BLIS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "NUMEXPR_MAX_THREADS",
        "RAYON_NUM_THREADS",
    )
}
COUNTERS = (
    "construct_intents",
    "construct_returns",
    "run_intents",
    "run_returns",
    "submit_intents",
    "submit_returns",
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
FILE_LIMITS = {
    name: MIB
    for name in (
        "request.json",
        "registry-native.json",
        "registry-controls.json",
        "admission.json",
        "config.json",
        "launch.json",
        "progress.jsonl",
        "result.json",
        "result.pending",
        "summary.json",
        "inventory.json",
        "refusal.json",
    )
}
FILE_LIMITS.update({"stdout.txt": 4 * MIB, "stderr.txt": 4 * MIB})


class Refusal(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class Interrupted(BaseException):
    def __init__(self, signum):
        self.signum = signum


class DeadlineExpired(BaseException):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, code, message):
    if not condition:
        raise Refusal(code, message)


def exact(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), "invalid_output", label + " fields")
    return value


def integer(value, low, high, label):
    require(type(value) is int and low <= value <= high, "invalid_output", label + " integer")
    return value


def strict_json(raw, limit=MIB):
    require(type(raw) is bytes and 0 < len(raw) <= limit, "invalid_output", "JSON byte limit")

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "invalid_output", "Duplicate JSON key")
            result[key] = value
        return result

    def invalid(_value):
        raise Refusal("invalid_output", "Non-integer JSON number")

    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=pairs,
            parse_float=invalid,
            parse_constant=invalid,
        )
    except (ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, Refusal):
            raise
        raise Refusal("invalid_output", "Invalid UTF-8 JSON") from error


def write_once(root, name, value):
    raw = canonical(value)
    require(name in FILE_LIMITS and len(raw) <= FILE_LIMITS[name], "output_limit", "Output limit")
    with (root / name).open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return raw


def read_file(root, name):
    require(name in FILE_LIMITS, "unsafe_output", "Unknown managed filename")
    descriptor = os.open(root / name, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        require(
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "unsafe_output", "Nonregular output"
        )
        require(info.st_size <= FILE_LIMITS[name], "output_limit", "Managed file limit")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(FILE_LIMITS[name] + 1)
        require(len(raw) <= FILE_LIMITS[name], "output_limit", "Managed file grew beyond limit")
        return raw
    finally:
        os.close(descriptor)


def owned_root(value, create=False):
    root = Path(value)
    require(root.is_absolute(), "unsafe_output", "Output root must be absolute")
    require(root.parent.resolve() == root.parent, "unsafe_output", "Output parent must not alias")
    if create:
        root.mkdir(mode=0o700)
    info = root.lstat()
    require(
        stat.S_ISDIR(info.st_mode) and not root.is_symlink() and info.st_uid == os.getuid(),
        "unsafe_output",
        "Output root must be an owned directory",
    )
    return root


def bound_output(value, environment):
    temporary = Path(environment.get("RUNNER_TEMP", ""))
    require(
        temporary.is_absolute() and temporary.resolve() == temporary,
        "admission_refused",
        "Runner temp must be canonical and absolute",
    )
    info = temporary.lstat()
    require(
        stat.S_ISDIR(info.st_mode) and not temporary.is_symlink() and info.st_uid == os.getuid(),
        "admission_refused",
        "Runner temp must be an owned directory",
    )
    expected = temporary / ("r1-spot-feasibility-" + environment["GITHUB_RUN_ID"])
    require(Path(value) == expected, "admission_refused", "Output root is fixed for this admission")
    return expected


def context(environment):
    expected = {
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_ACTOR": "Darrenus",
        "GITHUB_REF": "refs/heads/" + BRANCH,
        "GITHUB_RUN_ATTEMPT": "1",
    }
    require(
        all(environment.get(k) == v for k, v in expected.items()),
        "admission_refused",
        "Wrong event, owner, repository, branch or native attempt",
    )
    sha, run_id = environment.get("GITHUB_SHA", ""), environment.get("GITHUB_RUN_ID", "")
    require(
        re.fullmatch(r"[0-9a-f]{40}", sha) is not None
        and re.fullmatch(r"[1-9][0-9]*", run_id) is not None,
        "admission_refused",
        "Missing exact source or run identity",
    )
    return {"source_sha": sha, "run_id": int(run_id), "run_attempt": 1}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Refusal("admission_refused", "Registry redirect refused")


def fetch_registry(branch, token):
    require(branch in (BRANCH, CONTROL_BRANCH), "admission_refused", "Unknown registry branch")
    url = "https://api.github.com/repos/" + REPOSITORY + "/actions/workflows/docs.yml/runs?"
    url += urllib.parse.urlencode({"event": "workflow_dispatch", "branch": branch, "per_page": 100})
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(request, timeout=10) as response:
            require(
                response.status == 200 and response.geturl() == url,
                "admission_refused",
                "Unexpected registry response",
            )
            links = response.headers.get_all("Link") or []
            require(
                not re.search(r"\bnext\b", ",".join(links), re.I),
                "admission_refused",
                "Registry has a next page",
            )
            raw = response.read(MIB + 1)
    except (urllib.error.URLError, OSError, TimeoutError) as error:
        raise Refusal(
            "admission_refused", "Registry request failed: " + type(error).__name__
        ) from error
    require(len(raw) <= MIB, "admission_refused", "Registry response exceeds 1 MiB")
    return raw


def registry(raw, branch):
    document = strict_json(raw)
    exact(document, ("total_count", "workflow_runs"), "Registry")
    rows = document["workflow_runs"]
    require(
        type(rows) is list
        and type(document["total_count"]) is int
        and document["total_count"] == len(rows) <= 100,
        "admission_refused",
        "Incomplete registry",
    )
    ids, numbers = set(), set()
    for row in rows:
        require(type(row) is dict, "admission_refused", "Invalid registry row")
        for field in ("id", "run_number", "run_attempt", "workflow_id"):
            integer(row.get(field), 1, 2**63 - 1, "Registry " + field)
        require(
            row["id"] not in ids and row["run_number"] not in numbers,
            "admission_refused",
            "Duplicate run identity",
        )
        ids.add(row["id"])
        numbers.add(row["run_number"])
        require(
            row.get("path") == WORKFLOW_PATH
            and row.get("event") == "workflow_dispatch"
            and row.get("head_branch") == branch
            and type(row.get("head_sha")) is str
            and re.fullmatch(r"[0-9a-f]{40}", row["head_sha"]) is not None
            and type(row.get("actor")) is dict
            and type(row["actor"].get("login")) is str,
            "admission_refused",
            "Registry workflow, source or event mismatch",
        )
        try:
            created = datetime.strptime(row["created_at"], "%Y-%m-%dT%H:%M:%SZ")
        except (KeyError, ValueError, TypeError) as error:
            raise Refusal("admission_refused", "Invalid registry chronology") from error
        row["_created"] = created
    return rows


def select_admission(native_raw, controls_raw, ctx):
    natives, controls = registry(native_raw, BRANCH), registry(controls_raw, CONTROL_BRANCH)
    matches = [row for row in natives if row["id"] == ctx["run_id"]]
    require(len(matches) == 1, "admission_refused", "Current native dispatch is not registered")
    current = matches[0]
    require(
        current["head_sha"] == ctx["source_sha"]
        and current["actor"]["login"] == "Darrenus"
        and current["run_attempt"] == 1
        and current.get("status") == "in_progress"
        and current.get("conclusion") is None,
        "admission_refused",
        "Current native run mismatch",
    )
    for other in natives:
        if other["id"] == current["id"]:
            continue
        require(
            other["workflow_id"] == current["workflow_id"], "admission_refused", "Workflow changed"
        )
        earlier = other["run_number"] < current["run_number"]
        require(
            (other["id"] < current["id"]) == earlier
            and (
                other["_created"] <= current["_created"]
                if earlier
                else other["_created"] >= current["_created"]
            ),
            "admission_refused",
            "Ambiguous run chronology",
        )
        require(not earlier, "admission_refused", "A prior native dispatch consumed this admission")
    require(
        all(row["workflow_id"] == current["workflow_id"] for row in controls),
        "admission_refused",
        "Controls registry workflow is inconsistent",
    )
    passed = [
        row
        for row in controls
        if row["head_sha"] == ctx["source_sha"]
        and row["actor"]["login"] == "Darrenus"
        and row.get("status") == "completed"
        and row.get("conclusion") == "success"
        and row["workflow_id"] == current["workflow_id"]
    ]
    require(passed, "admission_refused", "No successful same-source controls dispatch")
    chosen = max(passed, key=lambda row: row["run_number"])
    try:
        updated = datetime.strptime(chosen["updated_at"], "%Y-%m-%dT%H:%M:%SZ")
    except (KeyError, TypeError, ValueError) as error:
        raise Refusal(
            "admission_refused", "Controls lack conservative completion chronology"
        ) from error
    require(
        chosen["id"] < current["id"]
        and chosen["run_number"] < current["run_number"]
        and chosen["_created"] <= updated <= current["_created"],
        "admission_refused",
        "Controls must have succeeded before native dispatch",
    )
    fields = (
        "id",
        "run_number",
        "run_attempt",
        "head_sha",
        "head_branch",
        "event",
        "status",
        "conclusion",
        "workflow_id",
        "path",
        "created_at",
        "updated_at",
    )
    return {
        "native": {k: current[k] for k in fields},
        "controls": {k: chosen[k] for k in fields},
        "actor": "Darrenus",
    }


def admit(output, environment=None):
    environment = os.environ if environment is None else environment
    ctx = context(environment)
    token = environment.get("GITHUB_TOKEN", "")
    require(type(token) is str and token, "admission_refused", "Missing parent metadata token")
    root = owned_root(bound_output(output, environment), create=True)
    write_once(
        root,
        "request.json",
        {
            "admission_id": ADMISSION_ID,
            **ctx,
            "output_root": str(root),
            "reserved_cases": ["C01", "C02"],
        },
    )
    try:
        native = fetch_registry(BRANCH, token)
        write_raw_once(root, "registry-native.json", native)
        controls = fetch_registry(CONTROL_BRANCH, token)
        write_raw_once(root, "registry-controls.json", controls)
        proof = select_admission(native, controls, ctx)
        config_raw = write_once(root, "config.json", CONFIG)
        admission = {
            "kind": "spot_cash_admission_v1",
            "schema_version": 1,
            "admission_id": ADMISSION_ID,
            **ctx,
            "output_root": str(root),
            "reserved_cases": ["C01", "C02"],
            "reserved_engine_runs": 2,
            "reserved_submits": 2,
            "registries": {"native": digest(native), "controls": digest(controls)},
            "registry_proof": proof,
            "config_sha256": digest(config_raw),
            "limits": LIMITS,
            "worker_sha256": digest(worker_path().read_bytes()),
            "supervisor_sha256": digest(Path(__file__).read_bytes()),
        }
        write_once(root, "admission.json", admission)
        return admission
    except Exception as error:
        write_once(
            root,
            "refusal.json",
            {
                "status": "REFUSED",
                "admission_id": ADMISSION_ID,
                **ctx,
                "error_type": type(error).__name__,
                "message": safe_message(error),
            },
        )
        raise


def safe_message(error):
    return str(error)[:512]


def write_raw_once(root, name, raw):
    require(
        name in FILE_LIMITS and len(raw) <= FILE_LIMITS[name], "output_limit", "Raw output limit"
    )
    with (root / name).open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def worker_path():
    return Path(__file__).resolve().parents[1] / "research/spikes/spot_cash/probe.py"


def number(value):
    require(
        type(value) is str and re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value),
        "invalid_output",
        "Expected exact decimal string",
    )
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise Refusal("invalid_output", "Invalid decimal") from error
    require(result.is_finite(), "invalid_output", "Nonfinite decimal")
    return result


def balances(value):
    exact(value, ("BTC", "USDT"), "Balances")
    for currency in ("BTC", "USDT"):
        row = exact(value[currency], ("total", "free", "locked"), "Balance")
        total, free, locked = (number(row[key]) for key in ("total", "free", "locked"))
        require(
            total >= 0 and free >= 0 and locked >= 0 and total == free + locked,
            "invalid_output",
            "Broken per-asset conservation",
        )
    return {k: number(v["total"]) for k, v in value.items()}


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


def case_verdict(case):
    before, after = balances(case["before"]), balances(case["after"])
    start = Decimal("10") if case["id"] == "C01" else Decimal("0.50")
    require(before == {"BTC": Decimal("1"), "USDT": start}, "invalid_output", "Starting balances")
    require(
        all(
            number(row["locked"]) == 0 and number(row["free"]) == number(row["total"])
            for snapshot in (case["before"], case["after"])
            for row in snapshot.values()
        ),
        "invalid_output",
        "Finished market fixture retained locks",
    )
    if case["id"] == "C01":
        fills = case["fills"]
        fill_events = [e for e in case["events"] if e["kind"] == "OrderFilled"]
        valid = len(fills) == len(fill_events) == 1 and not any(
            e["kind"] in ("OrderDenied", "OrderRejected") for e in case["events"]
        )
        if valid:
            valid = all(
                fill_events[0][k] == fills[0][k] for k in ("order_id", "ts_event", "ts_init")
            )
        q = b = False
        if valid:
            fill = fills[0]
            common = (
                number(fill["quantity"]) == Decimal("0.01")
                and number(fill["price"]) == Decimal("100")
                and fill["liquidity"] == "TAKER"
            )
            q = (
                common
                and fill["commission_currency"] == "USDT"
                and number(fill["commission"]) == Decimal("0.01")
                and after == {"BTC": Decimal("1.01"), "USDT": Decimal("8.99")}
            )
            b = (
                common
                and fill["commission_currency"] == "BTC"
                and number(fill["commission"]) == Decimal("0.0001")
                and after == {"BTC": Decimal("1.0099"), "USDT": Decimal("9")}
            )
        return {"Q": q, "B": b}, q != b
    rejected = [e for e in case["events"] if e["kind"] in ("OrderDenied", "OrderRejected")]
    return None, (
        not case["fills"]
        and len(rejected) == 1
        and not any(e["kind"] == "OrderFilled" for e in case["events"])
        and all(funding_reason(e["reason"]) for e in rejected)
        and before == after
    )


def validate_result(document, source_sha, config_sha, expected_pid=None, expected_parent=None):
    exact(
        document,
        (
            "kind",
            "schema_version",
            "admission_id",
            "source_sha",
            "config_sha256",
            "native_version",
            "environment",
            "resources",
            "precision",
            "money",
            "counters",
            "cases",
            "error",
            "synthetic_probe",
            "process",
        ),
        "Probe result",
    )
    require(
        document["kind"] == "spot_cash_probe_result_v1"
        and type(document["schema_version"]) is int
        and document["schema_version"] == 1
        and document["admission_id"] == ADMISSION_ID
        and document["source_sha"] == source_sha
        and document["config_sha256"] == config_sha
        and document["native_version"] == "1.231.0",
        "invalid_output",
        "Probe source/config/type/version mismatch",
    )
    process = exact(
        document["process"], ("pid", "parent_pid", "process_group", "session_id"), "Process"
    )
    for value in process.values():
        integer(value, 1, 2**31 - 1, "Process identity")
    require(
        process["pid"] == process["process_group"] == process["session_id"]
        and (expected_pid is None or process["pid"] == expected_pid)
        and (expected_parent is None or process["parent_pid"] == expected_parent),
        "invalid_output",
        "Actual child identity differs",
    )
    exact(document["environment"], ("python", "platform", "machine"), "Environment")
    require(
        document["environment"]["platform"] == "linux"
        and all(type(v) is str and 0 < len(v) <= 256 for v in document["environment"].values()),
        "invalid_output",
        "Invalid environment",
    )
    expected_resources = {
        "cpu": [30, 30],
        "address_space": [8 * 1024**3] * 2,
        "file": [4 * MIB] * 2,
        "core": [0, 0],
        "threads": THREADS,
    }
    exact(document["resources"], expected_resources, "Resources")
    for key in ("cpu", "address_space", "file", "core"):
        require(
            type(document["resources"][key]) is list
            and all(type(value) is int for value in document["resources"][key]),
            "invalid_output",
            "Resource limit type",
        )
    require(document["resources"] == expected_resources, "invalid_output", "Native limits differ")
    cases = document["cases"]
    require(
        type(cases) is list and [c.get("id") for c in cases if type(c) is dict] == ["C01", "C02"],
        "invalid_output",
        "Exactly two ordered reserved cases required",
    )
    totals = {k: 0 for k in COUNTERS}
    for case in cases:
        exact(
            case,
            (
                "id",
                "counters",
                "before",
                "after",
                "quotes",
                "submitted",
                "order_id",
                "events",
                "fills",
                "hypotheses",
                "status",
            ),
            "Case",
        )
        exact(case["counters"], COUNTERS, "Case counters")
        counts = case["counters"]
        for k in COUNTERS:
            integer(counts[k], 0, 1, k)
            totals[k] += counts[k]
        require(
            counts["construct_returns"] <= counts["construct_intents"]
            and counts["run_intents"] <= counts["construct_returns"]
            and counts["run_returns"] <= counts["run_intents"]
            and counts["submit_intents"] <= counts["run_intents"]
            and counts["submit_returns"] <= counts["submit_intents"],
            "invalid_output",
            "Incoherent case counters",
        )
        require(
            type(case["submitted"]) is bool and (case["submitted"] or not counts["submit_intents"]),
            "invalid_output",
            "Submit flag",
        )
        require(
            type(case["quotes"]) is list
            and len(case["quotes"]) <= 3
            and case["quotes"]
            == [CONFIG["fixture_time_ns"] + i * 1_000_000_000 for i in range(len(case["quotes"]))],
            "invalid_output",
            "Quote prefix differs",
        )
        for snapshot in (case["before"], case["after"]):
            if snapshot is not None:
                balances(snapshot)
        for key in ("events", "fills"):
            require(
                type(case[key]) is list and len(case[key]) <= 64, "invalid_output", "Event limit"
            )
        for event in case["events"]:
            exact(event, ("kind", "event_id", "order_id", "ts_event", "ts_init", "reason"), "Event")
            require(
                all(
                    type(event[k]) is str and 0 < len(event[k]) <= 256
                    for k in ("kind", "event_id", "order_id")
                ),
                "invalid_output",
                "Event identities",
            )
            for k in ("ts_event", "ts_init"):
                integer(
                    event[k],
                    CONFIG["fixture_time_ns"],
                    CONFIG["fixture_time_ns"] + 2_000_000_000,
                    k,
                )
            require(
                event["reason"] is None
                or (type(event["reason"]) is str and len(event["reason"]) <= 2048),
                "invalid_output",
                "Event reason",
            )
            require(event["order_id"] == case["order_id"], "invalid_output", "Event order mismatch")
        for fill in case["fills"]:
            exact(
                fill,
                (
                    "order_id",
                    "trade_id",
                    "price",
                    "quantity",
                    "commission",
                    "commission_currency",
                    "liquidity",
                    "ts_event",
                    "ts_init",
                ),
                "Fill",
            )
            require(
                fill["order_id"] == case["order_id"]
                and all(
                    type(fill[k]) is str and 0 < len(fill[k]) <= 256
                    for k in ("trade_id", "commission_currency", "liquidity")
                ),
                "invalid_output",
                "Fill order mismatch",
            )
            for k in ("price", "quantity", "commission"):
                require(number(fill[k]) >= 0, "invalid_output", "Negative fill value")
            for k in ("ts_event", "ts_init"):
                integer(
                    fill[k], CONFIG["fixture_time_ns"], CONFIG["fixture_time_ns"] + 2_000_000_000, k
                )
        if case["status"] == "NOT_RUN":
            require(
                not any(counts.values())
                and case["before"] is None
                and case["after"] is None
                and not case["quotes"]
                and not case["events"]
                and not case["fills"]
                and not case["submitted"]
                and case["order_id"] is None
                and case["hypotheses"] is None,
                "invalid_output",
                "Unrun case has execution evidence",
            )
        elif case["status"] in ("PASS", "FAIL"):
            require(
                all(v == 1 for v in counts.values())
                and case["quotes"]
                == [CONFIG["fixture_time_ns"] + i * 1_000_000_000 for i in range(3)]
                and case["submitted"]
                and type(case["order_id"]) is str
                and case["order_id"],
                "invalid_output",
                "Incomplete case",
            )
            hypotheses, passed = case_verdict(case)
            require(
                case["hypotheses"] == hypotheses
                and (
                    hypotheses is None or all(type(v) is bool for v in case["hypotheses"].values())
                )
                and case["status"] == ("PASS" if passed else "FAIL"),
                "invalid_output",
                "False case verdict or hypotheses",
            )
        else:
            require(
                case["status"] == "UNKNOWN"
                and case["hypotheses"] is None
                and document["error"] is not None,
                "invalid_output",
                "Unknown case lacks explicit failure",
            )
    exact(document["counters"], COUNTERS, "Global counters")
    require(
        document["counters"] == totals
        and all(type(v) is int and 0 <= v <= 2 for v in document["counters"].values()),
        "invalid_output",
        "Global counters differ",
    )
    require(
        cases[0]["status"] == "PASS" or cases[1]["status"] == "NOT_RUN",
        "invalid_output",
        "Second case executed after first case failure",
    )
    passed = all(c["status"] == "PASS" for c in cases) and document["error"] is None
    require(
        document["synthetic_probe"] == ("PASS" if passed else "FAIL"),
        "invalid_output",
        "False overall synthetic success",
    )
    if document["error"] is not None:
        exact(document["error"], ("phase", "type", "message"), "Failure")
        require(
            all(type(v) is str and len(v) <= 512 for v in document["error"].values())
            and not passed,
            "invalid_output",
            "Invalid error",
        )
    require(passed or document["error"] is not None, "invalid_output", "Missing failure reason")
    if document["precision"] is not None:
        exact(document["precision"], ("BTC", "USDT"), "Currency precision")
        for value in document["precision"].values():
            integer(value, 0, 18, "Precision")
        require(
            type(document["money"]) is list
            and 0 <= len(document["money"]) <= 4
            and (not passed or len(document["money"]) == 4),
            "invalid_output",
            "Money observation count",
        )
        unit = Decimal(1).scaleb(-document["precision"]["USDT"])
        for observation, factor in zip(
            document["money"], ("0.49", "0.50", "0.51", "1.50"), strict=False
        ):
            exact(observation, ("input", "value", "error"), "Money observation")
            require(
                number(observation["input"]) == unit * Decimal(factor),
                "invalid_output",
                "Money input changed",
            )
            require(
                (observation["value"] is None) != (observation["error"] is None),
                "invalid_output",
                "Money outcome missing or ambiguous",
            )
            if observation["value"] is not None:
                number(observation["value"])
            else:
                require(
                    type(observation["error"]) is str and len(observation["error"]) <= 512,
                    "invalid_output",
                    "Money exception",
                )
    else:
        require(
            not passed and document["money"] == [], "invalid_output", "Missing native precision"
        )
    return document["synthetic_probe"]


def inventory(root):
    rows, total = [], 0
    for item in sorted(root.iterdir()):
        require(item.name in FILE_LIMITS, "output_limit", "Unexpected managed output")
        raw = read_file(root, item.name)
        total += len(raw)
        require(total <= LIMITS["managed_bytes"], "output_limit", "Managed output exceeds 16 MiB")
        rows.append({"name": item.name, "bytes": len(raw), "sha256": digest(raw)})
    return rows


def child_environment():
    return {"PATH": os.defpath, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC", **THREADS}


def child_limits():
    for kind, value in (
        (resource.RLIMIT_CPU, 30),
        (resource.RLIMIT_AS, 8 * 1024**3),
        (resource.RLIMIT_FSIZE, 4 * MIB),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(kind, (value, value))


def terminate_group(process):
    facts = {
        "kill_attempted": False,
        "process_reaped": False,
        "group_absent": None,
        "exit_code": None,
    }
    if process is None:
        return facts
    until = time.monotonic() + 2
    try:
        facts["kill_attempted"] = True
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError:
        return facts
    try:
        facts["exit_code"] = process.wait(timeout=max(0.001, until - time.monotonic()))
        facts["process_reaped"] = True
    except (OSError, subprocess.TimeoutExpired):
        pass
    while time.monotonic() < until:
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            facts["group_absent"] = True
            break
        except OSError:
            break
        time.sleep(min(0.02, max(0, until - time.monotonic())))
    if facts["group_absent"] is None:
        facts["group_absent"] = False
    return facts


def progress_observations(root):
    if not (root / "progress.jsonl").exists():
        return []
    rows = []
    for line in read_file(root, "progress.jsonl").splitlines():
        try:
            rows.append(strict_json(line))
        except Refusal:
            rows.append({"kind": "partial_progress_unparseable", "sha256": digest(line)})
    return rows


def validate_progress(rows, document):
    require(
        type(rows) is list and 0 < len(rows) <= 32,
        "invalid_output",
        "Missing or excessive progress records",
    )
    phases = {
        "worker_initialized",
        "native_import_returned",
        "money_observed",
        "worker_failure",
        "engine_construction_intent",
        "engine_construction_returned",
        "engine_run_intent",
        "submit_intent",
        "submit_returned",
        "engine_run_returned",
        "case_observed",
    }
    previous = {key: 0 for key in COUNTERS}
    for row in rows:
        exact(row, ("phase", "case", "counters", "observation"), "Progress")
        require(
            row["phase"] in phases and row["case"] in (None, "C01", "C02"),
            "invalid_output",
            "Unknown progress phase or case",
        )
        exact(row["counters"], COUNTERS, "Progress counters")
        for key in COUNTERS:
            integer(row["counters"][key], previous[key], document["counters"][key], key)
        previous = row["counters"]
    if document["synthetic_probe"] != "PASS":
        return
    expected = [
        (phase, None, {key: 0 for key in COUNTERS}, observation)
        for phase, observation in (
            ("worker_initialized", None),
            ("native_import_returned", None),
            ("money_observed", document["money"]),
        )
    ]
    counters = {key: 0 for key in COUNTERS}
    changes = (
        ("engine_construction_intent", "construct_intents"),
        ("engine_construction_returned", "construct_returns"),
        ("engine_run_intent", "run_intents"),
        ("submit_intent", "submit_intents"),
        ("submit_returned", "submit_returns"),
        ("engine_run_returned", "run_returns"),
    )
    for case in document["cases"]:
        for phase, counter in changes:
            counters[counter] += 1
            expected.append((phase, case["id"], dict(counters), None))
        expected.append(("case_observed", case["id"], dict(counters), case))
    require(
        rows
        == [
            {"phase": phase, "case": case, "counters": counts, "observation": observation}
            for phase, case, counts, observation in expected
        ],
        "invalid_output",
        "Complete progress does not bind the fixed calls and observations",
    )


def run_probe(output, python, environment=None):
    started = time.monotonic()
    environment = os.environ if environment is None else environment
    ctx = context(environment)
    root = owned_root(bound_output(output, environment))
    admission_raw = read_file(root, "admission.json")
    admission = strict_json(admission_raw)
    exact(
        admission,
        (
            "kind",
            "schema_version",
            "admission_id",
            "source_sha",
            "run_id",
            "run_attempt",
            "output_root",
            "reserved_cases",
            "reserved_engine_runs",
            "reserved_submits",
            "registries",
            "registry_proof",
            "config_sha256",
            "limits",
            "worker_sha256",
            "supervisor_sha256",
        ),
        "Admission",
    )
    require(
        type(admission["schema_version"]) is int
        and admission["schema_version"] == 1
        and type(admission["run_id"]) is int
        and type(admission["run_attempt"]) is int,
        "admission_refused",
        "Admission scalar types",
    )
    require(
        admission.get("kind") == "spot_cash_admission_v1"
        and admission.get("admission_id") == ADMISSION_ID
        and all(admission.get(k) == v for k, v in ctx.items())
        and admission.get("output_root") == str(root)
        and admission.get("limits") == LIMITS
        and admission.get("reserved_cases") == ["C01", "C02"]
        and admission.get("reserved_engine_runs") == 2
        and admission.get("reserved_submits") == 2,
        "admission_refused",
        "Admission does not bind this invocation",
    )
    exact(admission["registries"], ("native", "controls"), "Admission registries")
    require(
        all(type(value) is int for value in admission["limits"].values()),
        "admission_refused",
        "Admission resource types",
    )
    require(
        digest(read_file(root, "registry-native.json")) == admission["registries"]["native"]
        and digest(read_file(root, "registry-controls.json")) == admission["registries"]["controls"]
        and digest(read_file(root, "config.json")) == admission["config_sha256"]
        and strict_json(read_file(root, "config.json")) == CONFIG
        and digest(worker_path().read_bytes()) == admission["worker_sha256"]
        and digest(Path(__file__).read_bytes()) == admission["supervisor_sha256"],
        "admission_refused",
        "Admitted source/config changed",
    )
    require(
        select_admission(
            read_file(root, "registry-native.json"), read_file(root, "registry-controls.json"), ctx
        )
        == admission["registry_proof"],
        "admission_refused",
        "Registry proof changed",
    )
    require(
        set(item.name for item in root.iterdir())
        == {
            "request.json",
            "registry-native.json",
            "registry-controls.json",
            "config.json",
            "admission.json",
        },
        "admission_refused",
        "Admission root already contains execution output",
    )
    inventory(root)
    require(
        sys.platform == "linux" and Path(python).is_absolute(),
        "admission_refused",
        "Linux absolute interpreter required",
    )
    write_once(
        root,
        "launch.json",
        {
            "admission_id": ADMISSION_ID,
            **ctx,
            "admission_sha256": digest(admission_raw),
            "launch_intent": True,
            "actual_process_started": "UNKNOWN",
            "reserved_cases": ["C01", "C02"],
        },
    )
    process, failure, code, verdict, result_hash = None, None, None, "UNKNOWN", None
    old_handlers = {}
    termination = {"kill_attempted": False, "process_reaped": False, "group_absent": None}
    spawn_returned = False
    collected_progress, collected_rows, collection_complete = [], [], False

    def interrupted(signum, _frame):
        raise DeadlineExpired() if signum == signal.SIGALRM else Interrupted(signum)

    try:
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
            old_handlers[signum] = signal.getsignal(signum)
            signal.signal(signum, interrupted)
        remaining = 60 - (time.monotonic() - started)
        require(remaining > 0, "native_timeout", "Original native window exhausted before launch")
        signal.setitimer(signal.ITIMER_REAL, remaining)
        with (root / "stdout.txt").open("xb") as stdout, (root / "stderr.txt").open("xb") as stderr:
            process = subprocess.Popen(
                [
                    str(python),
                    "-I",
                    "-B",
                    str(worker_path()),
                    "--out",
                    str(root),
                    "--source",
                    ctx["source_sha"],
                    "--config-sha256",
                    admission["config_sha256"],
                ],
                cwd=root,
                env=child_environment(),
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                close_fds=True,
                start_new_session=True,
                preexec_fn=child_limits,
            )
            spawn_returned = True
            while process.poll() is None:
                require(
                    time.monotonic() - started < 60,
                    "native_timeout",
                    "Original native window exhausted",
                )
                inventory(root)
                time.sleep(min(0.02, max(0, 60 - (time.monotonic() - started))))
            code = process.wait()
        try:
            raw = read_file(root, "result.json")
            document = strict_json(raw)
        except (OSError, Refusal) as error:
            raise Refusal("incomplete_result", "No complete bounded native result") from error
        verdict = validate_result(
            document,
            ctx["source_sha"],
            admission["config_sha256"],
            expected_pid=process.pid,
            expected_parent=os.getpid(),
        )
        result_hash = digest(raw)
        require(code == (0 if verdict == "PASS" else 1), "invalid_output", "Exit/result mismatch")
        progress = progress_observations(root)
        validate_progress(progress, document)
        collected_progress = [
            {
                "phase": row.get("phase", "UNKNOWN"),
                "case": row.get("case"),
                "counters": row.get("counters"),
            }
            if type(row) is dict
            else {"phase": "UNKNOWN"}
            for row in progress
        ]
        collected_rows = inventory(root)
        require(
            time.monotonic() - started < 60,
            "native_timeout",
            "Output collection exceeded original window",
        )
        collection_complete = True
    except (DeadlineExpired, Interrupted) as error:
        failure = {
            "code": "native_timeout" if isinstance(error, DeadlineExpired) else "interrupted",
            "message": "Original native window ended"
            if isinstance(error, DeadlineExpired)
            else "Supervisor received signal " + str(error.signum),
        }
        verdict = "UNKNOWN"
    except BaseException as error:
        failure = {
            "code": getattr(error, "code", "native_incomplete"),
            "message": safe_message(error),
        }
        verdict = (
            "UNKNOWN"
            if process is None
            or code is None
            or code < 0
            or getattr(error, "code", None) in ("incomplete_result", "native_timeout")
            else "FAIL"
        )
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        for signum in (signal.SIGTERM, signal.SIGINT):
            if signum in old_handlers:
                signal.signal(signum, signal.SIG_IGN)
        termination = terminate_group(process)
        for signum, handler in old_handlers.items():
            signal.signal(signum, handler)
    if code is None:
        code = termination.get("exit_code")
    if (
        not termination["process_reaped"]
        or not termination["group_absent"]
        or not collection_complete
    ):
        verdict = "UNKNOWN" if verdict != "FAIL" or code is None or code < 0 else "FAIL"
    summary = {
        "kind": "r1_spot_feasibility_summary_v1",
        "schema_version": 1,
        "admission_id": ADMISSION_ID,
        **ctx,
        "source_eligibility": "NO_GO_SOURCE_LICENSE",
        "live_capture": "NOT_PERFORMED",
        "real_episode_fit": "NOT_EVALUATED",
        "synthetic_probe": verdict,
        "product_spot_profile_ready": False,
        "overall": "NO_GO_REAL_SOURCE",
        "process_spawn_returned": spawn_returned,
        "native_call_started_from_intent": False,
        "process_exit": code,
        "termination": termination,
        "failure": failure,
        "limits": LIMITS,
        "result_sha256": result_hash,
        "result_validated": result_hash is not None,
        "progress": collected_progress,
        "output_collection_completed_within_window": collection_complete,
        "native_run_returns_validated": document["counters"]["run_returns"]
        if result_hash is not None
        else None,
        "elapsed_ns": int((time.monotonic() - started) * 1_000_000_000),
    }
    summary_raw = canonical(summary)
    rows = [
        *collected_rows,
        {"name": "summary.json", "bytes": len(summary_raw), "sha256": digest(summary_raw)},
    ]
    inventory_document = {
        "files": rows,
        "bytes": sum(r["bytes"] for r in rows),
        "complete_runtime_collection": collection_complete,
        "uncollected_originals_preserved": not collection_complete,
    }
    inventory_raw = canonical(inventory_document)
    require(
        sum(r["bytes"] for r in rows) + len(inventory_raw) <= LIMITS["managed_bytes"],
        "output_limit",
        "Final managed output exceeds 16 MiB",
    )
    write_once(root, "summary.json", summary)
    write_once(root, "inventory.json", inventory_document)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--admit", type=Path)
    mode.add_argument("--run", type=Path)
    parser.add_argument("--python", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.admit is not None:
            require(args.python is None, "admission_refused", "Admission takes no interpreter")
            value = admit(args.admit)
            result = {
                "status": "ADMITTED",
                "admission_id": value["admission_id"],
                "source_sha": value["source_sha"],
                "reserved_cases": value["reserved_cases"],
            }
        else:
            require(
                args.python is not None, "admission_refused", "Run requires an absolute interpreter"
            )
            result = run_probe(args.run, args.python)
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))
        return 0 if args.admit is not None or result["synthetic_probe"] == "PASS" else 1
    except Exception as error:
        print(
            json.dumps(
                {
                    "error": {
                        "code": getattr(error, "code", "diagnostic_refused"),
                        "message": safe_message(error),
                    }
                }
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
