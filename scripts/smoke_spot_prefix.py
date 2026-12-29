#!/usr/bin/env python3
"""Four installed CLI calls with literal state oracles in one shared 60s budget.

This is a smoke oracle, not an independent state-result verifier. The parent
process imports no TickWitness module and never asks a reducer for expectations.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

CONTRACT_SHA256 = "4611ef6a8090dee8dc82bbf6d554b7aee55a1b5961863808d49b49515c027045"
MAPPING_CONTRACT_SHA256 = "3dc298dd5601d47bee21f48b2eb21e0a6d0240d0a44b34b23e8b00b1a36aeb31"
PRODUCT_SPOT_CONTRACT_SHA256 = "00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61"
SHARED_SECONDS = 60
MAX_RESULT_BYTES = 1048576
BOOTSTRAP = """import json, pathlib, sys
import tickwitness
import tickwitness.cli
sidecar = pathlib.Path(sys.argv[1])
with sidecar.open('x', encoding='utf-8') as stream:
    stream.write(json.dumps({'package_file':str(pathlib.Path(tickwitness.__file__).resolve()),'cli_file':str(pathlib.Path(tickwitness.cli.__file__).resolve()),'python':sys.executable},sort_keys=True,separators=(',',':')))
sys.argv = [sys.argv[0], *sys.argv[2:]]
raise SystemExit(tickwitness.cli.main())
"""


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)


def exact(value, expected):
    """Equality also checks scalar types, so True cannot masquerade as integer1."""
    if type(value) is not type(expected):
        return False
    if isinstance(expected, dict):
        return value.keys() == expected.keys() and all(
            exact(value[k], v) for k, v in expected.items()
        )
    if isinstance(expected, list):
        return len(value) == len(expected) and all(
            exact(a, b) for a, b in zip(value, expected, strict=True)
        )
    return value == expected


def encode_lines(rows):
    return b"".join(canonical(row) + b"\n" for row in rows).decode()


def cases(fixture):
    invalidated = copy.deepcopy(fixture)
    events = [json.loads(line) for line in invalidated["source_events_jsonl"].splitlines()]
    events[2]["native_id"] = "1"  # An existing ID, not a dedup instruction.
    invalidated["source_events_jsonl"] = encode_lines(events)
    controlled = copy.deepcopy(fixture)
    parents = [json.loads(line) for line in controlled["parent_dispositions_jsonl"].splitlines()]
    parents[0]["uninterpreted_fields"] = ["original_opaque"]
    controlled["parent_dispositions_jsonl"] = encode_lines(parents)
    return {
        "positive": (fixture, 6, 600, 0),
        "invalidation": (invalidated, 6, 600, 0),
        "control": (controlled, 6, 600, 0),
        "cutoff": (copy.deepcopy(fixture), 4, 399, 2),
    }


def check_accounting(counts, *, controlled=False, invalidated=False):
    expected = {
        "carriers_selected": 6,
        "carriers_scanned": 6,
        "observations_selected": 7 if controlled else 6,
        "source_events_selected": 7,
        "parent_dispositions_selected": 13,
        "book_batches_selected": 4,
        "book_batches_applied": 0 if controlled else (1 if invalidated else 4),
        "book_batches_soft_invalidated": 1 if invalidated else 0,
        "book_batches_waiting_for_partial": 2 if invalidated else 0,
        "book_batches_suppressed_sticky": 4 if controlled else 0,
        "instrument_observations_selected": 2,
        "instrument_observations_observed": 0 if controlled else 2,
        "instrument_observations_suppressed_sticky": 2 if controlled else 0,
        "nonstate_observations": 0,
        "opaque_controls": 1 if controlled else 0,
        "segment_boundaries": 0,
        "rejected_carriers": 0,
    }
    require(exact(counts, expected), "Literal selected accounting changed")


def verify_receipt(name, request, raw, stdout, profile):
    require(0 < len(stdout) <= MAX_RESULT_BYTES, "Receipt size exceeded")
    row = json.loads(stdout)
    require(canonical(row) == stdout, "Receipt is not canonical no-LF JSON")
    require(set(row) == set(profile["receipt"]["closed_fields"]), "Receipt closed fields changed")
    require(row["format_id"] == "tickwitness.synthetic-spot-prefix-receipt.v1", "Wrong receipt")
    require(type(row["schema_version"]) is int and row["schema_version"] == 1, "Wrong version")
    for field, expected in (
        ("contract_sha256", CONTRACT_SHA256),
        ("mapping_contract_sha256", MAPPING_CONTRACT_SHA256),
        ("product_spot_contract_sha256", PRODUCT_SPOT_CONTRACT_SHA256),
        ("source_role", "ORIGINAL_SYNTHETIC"),
        ("case_id", request["case_id"]),
    ):
        require(row[field] == expected, "Receipt identity changed")
    fingerprints = row["input_fingerprints"]
    require(
        set(fingerprints) == {"request", "observations", "crosswalk", "manifest"},
        "Input refs changed",
    )
    require(
        exact(fingerprints["request"], {"bytes": len(raw), "sha256": digest(raw)}),
        "Request bytes not bound",
    )
    for value in fingerprints.values():
        require(set(value) == {"bytes", "sha256"}, "Input ref shape changed")
        require(type(value["bytes"]) is int and value["bytes"] >= 0, "Invalid input size")
        require(
            len(value["sha256"]) == 64 and all(c in "0123456789abcdef" for c in value["sha256"]),
            "Invalid input SHA",
        )
    core = row["core"]
    require(set(core) == set(profile["core"]["closed_fields"]), "Core closed fields changed")
    require(core["format_id"] == "tickwitness.synthetic-spot-prefix-projection.v1", "Wrong core")
    require(
        type(core["schema_version"]) is int and core["schema_version"] == 1, "Wrong core version"
    )
    for field in (
        "contract_sha256",
        "mapping_contract_sha256",
        "product_spot_contract_sha256",
        "source_role",
        "case_id",
    ):
        require(core[field] == row[field], "Core identity changed")
    require(exact(core["gates"], profile["gates"]), "Qualification gates changed")
    unsigned = copy.deepcopy(core)
    projection_id = unsigned.pop("projection_id")
    require(
        projection_id
        == digest(b"tickwitness.synthetic-spot-prefix-projection-id.v1\n" + canonical(unsigned)),
        "Projection ID is not exact canonical bytes",
    )
    value = core["projection"]
    require(
        set(value) == set(profile["core"]["projection_closed_fields"]), "Projection fields changed"
    )
    require(value["completion"] == "COMPLETE_BOUNDED_EVALUATION", "Wrong completion")
    require(
        exact(
            value["cutoff"],
            {
                "basis": "DECLARED_CARRIER_PREFIX_AND_VENDOR_RECEIVE_UTC_PROXY",
                "carrier_prefix": 6,
                "last_carrier_ordinal": 5,
                "utc_ceiling_ns": "600",
            },
        ),
        "Cutoff changed",
    )
    require(len(value["transition_audit"]) == 6, "Missing whole-carrier transitions")
    require(
        [item["carrier_ordinal"] for item in value["transition_audit"]] == list(range(6)),
        "Transition order changed",
    )
    check_accounting(
        value["accounting"], controlled=name == "control", invalidated=name == "invalidation"
    )
    if name == "positive":
        require(
            value["decision"] == "MODEL_AVAILABLE" and value["book_status"] == "READY",
            "Positive model unavailable",
        )
        levels = value["book"]["levels"]
        expected = [
            (
                "1",
                "Buy",
                {"numerator": "99", "denominator": "1"},
                {"numerator": "3", "denominator": "20000"},
            ),
            (
                "3",
                "Buy",
                {"numerator": "98", "denominator": "1"},
                {"numerator": "1", "denominator": "10000"},
            ),
        ]
        require(
            [(v["level_id"], v["side"], v["price"], v["quantity_btc"]) for v in levels] == expected,
            "Literal final levels changed",
        )
        require(
            [v["last_payload_row_index"] for v in levels] == [0, 0],
            "Last-write row lineage changed",
        )
        require(
            levels[0]["last_observation_id"] != levels[1]["last_observation_id"],
            "Distinct writes collapsed",
        )
        require(
            all(
                v["last_observation_id"] != value["book"]["snapshot_observation_id"] for v in levels
            ),
            "Last-write lineage reused snapshot",
        )
        require(
            value["findings"] == {"total": 0, "items": [], "truncated": False},
            "Positive model has findings",
        )
        require(
            [v["book_effect"] for v in value["transition_audit"]]
            == [
                "APPLIED_PARTIAL",
                "APPLIED_INSERT",
                "APPLIED_UPDATE",
                "APPLIED_DELETE",
                "NONE",
                "NONE",
            ],
            "Literal transition effects changed",
        )
    elif name == "invalidation":
        require(
            value["decision"] == "NOT_EVALUABLE" and value["book_status"] == "INVALIDATED",
            "Invalid batch claimed availability",
        )
        require(value["book"] is None, "Invalid batch leaked a partial book")
        require(
            [v["book_effect"] for v in value["transition_audit"]]
            == [
                "APPLIED_PARTIAL",
                "SOFT_INVALIDATED",
                "BOOTSTRAP_REQUIRED",
                "BOOTSTRAP_REQUIRED",
                "NONE",
                "NONE",
            ],
            "Soft invalidation/waiting changed",
        )
        require(
            [v["code"] for v in value["findings"]["items"]]
            == ["INSERT_EXISTING_LEVEL", "BOOTSTRAP_REQUIRED", "BOOTSTRAP_REQUIRED"],
            "Wrong soft failure reasons",
        )
    else:
        require(
            value["decision"] == "NOT_EVALUABLE" and value["book_status"] == "UNKNOWN",
            "Opaque carrier claimed availability",
        )
        require(
            value["book"]
            is value["last_instrument_observation"]
            is value["observed_tombstone"]
            is None,
            "Sticky carrier leaked state",
        )
        require(
            all(v["book_effect"] == "SUPPRESSED_STICKY" for v in value["transition_audit"][:4]),
            "Same-carrier partial was not suppressed",
        )
        require(
            any(v["code"] == "OPAQUE_SOURCE_CONTROL" for v in value["findings"]["items"]),
            "Opaque cause disappeared",
        )
    if name != "control":
        instrument = value["last_instrument_observation"]
        require(value["observed_tombstone"] is True, "Final instrument delete lost tombstone")
        require(instrument["kind"] == "instrument_rule", "Wrong observed record kind")
        require(
            instrument["payload"]["source_action"] == "delete"
            and instrument["payload"]["rules"] == [],
            "Inherited delete observation changed",
        )
        require(instrument["payload"]["asof_qualification"] == "UNKNOWN", "Rule asof was invented")
        require(instrument["clocks"]["receive_utc_ns"] == "600", "Rule receive changed")
    return row


def main():
    started = time.monotonic()
    deadline = started + SHARED_SECONDS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    arguments = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    work = arguments.work_dir.absolute()
    require(not work.resolve().is_relative_to(source), "Smoke cwd must be outside source")
    require(not work.exists(), "Fresh smoke directory required; no implicit retry")
    work.mkdir(parents=True)
    for name in ("inputs", "outputs", "package-paths"):
        (work / name).mkdir()
    bootstrap_raw = BOOTSTRAP.encode()
    save(work / "bootstrap.py", bootstrap_raw)
    profile_raw = (source / "research/contracts/synthetic-spot-prefix-query-v1.json").read_bytes()
    require(digest(profile_raw) == CONTRACT_SHA256, "Frozen source profile changed")
    profile = json.loads(profile_raw)
    fixture = json.loads((source / "examples/spot-prefix-query.synthetic.json").read_bytes())
    interpreter = str(arguments.python.absolute())  # Preserve the installed venv symlink.
    environment = dict(os.environ)
    for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE"):
        environment.pop(name, None)
    report = {
        "format_id": "tickwitness.spot-prefix-installed-smoke.v1",
        "contract_sha256": CONTRACT_SHA256,
        "python": interpreter,
        "cwd": str(work),
        "shared_seconds": SHARED_SECONDS,
        "child_calls": 0,
        "bootstrap_sha256": digest(bootstrap_raw),
        "project_imports_in_parent": False,
        "independent_state_verifier": False,
        "oracle": "LITERAL_STATE_AND_CUTOFF_EXPECTATIONS",
        "attempts": [],
        "cases": [],
        "complete": False,
    }
    active_case = None
    try:
        for name, (request, prefix, ceiling, expected_returncode) in cases(fixture).items():
            active_case = name
            raw = canonical(request) + b"\n"
            filename = name + ".json"
            save(work / "inputs" / filename, raw)
            package_path = work / "package-paths" / filename
            before = set(work.rglob("*"))
            remaining = deadline - time.monotonic()
            require(
                remaining > 0 and report["child_calls"] < 4,
                "Original shared child budget exhausted",
            )
            report["child_calls"] += 1
            child_started = time.monotonic()
            try:
                result = subprocess.run(
                    [
                        interpreter,
                        "-I",
                        "-B",
                        "-c",
                        BOOTSTRAP,
                        str(package_path),
                        "query-synthetic-spot",
                        filename,
                        "--input-root",
                        str(work / "inputs"),
                        "--carrier-prefix",
                        str(prefix),
                        "--utc-ceiling-ns",
                        str(ceiling),
                    ],
                    cwd=work,
                    env=environment,
                    capture_output=True,
                    check=False,
                    timeout=remaining,
                )
            except subprocess.TimeoutExpired as error:
                stdout, stderr = error.stdout or b"", error.stderr or b""
                save(work / "outputs" / (name + ".stdout"), stdout)
                save(work / "outputs" / (name + ".stderr"), stderr)
                report["attempts"].append(
                    {
                        "case": name,
                        "carrier_prefix": prefix,
                        "utc_ceiling_ns": str(ceiling),
                        "input_file": "inputs/" + filename,
                        "input_bytes": len(raw),
                        "input_sha256": digest(raw),
                        "elapsed_milliseconds": int((time.monotonic() - child_started) * 1000),
                        "returncode": None,
                        "status": "TIMEOUT_PARTIAL_BYTES_NOT_VERIFIED",
                        "stdout_bytes": len(stdout),
                        "stdout_sha256": digest(stdout),
                        "stderr_bytes": len(stderr),
                        "stderr_sha256": digest(stderr),
                    }
                )
                raise RuntimeError(
                    "Installed prefix CLI exhausted original shared deadline"
                ) from None
            elapsed = int((time.monotonic() - child_started) * 1000)
            save(work / "outputs" / (name + ".stdout"), result.stdout)
            save(work / "outputs" / (name + ".stderr"), result.stderr)
            attempt = {
                "case": name,
                "carrier_prefix": prefix,
                "utc_ceiling_ns": str(ceiling),
                "input_file": "inputs/" + filename,
                "input_bytes": len(raw),
                "input_sha256": digest(raw),
                "returncode": result.returncode,
                "status": "RETURNED_BYTES_CHECKS_PENDING",
                "elapsed_milliseconds": elapsed,
                "stdout_bytes": len(result.stdout),
                "stdout_sha256": digest(result.stdout),
                "stderr_bytes": len(result.stderr),
                "stderr_sha256": digest(result.stderr),
            }
            report["attempts"].append(attempt)
            require(time.monotonic() <= deadline, "Original shared deadline exhausted")
            require(
                result.returncode == expected_returncode, "Installed CLI returned unexpected status"
            )
            expected_files = before | {
                package_path,
                work / "outputs" / (name + ".stdout"),
                work / "outputs" / (name + ".stderr"),
            }
            require(
                set(work.rglob("*")) == expected_files,
                "CLI created an unexpected store or other file",
            )
            package_raw = package_path.read_bytes()
            package = json.loads(package_raw)
            require(set(package) == {"package_file", "cli_file", "python"}, "Package sidecar drift")
            for key in ("package_file", "cli_file"):
                path = Path(package[key])
                require(
                    path.is_file() and not path.resolve().is_relative_to(source),
                    "CLI imported checkout instead of installed wheel",
                )
            require((work / "inputs" / filename).read_bytes() == raw, "CLI modified original input")
            decision = None
            if expected_returncode == 0:
                require(not result.stderr, "Successful CLI emitted stderr")
                row = verify_receipt(name, request, raw, result.stdout, profile)
                decision = row["core"]["projection"]["decision"]
            else:
                require(
                    not result.stdout and 0 < len(result.stderr) <= 2048,
                    "Refusal leaked partial stdout or excessive stderr",
                )
                error = json.loads(result.stderr)
                require(
                    set(error) == {"error"} and set(error["error"]) == {"code", "message"},
                    "Wrong refusal shape",
                )
                require(
                    error["error"]["code"] == "invalid_spot_prefix_query",
                    "Wrong CLI refusal envelope",
                )
                require(
                    error["error"]["message"] == "CUTOFF_CONFLICT at /utc_ceiling_ns",
                    "Wrong cutoff refusal",
                )
            attempt["status"] = "CHECKED_LITERAL_ORACLE"
            report["cases"].append(
                {
                    "case": name,
                    "carrier_prefix": prefix,
                    "utc_ceiling_ns": str(ceiling),
                    "input_file": "inputs/" + filename,
                    "input_bytes": len(raw),
                    "input_sha256": digest(raw),
                    "stdout_file": "outputs/" + name + ".stdout",
                    "stderr_file": "outputs/" + name + ".stderr",
                    "package_path_file": "package-paths/" + filename,
                    "package_path_sha256": digest(package_raw),
                    "package_file": package["package_file"],
                    "cli_file": package["cli_file"],
                    "decision": decision,
                    "literal_checks_passed": True,
                }
            )
        require(time.monotonic() <= deadline, "Original shared deadline exhausted")
        report["complete"] = True
    except Exception as error:
        report["failure"] = {
            "case": active_case,
            "type": type(error).__name__,
            "code": str(error)
            if isinstance(error, AssertionError | RuntimeError)
            else "LOCAL_ERROR",
            "raw_child_output_in_diagnostic": False,
        }
        raise
    finally:
        report["elapsed_milliseconds"] = int((time.monotonic() - started) * 1000)
        save(work / "return.json", canonical(report) + b"\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
