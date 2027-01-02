"""A bounded campaign ends completely, names its cause and never accepts lost evidence.

The real command, supervisor and coordinator processes run here. Only the engine
interpreter is a stand-in, so no optional dependency is needed.
"""

import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_bounded_search import prepare, request, run
from test_campaign_budget_cli import common

from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import canonical
from tickwitness.domain.research_contracts.executable import load_executable_protocol
from tickwitness.infrastructure.attempt_ledger import LocalAttemptLedger

GOLDEN = Path(__file__).parent / "fixtures" / "evidence-result.json"
ENGINE = """#!{python}
import json, os, sys, time
request = json.loads(sys.stdin.buffer.read().partition(b"\\n")[2])  # after the version line
root = {root!r}
index = len([name for name in os.listdir(root) if name.startswith("engine-")]) + 1
with open(os.path.join(root, "starting"), "w") as stream:
    stream.write(json.dumps([os.getpid(), os.getppid()]))
os.replace(os.path.join(root, "starting"), os.path.join(root, "engine-%d" % index))
while not os.path.exists(os.path.join(root, "release")):
    time.sleep(0.01)
if index > 1:
    time.sleep(30)
golden = json.loads(open({golden!r}, "rb").read())
golden["dataset_id"] = request["dataset_id"]
sys.stdout.write(json.dumps(golden, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
"""


def budget(case, *, evaluations=1, wall_ms=20_000):
    (case.root / "budget.json").write_bytes(
        canonical(
            {
                "kind": "campaign_budget_request_v1",
                "schema_version": 1,
                "max_evaluations": evaluations,
                "max_wall_time_ms": wall_ms,
                "max_storage_bytes": 512 * 1024 * 1024,
            }
        )
    )
    return ["budget.json", "--input-root", str(case.root)]


def running(pid):
    try:
        state = os.stat(f"/proc/{pid}") and Path(f"/proc/{pid}/stat").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return False
    return state.rsplit(")", 1)[1].split()[0] not in "ZX"


def wait_for(condition, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not condition():
        time.sleep(0.02)
    return bool(condition())


def reservations(case):
    owner = load_executable_protocol(case.registry.get(case.frozen.protocol_id).canonical_bytes)
    return len(LocalAttemptLedger(case.root / "runs", create=False).list_reservations(owner))


@pytest.fixture
def campaign(experiment_case):
    """Two eligible candidates; the first engine call waits until it is released."""
    if not Path("/proc/self/stat").exists():
        pytest.skip("Needs /proc to observe processes of another session")
    case = experiment_case
    plan_id = prepare(case)
    work = case.root / "engine-state"
    work.mkdir()
    engine = case.root / "engine-python"
    engine.write_text(ENGINE.format(python=sys.executable, root=str(work), golden=str(GOLDEN)))
    engine.chmod(0o700)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "tickwitness",
            "run-bounded-search-plan",
            plan_id,
            *budget(case, evaluations=2),
            *common(case.root),
            "--engine-python",
            str(engine),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        # Under nohup, the command would inherit an ignored SIGHUP.
        preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_DFL),
    )
    started = work / "engine-1"
    assert wait_for(lambda: started.exists() or process.poll() is not None, 20)
    assert started.exists(), process.communicate()
    engine_pid, coordinator_pid = json.loads(started.read_text())
    try:
        yield case, process, coordinator_pid, engine_pid, work
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=10)
        if running(coordinator_pid):  # it leads its own group, which only this test started
            os.killpg(coordinator_pid, signal.SIGKILL)


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP, signal.SIGKILL])
def test_an_ended_command_leaves_no_execution_and_uses_no_further_attempt(campaign, number):
    case, process, coordinator, engine, work = campaign
    assert reservations(case) == 1
    process.send_signal(number)
    assert process.wait(timeout=10) == -number
    assert wait_for(lambda: not running(coordinator) and not running(engine), 5)
    (work / "release").touch()  # nothing is left that could use this
    assert reservations(case) == 1 and not (work / "engine-2").exists()


def test_the_stop_record_names_the_signal_that_ended_the_coordinator(campaign):
    """An out-of-memory kill leaves no text of its own; only the supervisor saw the signal."""
    _case, process, coordinator, _engine, _work = campaign
    os.kill(coordinator, signal.SIGKILL)
    output, errors = process.communicate(timeout=20)
    report = json.loads(output)
    assert (process.returncode, report["stop_reason"]) == (7, "worker_failed"), errors
    assert "signal 9" in report["stop"]["message"]


def limit_file_size():
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024, 64 * 1024))


def test_a_failed_inner_publication_is_reported_as_uncertain_with_its_cause(experiment_case):
    """The header of 400 proposals exceeds the file-size limit, like a full disk would."""
    case = experiment_case
    plan_id = prepare(case, values=list(range(400)))
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "tickwitness",
            "run-bounded-search-plan",
            plan_id,
            *budget(case),
            *common(case.root),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        preexec_fn=limit_file_size,
    )
    report = json.loads(done.stdout)
    assert (report["stop_reason"], report["exit_code"], done.returncode) == (
        "publication_unconfirmed",
        3,
        3,
    )
    assert "File too large" in report["stop"]["message"]


def slots_moved_to_another_disk(root):
    (root / "other-disk").mkdir()
    (root / "runs" / "slots").symlink_to(root / "other-disk", target_is_directory=True)


def slots_is_a_file(root):
    (root / "runs" / "slots").write_text("not a directory", encoding="ascii")


@pytest.mark.parametrize("damage", [slots_moved_to_another_disk, slots_is_a_file])
def test_an_unusable_ledger_is_a_storage_stop_that_names_the_cause(experiment_case, capsys, damage):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    (case.root / "runs").mkdir()
    damage(case.root)
    code = main(["run-bounded-search-plan", plan_id, *budget(case), *common(case.root)])
    report = json.loads(capsys.readouterr().out)
    assert (code, report["stop_reason"]) == (3, "publication_unconfirmed")
    assert "ledger" in report["stop"]["message"]


def test_a_deadline_stop_leaves_nothing_in_the_temporary_folder(
    experiment_case, tmp_path, capsys, monkeypatch
):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    temporary = tmp_path / "system-temporary"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    engine = tmp_path / "engine-python"
    engine.write_text("#!/bin/sh\nexec sleep 30\n", encoding="ascii")
    engine.chmod(0o755)
    code = main(
        [
            "run-bounded-search-plan",
            plan_id,
            *budget(case, wall_ms=2_000),
            *common(case.root),
            "--engine-python",
            str(engine),
        ]
    )
    report = json.loads(capsys.readouterr().out)
    assert (code, report["stop_reason"]) == (8, "time_limit")
    assert [item["status"] for item in report["execution"]["candidates"]] == [
        "RESERVED_UNFINALIZED"
    ]
    assert list(temporary.iterdir()) == []


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS file names are always UTF-8")
def test_a_path_that_is_not_utf8_reaches_the_coordinator(experiment_case):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    runs = os.fsencode(case.root) + "/运行".encode("gbk")
    roots = [*common(case.root)[:-1], runs]
    command = [sys.executable, "-m", "tickwitness"]
    done = subprocess.run(
        [*command, "run-bounded-search-plan", plan_id, *budget(case), *roots],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert done.stderr == b""
    assert json.loads(done.stdout)["status"] in {"stopped", "completed"}
    inspected = subprocess.run(
        [*command, "inspect-bounded-search-campaign", plan_id, *roots],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert (inspected.returncode, inspected.stdout) == (0, done.stdout)


def test_an_overlong_path_is_refused_before_the_plan_is_used(experiment_case, capsys):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    code = main(
        [
            "run-bounded-search-plan",
            plan_id,
            *budget(case),
            *common(case.root),
            "--engine-python",
            "/" + "a" * 5_000,
        ]
    )
    assert code == 2 and "byte limit" in capsys.readouterr().err
    assert not (case.root / "runs").exists()


def test_an_admitted_campaign_without_execution_evidence_is_refused(experiment_case, capsys):
    case = experiment_case
    plan_id = prepare(case)
    report = run(case, plan_id, request(evaluations=1))
    assert report["stop_reason"] == "evaluation_limit" and len(report["allocations"]) == 1
    inspect = ["inspect-bounded-search-campaign", plan_id, *common(case.root)]
    assert main(inspect) == 0
    capsys.readouterr()
    shutil.rmtree(case.root / "runs" / "bounded-search-campaigns" / plan_id / "managed")
    assert main(inspect) == 2
    printed = capsys.readouterr()
    assert not printed.out and "lost their inner execution evidence" in printed.err
