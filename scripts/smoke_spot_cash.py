#!/usr/bin/env python3
"""Check four original synthetic requests against an installed isolated CLI."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

CONTRACT_SHA256 = "9d535562ec0e36c295359cec87c9da179489599f98b732d315a5a6139329dcbe"
MAX_RESULT_BYTES = 128 * 1024
SHARED_SECONDS = 60


def require(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save(path: Path, raw: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(raw)


def cases(fixture: dict[str, Any]) -> dict[str, dict[str, Any]]:
    sell = copy.deepcopy(fixture)
    sell["initial_balances"] = {"btc_units": "1000000", "usdt_units": "0"}
    sell["order"].update(order_id="original-sell-order-1", side="SELL")
    sell["policy"]["maker_rate"] = {"numerator": "1", "denominator": "100"}
    sell["actions"] = [
        {"kind": "reserve"},
        {
            "kind": "fill",
            "execution_id": "original-sell-fill-1",
            "price": {"numerator": "100", "denominator": "1"},
            "base_quantity_units": "1000000",
            "liquidity": "taker",
        },
        {"kind": "eof"},
    ]
    unknown = copy.deepcopy(fixture)
    unknown["policy"]["min_notional_quote_units"] = None
    half = copy.deepcopy(fixture)
    half["initial_balances"] = {"btc_units": "0", "usdt_units": "5000"}
    half["order"].update(
        order_id="original-half-atom-order",
        limit_price={"numerator": "1", "denominator": "2"},
        base_quantity_units="10000",
    )
    half["policy"]["maker_rate"] = {"numerator": "0", "denominator": "1"}
    half["policy"]["taker_rate"] = {"numerator": "0", "denominator": "1"}
    half["actions"] = [
        {"kind": "reserve"},
        {
            "kind": "fill",
            "execution_id": "original-half-atom-fill",
            "price": {"numerator": "1", "denominator": "2"},
            "base_quantity_units": "1",
            "liquidity": "maker",
        },
        {"kind": "eof"},
    ]
    return {"buy": copy.deepcopy(fixture), "sell": sell, "unknown": unknown, "half": half}


def check_state(state: dict[str, Any], initial: dict[str, str]) -> None:
    for asset, initial_key in (("BTC", "btc_units"), ("USDT", "usdt_units")):
        balance = state["balances"][asset]
        flows = state["asset_flows"][asset]
        numbers = [int(value) for value in [*balance.values(), *flows.values()]]
        require(all(0 <= value < 2**256 for value in numbers), "Invalid unit range")
        require(
            int(balance["free_units"]) + int(balance["locked_units"])
            == int(balance["total_units"]),
            "Free/locked conservation failed",
        )
        require(
            int(initial[initial_key])
            + int(flows["credits_units"])
            - int(flows["debits_units"])
            - int(flows["fees_units"])
            == int(balance["total_units"]),
            "Gross per-asset flow conservation failed",
        )


def verify(name: str, request: dict[str, Any], raw: bytes, row: dict[str, Any]) -> None:
    require(row["format_id"] == "tickwitness.synthetic-spot-cash-receipt.v1", "Wrong format")
    require(type(row["schema_version"]) is int and row["schema_version"] == 1, "Wrong version")
    require(row["contract_sha256"] == CONTRACT_SHA256, "Wrong installed contract")
    require(
        row["product_spot_contract_sha256"] == request["product_spot_contract_sha256"],
        "Parent profile identity changed",
    )
    require(row["request_sha256"] == digest(raw), "Request bytes were not bound")
    require(row["source_role"] == "original_synthetic", "Wrong source declaration")
    require(row["gates"]["M1"] == "DISABLED", "M1 gate changed")
    require(row["gates"]["research"] == "NOT_ADMITTED", "Research gate changed")
    require(row["gates"]["native_roundtrip"] == "NOT_PERFORMED", "Native gate changed")
    require(row["gates"]["original_budget_reset"] is False, "Budget gate changed")
    counts = row["counts"]
    require(counts["actions_declared"] == len(request["actions"]), "Wrong action count")
    require(
        counts["actions_declared"] == counts["events_examined"] + counts["unexamined"],
        "Examined/tail accounting failed",
    )
    require(
        counts["events_accepted"]
        == counts["events_applied"] + counts["events_noop"] + counts["events_boundary"],
        "Accepted action accounting failed",
    )
    for state in [row["initial_state"], row["last_committed_state"]]:
        check_state(state, request["initial_balances"])
    for event in row["events"]:
        check_state(event["before"], request["initial_balances"])
        check_state(event["after"], request["initial_balances"])
    state = row["last_committed_state"]
    if name == "buy":
        require(row["completion"] == "COMPLETE", "BUY was incomplete")
        require(row["decision"] == "CONSISTENT", "BUY did not conserve")
        require(state["balances"]["BTC"]["total_units"] == "500000", "Wrong bought BTC")
        require(state["balances"]["USDT"]["total_units"] == "51252500", "Wrong BUY cash")
        require(state["balances"]["USDT"]["locked_units"] == "0", "Cancel kept lock")
        require(state["order_status"] == "CANCELLED", "Wrong BUY terminal state")
        require(state["remaining_base_quantity_units"] == "500000", "Cancel erased tail")
        require(row["events"][1]["gross_quote_units"] == "49500000", "Wrong gross")
        require(row["events"][1]["fee_quote_units"] == "247500", "Wrong maker fee")
        require(row["events"][1]["release_quote_units"] == "752500", "Wrong excess release")
        require(
            row["events"][1]["after"]["balances"]["USDT"]["locked_units"] == "50500000",
            "Wrong remaining maximum-fee reserve",
        )
        require(row["counts"]["events_noop"] == 2, "Duplicates were not no-ops")
        for ordinal in (2, 4):
            event = row["events"][ordinal]
            require(event["outcome"] == "NOOP", "Duplicate changed semantics")
            require(event["before"] == event["after"], "Duplicate changed state")
    elif name == "sell":
        require(row["completion"] == "COMPLETE", "SELL was incomplete")
        require(row["decision"] == "CONSISTENT", "SELL did not conserve")
        require(state["balances"]["BTC"]["total_units"] == "0", "Wrong sold BTC")
        require(state["balances"]["USDT"]["total_units"] == "99000000", "Wrong SELL net")
        require(state["asset_flows"]["USDT"]["credits_units"] == "100000000", "Lost gross")
        require(state["asset_flows"]["USDT"]["fees_units"] == "1000000", "Lost SELL fee")
        require(state["order_status"] == "FILLED", "Wrong SELL terminal state")
    else:
        expected = "NOT_EVALUABLE" if name == "unknown" else "REFUSED"
        code = "MIN_NOTIONAL_UNKNOWN" if name == "unknown" else "NON_INTEGRAL_GROSS"
        require(row["completion"] == "STOPPED_PREFIX", "Failure claimed COMPLETE")
        require(row["decision"] == expected, "Wrong financial decision")
        require(row["failure"]["code"] == code, "Wrong financial failure")
        require(row["counts"]["unexamined"] > 0, "Missing unexamined EOF")
        require(state["eof_seen"] is False, "Unexamined EOF was applied")
        event = row["events"][-1]
        require(event["before"] == event["after"] == state, "Failure mutated state")
        if name == "half":
            require(state["balances"]["USDT"]["locked_units"] == "5000", "Lost live lock")
            require(state["remaining_base_quantity_units"] == "10000", "Changed failed fill")


def main() -> None:
    started = time.monotonic()
    deadline = started + SHARED_SECONDS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    arguments = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    work = arguments.work_dir.absolute()
    require(not work.resolve().is_relative_to(source), "Smoke cwd must be outside source")
    require(not work.exists(), "Smoke output must be fresh; no implicit retry")
    work.mkdir(parents=True)
    inputs, outputs = work / "inputs", work / "outputs"
    inputs.mkdir()
    outputs.mkdir()
    profile = (source / "research/contracts/synthetic-spot-cash-lifecycle-v1.json").read_bytes()
    require(digest(profile) == CONTRACT_SHA256, "Frozen source profile changed")
    frozen = json.loads(profile)
    fixture = json.loads((source / "examples/spot-cash.synthetic.json").read_bytes())
    require(fixture["contract_sha256"] == CONTRACT_SHA256, "Fixture pin differs")
    interpreter = str(arguments.python.absolute())  # Preserve the venv executable symlink.
    environment = dict(os.environ)
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE"):
        environment.pop(key, None)
    evidence: dict[str, Any] = {
        "format_id": "tickwitness.spot-cash-installed-smoke.v1",
        "contract_sha256": CONTRACT_SHA256,
        "shared_seconds": SHARED_SECONDS,
        "python": interpreter,
        "cwd": str(work),
        "isolated_module_invocation": True,
        "project_imports_in_parent": False,
        "child_calls": 0,
        "attempts": [],
        "cases": [],
        "complete": False,
    }
    active_case = None
    try:
        for name, request in cases(fixture).items():
            active_case = name
            raw = canonical(request) + b"\n"
            filename = name + ".input.json"
            save(inputs / filename, raw)
            remaining = deadline - time.monotonic()
            require(remaining > 0, "Original shared smoke deadline exhausted")
            before = set(work.rglob("*"))
            evidence["child_calls"] += 1
            try:
                result = subprocess.run(
                    [
                        interpreter,
                        "-I",
                        "-B",
                        "-m",
                        "tickwitness",
                        "inspect-spot-cash",
                        filename,
                        "--input-root",
                        str(inputs),
                    ],
                    cwd=work,
                    env=environment,
                    capture_output=True,
                    check=False,
                    timeout=remaining,
                )
            except subprocess.TimeoutExpired as error:
                stdout, stderr = error.stdout or b"", error.stderr or b""
                save(outputs / (name + ".stdout.bin"), stdout)
                save(outputs / (name + ".stderr.bin"), stderr)
                evidence["attempts"].append(
                    {
                        "case": name,
                        "status": "TIMEOUT_PARTIAL_BYTES_NOT_VERIFIED",
                        "returncode": None,
                        "input_sha256": digest(raw),
                        "stdout_bytes": len(stdout),
                        "stdout_sha256": digest(stdout),
                        "stderr_bytes": len(stderr),
                        "stderr_sha256": digest(stderr),
                    }
                )
                raise RuntimeError("Installed cash CLI exhausted the shared deadline") from None
            save(outputs / (name + ".stdout.json"), result.stdout)
            save(outputs / (name + ".stderr.bin"), result.stderr)
            evidence["attempts"].append(
                {
                    "case": name,
                    "status": "RETURNED_BYTES_RECEIVER_CHECKS_PENDING",
                    "returncode": result.returncode,
                    "input_sha256": digest(raw),
                    "stdout_bytes": len(result.stdout),
                    "stdout_sha256": digest(result.stdout),
                    "stderr_bytes": len(result.stderr),
                    "stderr_sha256": digest(result.stderr),
                }
            )
            expected_names = before | {
                outputs / (name + ".stdout.json"),
                outputs / (name + ".stderr.bin"),
            }
            require(set(work.rglob("*")) == expected_names, "CLI created store or other files")
            require(time.monotonic() <= deadline, "Original shared smoke deadline exhausted")
            require(result.returncode == 0, "Installed cash CLI returned an error")
            require(not result.stderr, "Successful cash CLI wrote stderr")
            require(0 < len(result.stdout) <= MAX_RESULT_BYTES, "CLI result size exceeded")
            require(not result.stdout.endswith(b"\n"), "CLI appended a newline")
            row = json.loads(result.stdout)
            require(canonical(row) == result.stdout, "CLI result was not canonical")
            require(set(row) == set(frozen["receipt"]["closed_fields"]), "Receipt drift")
            require(row["gates"] == frozen["receipt"]["gates"], "Qualification gates drifted")
            require((inputs / filename).read_bytes() == raw, "CLI changed its input")
            verify(name, request, raw, row)
            evidence["attempts"][-1]["status"] = "CHECKED"
            evidence["cases"].append(
                {
                    "case": name,
                    "input_file": "inputs/" + filename,
                    "input_bytes": len(raw),
                    "input_sha256": digest(raw),
                    "stdout_file": "outputs/" + name + ".stdout.json",
                    "stdout_bytes": len(result.stdout),
                    "stdout_sha256": digest(result.stdout),
                    "stderr_bytes": len(result.stderr),
                    "stderr_sha256": digest(result.stderr),
                    "completion": row["completion"],
                    "decision": row["decision"],
                    "independent_checks_passed": True,
                }
            )
        require(time.monotonic() <= deadline, "Original shared smoke deadline exhausted")
        evidence["complete"] = True
    except Exception as error:
        evidence["failure"] = {
            "case": active_case,
            "type": type(error).__name__,
            "code": (
                str(error) if isinstance(error, AssertionError | RuntimeError) else "LOCAL_ERROR"
            ),
            "raw_child_output_in_diagnostic": False,
        }
        raise
    finally:
        evidence["elapsed_milliseconds"] = int((time.monotonic() - started) * 1000)
        save(work / "return.json", canonical(evidence) + b"\n")
    print(json.dumps(evidence, sort_keys=True))


if __name__ == "__main__":
    main()
