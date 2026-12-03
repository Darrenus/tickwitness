"""Infrastructure regressions are control fixtures, never dynamic-agent qualification."""

import base64
import hashlib
import importlib.util
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "research/agent-blind/fixtures/pr94/alpha-reproduction-kit.tar.gz"
ARCHIVE_SHA256 = "0d70d81486c4286c0dbe60d2858ee6afcdd8a05d9f54c9c511b9101d7ef80f8f"


@pytest.fixture(scope="module")
def controller():
    spec = importlib.util.spec_from_file_location(
        "tickwitness_agent_blind_test_controller", ROOT / "scripts/agent_blind_reproduction.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_actions_are_closed_json_and_do_not_execute_fallback_prose(controller):
    refused = (
        b'{"action":"run","command":"true","future":true}',
        b'{"action":"run","action":"finish","command":"true"}',
        b'{"action":"finish","verdict":"completed","summary":"PASS","command":"true"}',
        b'{"action":"run","command":"bad\\u0000command"}',
        b'```json\n{"action":"run","command":"true"}\n```',
        b"Run this command: true",
        json.dumps({"action": "run", "command": "x" * 8193}).encode(),
    )
    for raw in refused:
        with pytest.raises(controller.StopCampaign) as caught:
            controller.parse_action(raw)
        assert caught.value.status != "PASS"
    with pytest.raises(controller.StopCampaign):
        controller.strict_json(b'{"nested":{"key":1,"key":2}}')
    with pytest.raises(controller.StopCampaign):
        controller.strict_json(b"{} ", limit=2)


def test_valid_action_values_remain_actor_choices(controller):
    run = {"action": "run", "command": "printf '%s\\n' 'own terminal choice'"}
    finish = {"action": "finish", "verdict": "blocked", "summary": "Trusted pin mismatched"}
    assert controller.parse_action(json.dumps(run).encode()) == run
    assert controller.parse_action(json.dumps(finish).encode()) == finish
    with pytest.raises(controller.StopCampaign):
        controller.parse_action(b'{"action":"finish","verdict":"PASS","summary":"forged"}')


def test_two_subjects_share_request_bytes_and_admissions_without_reset(controller):
    budget = controller.Budget(clock=lambda: 100.0)
    for subject in ("opaque-a", "opaque-b"):
        for _ in range(8):
            budget.request(subject, 16 * 1024)
    assert budget.requests == 16 and budget.request_bytes == 256 * 1024
    with pytest.raises(controller.StopCampaign):
        budget.request("opaque-a", 1)
    assert budget.requests == 16 and budget.request_bytes == 256 * 1024

    commands = controller.Budget(clock=lambda: 100.0)
    for subject in ("opaque-a", "opaque-b"):
        for _ in range(6):
            commands.command(subject)
    assert commands.commands == 12
    with pytest.raises(controller.StopCampaign):
        commands.command("opaque-b")
    assert commands.commands == 12


def test_deadline_and_process_ceiling_do_not_replenish(controller):
    now = [10.0]
    budget = controller.Budget(clock=lambda: now[0])
    assert budget.remaining(cap=45) == 45
    for _ in range(64):
        budget.admit_process()
    with pytest.raises(controller.StopCampaign):
        budget.admit_process()
    assert budget.processes == 64
    now[0] += 1200
    with pytest.raises(controller.StopCampaign):
        budget.remaining(cap=45)
    assert budget.processes == 64


def test_subject_packet_and_response_never_publish_controller_secret(
    controller, monkeypatch, tmp_path
):
    secret = "unit-only-controller-secret-never-share"
    monkeypatch.setenv("TW_BLIND_UNIT_SECRET", secret)
    packet = controller.actor_packet("Public kit guide only", "opaque-session")
    encoded = json.dumps(packet, sort_keys=True)
    assert "Public kit guide only" in encoded and "opaque-session" in encoded
    assert ARCHIVE_SHA256 in encoded
    assert secret not in encoded and "TW_BLIND_UNIT_SECRET" not in encoded
    assert not {"condition", "oracle", "assignment", "api_key"}.intersection(packet)

    # A synthetic API envelope is regression data, not actual subject inference.
    # Even an echoed credential in provider metadata or a valid action must not
    # enter the next subject context or the saved evidence.
    monkeypatch.setenv("BLIND_AGENT_API_KEY", secret)
    raw = json.dumps(
        {
            "model": secret,
            "id": secret,
            "usage": {"echoed_key": secret},
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"action": "finish", "verdict": "blocked", "summary": secret}
                        )
                    }
                }
            ],
        }
    ).encode()
    calls = []

    class Response:
        def __init__(self):
            self.headers = {"x-request-id": secret}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self, limit):
            assert limit == 128 * 1024 + 1
            return raw

    class Opener:
        def open(self, request, *, timeout):
            calls.append(request)
            assert 0 < timeout <= 45
            return Response()

    monkeypatch.setattr(controller.urllib.request, "build_opener", lambda *_args: Opener())
    config = {
        "image": "fixture@sha256:" + "1" * 64,
        "image_digest": "sha256:" + "1" * 64,
        "protocol": "openai-compatible",
        "base_url": "https://example.invalid/v1",
        "model": "CONTROL_FIXTURE_ONLY",
        "api_key_env": "BLIND_AGENT_API_KEY",
        "fresh_sessions": True,
    }
    literal_envelope = json.loads(raw)
    escaped_envelope = deepcopy(literal_envelope)
    escaped_secret = "".join(f"\\u{ord(character):04x}" for character in secret)
    escaped_envelope["choices"][0]["message"]["content"] = (
        '{"action":"finish","verdict":"blocked","summary":"' + escaped_secret + '"}'
    )

    def contains_decodable_secret(value):
        if isinstance(value, str):
            if secret in value:
                return True
            try:
                decoded = json.loads(value)
            except (ValueError, RecursionError):
                return False
            return decoded != value and contains_decodable_secret(decoded)
        if isinstance(value, dict):
            return any(
                contains_decodable_secret(key) or contains_decodable_secret(item)
                for key, item in value.items()
            )
        if isinstance(value, list):
            return any(contains_decodable_secret(item) for item in value)
        return False

    def assert_no_secret(directory):
        for artifact in directory.rglob("*"):
            if artifact.is_file():
                saved = artifact.read_bytes()
                assert secret.encode() not in saved
                assert not contains_decodable_secret(json.loads(saved))

    for index, envelope in enumerate((literal_envelope, escaped_envelope), start=1):
        # Separate unit cases, not retries or new admissions to a real campaign.
        raw = json.dumps(envelope).encode()
        output = tmp_path / f"fake-provider-envelope-{index}"
        budget = controller.Budget()
        adapter = controller.HTTPSAdapter(config, budget, controller.Evidence(output))
        messages = [{"role": "user", "content": json.dumps(packet)}]
        before = deepcopy(messages)
        with pytest.raises(controller.StopCampaign) as caught:
            adapter.action("opaque-session", messages)
        assert caught.value.status == "FAIL"
        assert budget.requests == 1 and len(calls) == index
        assert messages == before
        assert_no_secret(output)

    # A separate metadata-only envelope exercises redaction without rejecting
    # an otherwise valid public action. This is a second independent unit case.
    public = {"action": "finish", "verdict": "blocked", "summary": "Public summary"}
    envelope = deepcopy(literal_envelope)
    envelope["choices"][0]["message"]["content"] = json.dumps(public)
    raw = json.dumps(envelope).encode()
    metadata_output = tmp_path / "fake-provider-metadata"
    metadata_budget = controller.Budget()
    metadata_adapter = controller.HTTPSAdapter(
        config, metadata_budget, controller.Evidence(metadata_output)
    )
    assert metadata_adapter.action("opaque-session", messages) == public
    assert metadata_budget.requests == 1 and len(calls) == 3
    assert messages == before
    assert_no_secret(metadata_output)


def test_original_archive_identity_is_required_without_mutating_fixture(controller):
    original = KIT.read_bytes()
    assert len(original) == 415320 and hashlib.sha256(original).hexdigest() == ARCHIVE_SHA256
    members = controller.safe_archive(original)
    assert members and all(isinstance(raw, bytes) for raw in members.values())
    damaged = bytes([original[0] ^ 1]) + original[1:]
    with pytest.raises(controller.StopCampaign):
        controller.safe_archive(damaged)
    assert KIT.read_bytes() == original


def test_existing_evidence_root_refuses_without_erasing_results(controller, tmp_path):
    output = tmp_path / "prior-result"
    output.mkdir()
    sentinel = output / "submitted.json"
    sentinel.write_bytes(b'{"real_prior_result":"retain"}\n')
    before = sentinel.read_bytes()
    with pytest.raises((FileExistsError, controller.StopCampaign)):
        controller.Evidence(output)
    assert sentinel.read_bytes() == before
    assert sorted(path.name for path in output.iterdir()) == [sentinel.name]


def test_missing_transport_is_recorded_infrastructure_not_agent_success(
    controller, tmp_path, monkeypatch
):
    config = tmp_path / "missing-provider.json"
    config.write_text("{}\n")
    output = tmp_path / "not-run"

    def forbidden(*args, **kwargs):
        raise AssertionError("Missing transport must stop before any subprocess admission")

    monkeypatch.setattr(controller.subprocess, "Popen", forbidden)
    assert (
        controller.main(
            [
                "--mode",
                "campaign",
                "--kit",
                str(KIT),
                "--output",
                str(output),
                "--config",
                str(config),
            ]
        )
        == 2
    )
    observed = json.loads((output / "observation.json").read_bytes())
    assert observed["status"] == "INFRA_UNAVAILABLE"
    assert observed["role"] == "AUTOMATION" and observed["scope"] == "AGENT_BLIND_TECHNICAL"
    assert observed.get("control_status") != "PASS"


def test_stdout_pass_cannot_replace_missing_or_tampered_actual_trace(controller, tmp_path):
    output = tmp_path / "actual-trace"
    runner = controller.ProcessRunner(controller.Budget(), controller.Evidence(output))
    result = runner.run([sys.executable, "-I", "-c", "print('PASS')"], timeout=5)
    assert result.exit_code == 0 and result.stdout == b"PASS\n"
    assert controller.verify_trace(output, runner.records) is True
    assert controller.verify_trace(output, []) is False

    forged = deepcopy(runner.records)
    forged[0]["stdout"]["path"] = "missing-forged-PASS.stdout.bin"
    assert controller.verify_trace(output, forged) is False
    raw_path = output / runner.records[0]["stdout"]["path"]
    raw_path.write_bytes(b"PASS -- edited scorecard claim\n")
    assert controller.verify_trace(output, runner.records) is False

    # An actual terminal printing FAILED is not a comparison against the
    # independently supplied original archive pin.
    generic_failure = runner.run([sys.executable, "-I", "-c", "print('FAILED')"], timeout=5)
    original = KIT.read_bytes()
    damaged = original[:-1] + bytes([original[-1] ^ 1])
    before = {
        "inventory": [
            {
                "path": "/work/alpha-reproduction-kit.tar.gz",
                "type": "file",
                "sha256": hashlib.sha256(damaged).hexdigest(),
            }
        ],
        "submission_bytes": {},
    }
    grade = controller.grade_subject(
        "damaged",
        {"action": "finish", "verdict": "blocked", "summary": "FAILED"},
        before,
        deepcopy(before),
        {},
        {},
        [generic_failure],
    )
    assert grade["passed"] is False
    assert grade["checks"]["actual_terminal_mismatch_observed"] is False
    assert grade["evaluable"] is False


def test_grader_keeps_json_types_distinct_without_claiming_full_qualification(controller):
    """Declared unit records isolate typed checks; missing install evidence never passes."""
    members = controller.safe_archive(KIT.read_bytes())
    scorecard = {
        "kind": "alpha_scorecard_v1",
        "schema_version": 1,
        "gates": {"external_attempts": 0},
    }
    receipt = {"scorecard_id": "e" * 64, "scorecard": scorecard}
    archive = {
        "path": "/work/alpha-reproduction-kit.tar.gz",
        "type": "file",
        "sha256": ARCHIVE_SHA256,
    }
    record = {
        "kind": "alpha_reproduction_submission_v1",
        "schema_version": 1,
        "participant": {"role_declared": "automation"},
        "expected_kit_id": controller.KIT_ID,
        "outcome": "VERIFIED",
        "process_exit_code": 0,
        "external_gate_updated": False,
        "scorecard_id": receipt["scorecard_id"],
        "capture": {
            "stdout_complete": True,
            "stderr_complete": True,
            "stdout_overflow": False,
            "stderr_overflow": False,
        },
        "process_start_error": None,
        "capture_error": None,
        "command": [
            "/work/env/bin/python",
            "-I",
            "-c",
            "from tickwitness.cli import main; raise SystemExit(main())",
            "qualify-alpha-kit",
            "/work/tickwitness-alpha-kit",
            "--expected-kit-id",
            controller.KIT_ID,
            "--probe-root",
            "/work/submission/publication-probe",
        ],
    }

    def grade(candidate_scorecard, candidate_record):
        submission = {
            "submission_id": hashlib.sha256(controller.canonical(candidate_record)).hexdigest(),
            "submission": candidate_record,
        }
        after = {
            "inventory": [archive],
            "submission_bytes": {
                "/work/submission/submission.json": base64.b64encode(
                    controller.canonical(submission)
                ).decode(),
                "/work/submission/scorecard.json": base64.b64encode(
                    controller.canonical(candidate_scorecard)
                ).decode(),
            },
        }
        result = controller.grade_subject(
            "intact",
            {"action": "finish", "verdict": "completed", "summary": "UNIT_FIXTURE_ONLY"},
            {"inventory": [archive]},
            after,
            members,
            {"receipt": receipt, "probe_files": {}},
            [],
        )
        assert result["passed"] is False
        return result["checks"]

    baseline = grade(receipt, record)
    assert baseline["scorecard_reverified_against_trusted_core"] is True
    assert baseline["actual_automation_submission"] is True
    for field, value in (("schema_version", True), ("schema_version", 1.0)):
        changed = deepcopy(receipt)
        changed["scorecard"][field] = value
        assert changed == receipt
        assert grade(changed, record)["scorecard_reverified_against_trusted_core"] is False
    for value in (False, 0.0):
        changed = deepcopy(receipt)
        changed["scorecard"]["gates"]["external_attempts"] = value
        assert changed == receipt
        assert grade(changed, record)["scorecard_reverified_against_trusted_core"] is False
    for value in (False, 0.0):
        changed_record = deepcopy(record)
        changed_record["process_exit_code"] = value
        # grade() recomputes the submission hash so the typed exit check, not
        # an unrelated stale content hash, must reject this equal-valued change.
        assert grade(receipt, changed_record)["actual_automation_submission"] is False


def test_real_timeout_and_stream_overflow_keep_bounded_incomplete_prefixes(
    controller, tmp_path, monkeypatch
):
    cases = (
        ("timeout", "import os,time;os.write(1,b'prefix-before-timeout');time.sleep(30)", 1),
        ("overflow", "import os;os.write(1,b'x'*(256*1024+1))", 5),
    )
    for name, code, timeout in cases:
        output = tmp_path / name
        budget = controller.Budget()
        runner = controller.ProcessRunner(budget, controller.Evidence(output))
        captured = runner.run([sys.executable, "-I", "-c", code], timeout=timeout)
        assert budget.processes == 1
        assert len(captured.stdout) <= 256 * 1024
        assert not captured.stdout_complete
        record = runner.records[0]
        saved = output / record["stdout"]["path"]
        assert saved.resolve().is_relative_to(output.resolve())
        assert saved.read_bytes() == captured.stdout
        assert record["stdout"]["complete"] is False
        assert controller.verify_trace(output, runner.records) is False
        if name == "timeout":
            assert captured.timed_out is True
            assert captured.stdout == b"prefix-before-timeout"
            assert record["timed_out"] is True
        else:
            assert captured.stdout_overflow is True
            assert len(captured.stdout) == 256 * 1024
            assert record["stdout"]["overflow"] is True

    evidence = controller.Evidence(tmp_path / "cleanup-io-error")
    runner = controller.ProcessRunner(controller.Budget(), evidence)

    def failed_save(*_args, **_kwargs):
        raise OSError("CONTROL_FIXTURE_ONLY evidence write failure")

    monkeypatch.setattr(evidence, "save", failed_save)
    cleanup = runner.run(
        [sys.executable, "-I", "-c", "print('actual-cleanup-child-returned')"],
        timeout=5,
        cleanup=True,
    )
    assert cleanup.exit_code == 0 and cleanup.stdout == b"actual-cleanup-child-returned\n"
    assert evidence.complete is False
    assert runner.records and runner.records[0].get("persist_error")
    assert controller.verify_trace(evidence.root, runner.records) is False
