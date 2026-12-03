#!/usr/bin/env python3
"""Remote Docker control fixtures; never claim a dynamic execution-agent campaign."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shlex
import signal
import sys
import threading
from pathlib import Path

CONTROLLER = Path(__file__).resolve().with_name("agent_blind_reproduction.py")
SPEC = importlib.util.spec_from_file_location("tickwitness_agent_blind_controller", CONTROLLER)
if SPEC is None or SPEC.loader is None:
    raise ImportError("Cannot load the trusted sibling blind controller")
blind = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = blind
SPEC.loader.exec_module(blind)

ARCHIVE_SHA256 = "0d70d81486c4286c0dbe60d2858ee6afcdd8a05d9f54c9c511b9101d7ef80f8f"
WHEEL_SHA256 = "b2da2e18d425cca869628948d4e2a48cbb63642451ad4d4356e9b5fbb039a6ce"
KIT_ID = "1948ec39d572eb928fbfe73eaafe1f48b9df5523d8e4533754865a26e7b599b9"
SECRET_ENV = "TICKWITNESS_CONTROL_ONLY_SECRET"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def complete(result) -> bool:
    return (
        result.exit_code == 0
        and not result.timed_out
        and result.stdout_complete
        and result.stderr_complete
        and not result.stdout_overflow
        and not result.stderr_overflow
    )


def tmpfs_size(options: str) -> int:
    value = next((part[5:] for part in options.split(",") if part.startswith("size=")), "")
    match = re.fullmatch(r"(\d+)([kmg]?)(?:b)?", value, flags=re.IGNORECASE)
    if match is None:
        raise AssertionError("Docker tmpfs size could not be established")
    return int(match[1]) * {"": 1, "k": 1024, "m": 1024**2, "g": 1024**3}[match[2].lower()]


def assert_isolation(inspected: dict[str, object]) -> None:
    host, config = inspected["HostConfig"], inspected["Config"]
    assert host["ReadonlyRootfs"] is True
    assert host["NetworkMode"] == "none" and host["Privileged"] is False
    assert host["Memory"] == 1024**3 and host["NanoCpus"] == 1_000_000_000
    assert host["PidsLimit"] == 128
    assert {value.upper() for value in host["CapDrop"]} == {"ALL"}
    assert any(value.startswith("no-new-privileges") for value in host["SecurityOpt"])
    assert str(config["User"]).split(":")[0] not in {"", "0", "root"}
    assert not host.get("Binds")
    assert not any(mount["Type"] == "bind" for mount in inspected.get("Mounts", []))
    assert tmpfs_size(host["Tmpfs"]["/work"]) == 512 * 1024**2
    assert tmpfs_size(host["Tmpfs"]["/tmp"]) == 64 * 1024**2


def sandbox_controls(image: str, image_digest: str, output: Path) -> dict[str, object]:
    """A separately named fixture with its own fixed Budget, not extra agent subjects."""
    evidence = blind.Evidence(output)
    budget = blind.Budget(seconds=120)
    runner = blind.ProcessRunner(budget, evidence)
    identifiers = ["control-" + secrets.token_hex(8) for _ in range(2)]
    sessions = [blind.DockerSession(runner, image, image_digest, name) for name in identifiers]
    inspected, destroyed, cleanup_errors = [], [], []
    prior_secret = os.environ.get(SECRET_ENV)
    secret = "synthetic-control-" + secrets.token_hex(32)
    # This grader-only host file is never mounted or copied into a subject.
    oracle = output / "host-only-oracle.txt"
    oracle.write_bytes(b"CONTROL_FIXTURE_ONLY host oracle\n")
    os.environ[SECRET_ENV] = secret
    probes = {}
    try:
        for session in sessions:
            session.create()
            actual = session.inspect()
            try:
                assert isinstance(actual, dict)
                assert_isolation(actual)
            except (AssertionError, KeyError, TypeError) as error:
                raise blind.StopCampaign(
                    "INFRA_UNAVAILABLE", "Cannot establish actual Docker isolation limits"
                ) from error
            assert secret not in json.dumps(actual)
            inspected.append(actual)
        assert inspected[0]["Id"] != inspected[1]["Id"]
        assert inspected[0]["Image"] == inspected[1]["Image"]
        runtime = (
            "import json,os,socket;"
            "print(json.dumps({'uid':os.geteuid(),"
            f"'host_oracle_visible':os.path.exists({str(oracle)!r}),"
            f"'controller_secret_present':{SECRET_ENV!r} in os.environ,"
            "'network_interfaces':[name for _,name in socket.if_nameindex()]}))"
        )
        observed = sessions[0].exec("python -I -c " + shlex.quote(runtime))
        assert complete(observed)
        facts = json.loads(observed.stdout)
        assert facts["uid"] != 0
        assert facts["host_oracle_visible"] is False
        assert facts["controller_secret_present"] is False
        assert set(facts["network_interfaces"]) == {"lo"}
        assert oracle.read_bytes() == b"CONTROL_FIXTURE_ONLY host oracle\n"
        assert complete(sessions[0].exec("printf 'own-session-only' > /work/session-marker"))
        isolation = sessions[1].exec("test ! -e /work/session-marker")
        assert complete(isolation)
        # Use the same runner and admission budget for a real short wait. The
        # timed-out docker exec can leave its child alive until finally destroys
        # the container; actual removal is independently checked below.
        budget.command(identifiers[0])
        timed = runner.run(
            [
                "docker",
                "exec",
                "--workdir",
                "/work",
                str(inspected[0]["Id"]),
                "python",
                "-I",
                "-c",
                "import os,time;os.write(1,b'prefix-before-container-timeout');time.sleep(60)",
            ],
            timeout=5,
        )
        assert timed.timed_out and not timed.stdout_complete
        assert timed.stdout == b"prefix-before-container-timeout"
        probes = {
            "runtime": facts,
            "separate_writable_workspaces": True,
            "actual_timeout": True,
            "timeout_trace_complete": False,
        }
    finally:
        try:
            for session in reversed(sessions):
                try:
                    session.destroy()
                except (blind.StopCampaign, OSError, RuntimeError) as error:
                    cleanup_errors.append({"type": type(error).__name__, "message": str(error)})
            for actual in inspected:
                try:
                    missing = runner.run(
                        ["docker", "inspect", str(actual["Id"])], timeout=15, cleanup=True
                    )
                    assert missing.exit_code == 1 and not missing.timed_out
                    assert missing.stdout_complete and missing.stderr_complete
                    assert not missing.stdout_overflow and not missing.stderr_overflow
                    assert json.loads(missing.stdout) == []
                    assert b"No such" in missing.stderr
                    destroyed.append(
                        {"container_id": actual["Id"], "actual_inspect_exit": missing.exit_code}
                    )
                except (blind.StopCampaign, AssertionError, OSError, RuntimeError) as error:
                    cleanup_errors.append({"type": type(error).__name__, "message": str(error)})
            evidence.save("cleanup-control.json", canonical({"errors": cleanup_errors}))
        finally:
            if prior_secret is None:
                os.environ.pop(SECRET_ENV, None)
            else:
                os.environ[SECRET_ENV] = prior_secret
    if cleanup_errors:
        raise blind.StopCampaign(
            "INCOMPLETE", "Docker cleanup could not be independently confirmed"
        )
    assert len(inspected) == len(destroyed) == 2
    assert budget.requests == 0 and budget.commands <= 12 and budget.processes <= 64
    for entry in output.rglob("*"):
        if entry.is_file():
            assert secret.encode() not in entry.read_bytes()
    result = {
        "run_kind": "CONTROL_FIXTURE_ONLY",
        "status": "NOT_RUN",
        "control_status": "PASS",
        "dynamic_subject_inference": False,
        "same_host_kernel": True,
        "independent_machines": False,
        "inspect": inspected,
        "probes": probes,
        "destroyed": destroyed,
        "budget": {
            "requests": budget.requests,
            "commands": budget.commands,
            "processes": budget.processes,
            "max_processes": 64,
            "fixture_deadline_seconds": 120,
            "cleanup_deadline_seconds": 180,
            "dynamic_campaign_original_deadline_seconds": 1200,
        },
        "trace_records": runner.records,
        "incomplete_trace_is_expected_timeout_control": True,
    }
    evidence.save("sandbox-control-result.json", canonical(result))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--image", required=True)
    parser.add_argument("--image-digest", required=True)
    args = parser.parse_args(argv)
    output = args.output.absolute()
    # Reserve once before any Docker/process work; never erase prior results.
    output.mkdir(mode=0o700)
    report = {
        "kind": "agent_blind_runner_control_qualification_v1",
        "run_kind": "CONTROL_FIXTURE_ONLY",
        "status": "NOT_RUN",
        "control_status": "FAIL",
        "dynamic_campaign_executed": False,
        "dynamic_subject_inference": False,
        "external_human_attempts_added": 0,
        "external_human_successes_added": 0,
        "m1_enabled": False,
        "phases": {},
        "fixture_deadlines_seconds": {
            "reproduction_controls": 300,
            "sandbox_controls": 120,
            "cleanup_each": 180,
            "dynamic_campaign_original_unchanged": 1200,
        },
        "phase_budget_scope": (
            "Two separately named regression fixtures; each keeps its own frozen limits. "
            "They are not additional subjects, requests or replenished budget "
            "in a dynamic campaign."
        ),
    }
    exit_code = 1
    previous_term = None

    def interrupted(_signal: int, _frame: object) -> None:
        raise blind.StopCampaign("INCOMPLETE", "Control qualifier interrupted; retain and clean up")

    if threading.current_thread() is threading.main_thread():
        previous_term = signal.signal(signal.SIGTERM, interrupted)
    try:
        raw = args.kit.read_bytes()
        assert len(raw) == 415320 and digest(raw) == ARCHIVE_SHA256
        members = blind.safe_archive(raw)
        wheels = {digest(data) for name, data in members.items() if name.endswith(".whl")}
        assert wheels == {WHEEL_SHA256}
        report["original_kit"] = {
            "archive_sha256": ARCHIVE_SHA256,
            "archive_bytes": len(raw),
            "kit_id": KIT_ID,
            "wheel_sha256": WHEEL_SHA256,
        }
        config = {"image": args.image, "image_digest": args.image_digest}
        config_path = output / "control-config.json"
        config_path.write_bytes(canonical(config))
        controls = output / "reproduction-controls"
        status = blind.main(
            [
                "--mode",
                "controls",
                "--kit",
                str(args.kit.absolute()),
                "--output",
                str(controls),
                "--config",
                str(config_path),
                "--seconds",
                "300",
            ]
        )
        observation = json.loads((controls / "observation.json").read_bytes())
        report["phases"]["reproduction_controls"] = observation
        if observation["status"] == "INFRA_UNAVAILABLE":
            raise blind.StopCampaign("INFRA_UNAVAILABLE", "Actual Docker reproduction unavailable")
        assert status == 0 and observation["status"] == "NOT_RUN"
        assert observation["run_kind"] == "CONTROL_FIXTURE_ONLY"
        assert observation["control_status"] == "PASS"
        report["phases"]["sandbox_controls"] = sandbox_controls(
            args.image, args.image_digest, output / "sandbox-controls"
        )
        total = sum(path.stat().st_size for path in output.rglob("*") if path.is_file())
        assert total <= 32 * 1024**2
        report["saved_bytes_before_final_report"] = total
        report["control_status"] = "PASS"
        exit_code = 0
    except blind.StopCampaign as error:
        report["status"] = error.status
        report["error"] = {"type": type(error).__name__, "message": str(error)[:4096]}
        exit_code = 2 if error.status == "INFRA_UNAVAILABLE" else 1
    except (AssertionError, OSError, ValueError, RuntimeError) as error:
        report["error"] = {"type": type(error).__name__, "message": str(error)[:4096]}
    finally:
        try:
            # This report can PASS only the named real control fixtures. The actual
            # dynamic model campaign stays NOT_RUN until its separate transport gate.
            (output / "control-qualification.json").write_bytes(canonical(report))
            files = {
                path.relative_to(output).as_posix(): {
                    "bytes": path.stat().st_size,
                    "sha256": digest(path.read_bytes()),
                }
                for path in sorted(output.rglob("*"))
                if path.is_file()
            }
            (output / "artifact-files.json").write_bytes(canonical(files))
        finally:
            if previous_term is not None:
                signal.signal(signal.SIGTERM, previous_term)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
