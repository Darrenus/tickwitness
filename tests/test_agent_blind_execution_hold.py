"""Remote control fixtures for the hold; never a model campaign or admission."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/agent-blind-campaign.yml"
EXPECTED_HOLD = {
    "kind": "agent_blind_execution_hold_v1",
    "schema_version": 1,
    "status": "NOT_RUN",
    "run_kind": "PREFLIGHT_REFUSAL",
    "reason_code": "blind_campaign_paused",
    "invocation_admitted": False,
    "original_campaign_run": 47166999241,
    "original_campaign_attempt": 1,
    "original_campaign_status": "FAIL",
}
CREDENTIAL_MARKER = "CONTROL_ONLY_CREDENTIAL_MUST_NOT_APPEAR"


@pytest.fixture(scope="module")
def controller():
    spec = importlib.util.spec_from_file_location(
        "tickwitness_agent_blind_hold_controller", ROOT / "scripts/agent_blind_reproduction.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class UnreadableInput:
    """Any inspection is an observed forbidden boundary, not valid fixture data."""

    def __init__(self, reject):
        self.reject = reject

    def fail(self, *_args, **_kwargs):
        return self.reject()

    __getitem__ = fail
    __iter__ = fail
    __len__ = fail
    __bool__ = fail
    __float__ = fail
    __fspath__ = fail
    __lt__ = fail
    __le__ = fail
    __gt__ = fail
    __ge__ = fail
    get = fail
    read_bytes = fail


def forbid_boundaries(controller, monkeypatch):
    attempted = []

    def forbidden(name):
        def reject(*_args, **_kwargs):
            attempted.append(name)
            raise AssertionError(f"Execution hold reached forbidden boundary: {name}")

        return reject

    for name in (
        "Evidence",
        "Budget",
        "ProcessRunner",
        "HTTPSAdapter",
        "DockerSession",
        "validate_config",
        "strict_json",
        "safe_archive",
    ):
        monkeypatch.setattr(controller, name, forbidden(name))
    monkeypatch.setattr(
        controller, "signal", SimpleNamespace(SIGTERM=15, signal=forbidden("signal.signal"))
    )
    monkeypatch.setattr(controller, "math", SimpleNamespace(isfinite=forbidden("math.isfinite")))
    monkeypatch.setattr(
        controller,
        "time",
        SimpleNamespace(
            monotonic=forbidden("time.monotonic"),
            monotonic_ns=forbidden("time.monotonic_ns"),
        ),
    )
    monkeypatch.setattr(
        controller,
        "os",
        SimpleNamespace(
            environ=UnreadableInput(forbidden("os.environ")), getenv=forbidden("os.getenv")
        ),
    )
    monkeypatch.setattr(
        controller,
        "subprocess",
        SimpleNamespace(Popen=forbidden("subprocess.Popen"), run=forbidden("subprocess.run")),
    )
    monkeypatch.setattr(
        controller,
        "urllib",
        SimpleNamespace(
            request=SimpleNamespace(
                build_opener=forbidden("urllib.build_opener"), urlopen=forbidden("urllib.urlopen")
            )
        ),
    )
    monkeypatch.setattr(
        controller,
        "tempfile",
        SimpleNamespace(TemporaryDirectory=forbidden("tempfile.TemporaryDirectory")),
    )
    return attempted, forbidden


def assert_refusal(report, code, attempted):
    assert code == 2
    assert report == EXPECTED_HOLD
    assert attempted == []
    assert CREDENTIAL_MARKER not in json.dumps(report)


def save_fixture(case_id, report):
    """Retain only checked producer JSON and a fixed control-fixture summary."""
    root = os.environ.get("TW_MODEL_HOLD_FIXTURE_ROOT")
    if root is None:
        return
    directory = Path(root) / case_id
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "refusal.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    summary = {
        "kind": "agent_execution_hold_control_fixture_v1",
        "run_kind": "CONTROL_FIXTURE_ONLY",
        "case_id": case_id,
        "passed": True,
        "observed_exit_code": 2,
        "campaign_started": False,
        "forbidden_boundary_attempts": 0,
        "not_a_model_campaign_observation": True,
    }
    (directory / "control-fixture.json").write_text(json.dumps(summary, sort_keys=True) + "\n")


@pytest.mark.parametrize(
    ("state", "seconds"),
    [
        ("missing", "1200"),
        ("invalid-json", "0"),
        ("directory", "-1"),
        ("credential-config", "1201"),
        ("missing", "nan"),
        ("invalid-json", "inf"),
        ("directory", "-inf"),
    ],
)
def test_cli_campaign_refuses_before_input_clock_signal_or_execution(
    controller, monkeypatch, tmp_path, capsys, state, seconds
):
    config = tmp_path / "supplied-config.json"
    kit = tmp_path / "supplied-kit.tar.gz"
    output = tmp_path / "must-not-be-created"
    if state == "invalid-json":
        config.write_bytes(b"invalid configuration\xff")
        kit.write_bytes(b"not an archive")
    elif state == "directory":
        config.mkdir()
        kit.mkdir()
    elif state == "credential-config":
        config.write_text(json.dumps({"api_key": CREDENTIAL_MARKER, "future": True}))
        kit.write_bytes(b"not the frozen archive")
    attempted, forbidden = forbid_boundaries(controller, monkeypatch)
    monkeypatch.setattr(
        controller, "Path", lambda _value: UnreadableInput(forbidden("path.read_or_inspect"))
    )
    monkeypatch.setattr(controller, "run_campaign", forbidden("run_campaign.delegation"))
    code = controller.main(
        [
            "--mode",
            "campaign",
            "--kit",
            str(kit),
            "--output",
            str(output),
            "--config",
            str(config),
            f"--seconds={seconds}",
        ]
    )
    captured = capsys.readouterr()
    assert captured.err == ""
    report = json.loads(captured.out)
    assert_refusal(report, code, attempted)
    assert str(tmp_path) not in captured.out
    assert not output.exists()
    save_fixture(f"cli-{state}-{seconds}", report)


@pytest.mark.parametrize("case", ["opaque", "none", "wrong-type", "credential-config"])
def test_direct_campaign_refuses_without_inspecting_any_application_input(
    controller, monkeypatch, tmp_path, capsys, case
):
    output = tmp_path / "must-not-be-created"
    attempted, forbidden = forbid_boundaries(controller, monkeypatch)
    opaque = UnreadableInput(forbidden("application.input_inspection"))
    config = {
        "opaque": opaque,
        "none": None,
        "wrong-type": ["not-a-configuration"],
        "credential-config": {"api_key": CREDENTIAL_MARKER, "future": opaque},
    }[case]
    supplied_output = opaque if case == "opaque" else output
    report, code = controller.run_campaign(
        "campaign", opaque, supplied_output, config, seconds=opaque
    )
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""
    assert_refusal(report, code, attempted)
    assert not output.exists()
    save_fixture(f"direct-{case}", report)


def test_refusal_preserves_existing_evidence_and_returns_an_independent_report(
    controller, monkeypatch, tmp_path
):
    output = tmp_path / "submitted-results"
    output.mkdir()
    sentinel = output / "already-submitted.json"
    sentinel.write_bytes(b'{"original_result":"retain"}\n')
    before = sentinel.read_bytes()
    attempted, forbidden = forbid_boundaries(controller, monkeypatch)
    opaque = UnreadableInput(forbidden("application.input_inspection"))
    first, first_code = controller.run_campaign("campaign", opaque, output, opaque, seconds=opaque)
    assert_refusal(first, first_code, attempted)
    first["status"] = "mutated caller copy"
    second, second_code = controller.run_campaign(
        "campaign", opaque, output, opaque, seconds=opaque
    )
    assert_refusal(second, second_code, attempted)
    assert sentinel.read_bytes() == before
    assert sorted(path.name for path in output.iterdir()) == [sentinel.name]
    save_fixture("direct-existing-evidence", second)


def test_controls_cli_still_delegates_to_the_application_service(
    controller, monkeypatch, tmp_path, capsys
):
    config = tmp_path / "controls-config.json"
    config.write_text('{"fixture":"CONTROL_FIXTURE_ONLY"}\n')
    kit, output = tmp_path / "kit", tmp_path / "controls-output"
    calls = []
    signal_calls = []
    previous = object()

    def signal_spy(number, handler):
        signal_calls.append((number, handler))
        return previous

    def application_spy(mode, passed_kit, passed_output, passed_config, *, seconds):
        calls.append((mode, passed_kit, passed_output, passed_config, seconds))
        return (
            {"status": "NOT_RUN", "run_kind": "CONTROL_FIXTURE_ONLY", "control_status": "PASS"},
            0,
        )

    monkeypatch.setattr(controller, "run_campaign", application_spy)
    monkeypatch.setattr(controller, "signal", SimpleNamespace(SIGTERM=15, signal=signal_spy))
    code = controller.main(
        [
            "--mode",
            "controls",
            "--kit",
            str(kit),
            "--output",
            str(output),
            "--config",
            str(config),
            "--seconds=90",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0 and captured.err == ""
    assert json.loads(captured.out) == {
        "status": "NOT_RUN",
        "run_kind": "CONTROL_FIXTURE_ONLY",
        "control_status": "PASS",
    }
    assert calls == [("controls", kit, output, {"fixture": "CONTROL_FIXTURE_ONLY"}, 90.0)]
    assert len(signal_calls) == 2
    assert signal_calls[0][0] == 15 and callable(signal_calls[0][1])
    assert signal_calls[1] == (15, previous)
    assert not output.exists()


def test_actual_workflow_first_step_refuses_without_checkout_inputs_or_credentials(tmp_path):
    lines = WORKFLOW.read_text().splitlines()
    steps = lines.index("    steps:")
    first = lines[steps + 1 :]
    assert first[0] == "      - name: Refuse paused model campaign before accessing inputs"
    assert first[1] == "        run: |"
    body = []
    for line in first[2:]:
        if not line.startswith("          "):
            break
        body.append(line[10:])
    block = "\n".join(body) + "\n"
    assert body
    assert "${{" not in block and "inputs." not in block and "secrets." not in block
    runner_temp = tmp_path / "runner-temp"
    runner_temp.mkdir()
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", block],
        cwd=tmp_path,
        env={"PATH": os.defpath, "RUNNER_TEMP": str(runner_temp)},
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert result.stderr == b""
    report = json.loads(result.stdout)
    assert_refusal(report, result.returncode, [])
    files = list(runner_temp.iterdir())
    assert files == [runner_temp / "agent-blind-execution-hold.json"]
    assert files[0].read_bytes() == result.stdout
    assert list(tmp_path.iterdir()) == [runner_temp]
    save_fixture("workflow-first-step", report)
