"""Infrastructure regressions are control fixtures, never dynamic-agent qualification."""

import base64
import hashlib
import importlib.util
import io
import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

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


def test_execution_hold_precedes_missing_transport_without_creating_campaign_evidence(
    controller, tmp_path, monkeypatch, capsys
):
    config = tmp_path / "missing-provider.json"
    config.write_text("{}\n")
    output = tmp_path / "not-run"

    def forbidden(*args, **kwargs):
        raise AssertionError("Execution hold must stop before a campaign budget or subprocess")

    monkeypatch.setattr(controller.subprocess, "Popen", forbidden)
    monkeypatch.setattr(controller, "Budget", forbidden)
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
    captured = capsys.readouterr()
    assert captured.err == ""
    observed = json.loads(captured.out)
    assert observed["status"] == "NOT_RUN" and observed["run_kind"] == "PREFLIGHT_REFUSAL"
    assert observed["reason_code"] == "blind_campaign_paused"
    assert observed["invocation_admitted"] is False
    assert observed["original_campaign_run"] == 47166999241
    assert observed["original_campaign_attempt"] == 1
    assert observed["original_campaign_status"] == "FAIL"
    assert not output.exists()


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


@pytest.fixture
def model_exchange(controller, monkeypatch, tmp_path):
    """Synthetic HTTP only; optional dedicated artifacts contain no raw replies."""

    def make(case_id, raw=b"{}", *, headers=None, error=None, key=None, construct=True):
        assert case_id and all(
            character in "abcdefghijklmnopqrstuvwxyz0123456789-" for character in case_id
        )
        destination = Path(os.environ.get("TW_MODEL_DIAGNOSTIC_FIXTURE_ROOT", tmp_path))
        destination.mkdir(parents=True, exist_ok=True)
        case_root = destination / case_id
        case_root.mkdir()
        evidence = controller.Evidence(case_root / "evidence")
        budget = controller.Budget()
        credential = key if key is not None else "fixture-CREDENTIAL-Aa9+/=%not-a-real-key"
        monkeypatch.setenv("BLIND_AGENT_API_KEY", credential)
        calls = []

        class Response:
            def __init__(self):
                self.headers = (
                    headers if headers is not None else {"x-request-id": "fixture-response-id"}
                )

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, limit):
                assert limit == 128 * 1024 + 1
                return raw[:limit]

        class Opener:
            def open(self, request, *, timeout):
                calls.append(request)
                assert 0 < timeout <= 45
                assert json.loads(request.data) == {
                    "model": "CONTROL_FIXTURE_ONLY",
                    "messages": messages,
                    "max_tokens": 1024,
                    "stream": False,
                }
                if error is not None:
                    raise error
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
        messages = [{"role": "user", "content": "Public diagnostic control fixture"}]
        before = deepcopy(messages)

        def build_adapter():
            return controller.HTTPSAdapter(config, budget, evidence)

        adapter = build_adapter() if construct else None

        def invoke():
            assert adapter is not None
            return adapter.action("opaque-fixture", messages)

        def summarize(expected_stage, expected_code, observed_stage, observed_code):
            # Only fixed case IDs and already-checked constant labels are saved.
            summary = {
                "case_id": case_id,
                "scope": "CONTROL_FIXTURE_ONLY",
                "actual_model_calls": 0,
                "synthetic_open_calls": len(calls),
                "request_admissions": budget.requests,
                "actor_commands": budget.commands,
                "expected_stage": expected_stage,
                "expected_code": expected_code,
                "observed_stage": observed_stage,
                "observed_code": observed_code,
            }
            (case_root / "case-summary.json").write_bytes(controller.canonical(summary))

        return SimpleNamespace(
            invoke=invoke,
            build_adapter=build_adapter,
            adapter=adapter,
            evidence=evidence,
            budget=budget,
            calls=calls,
            messages=messages,
            before=before,
            credential=credential,
            case_root=case_root,
            summarize=summarize,
        )

    return make


def diagnostic_envelope(content, **fields):
    envelope = {
        "model": "CONTROL_FIXTURE_ONLY",
        "id": "fixture-response-id",
        "usage": {"prompt_tokens": 7, "completion_tokens": 2, "total_tokens": 9},
        "choices": [{"message": {"content": content}}],
    }
    envelope.update(fields)
    return json.dumps(envelope).encode()


def checked_diagnostic(
    exchange, stage, code, *, metadata_event=True, open_calls=1, stop_status=None
):
    assert len(exchange.calls) == open_calls and exchange.budget.requests == 1
    assert exchange.budget.commands == 0 and exchange.budget.processes == 0
    assert exchange.messages == exchange.before
    path = exchange.evidence.root / "model/01-diagnostic.json"
    raw = path.read_bytes()
    assert len(raw) <= 16 * 1024
    diagnostic = json.loads(raw)
    assert diagnostic["kind"] == "agent_blind_model_diagnostic_v1"
    assert diagnostic["schema_version"] == 1
    assert diagnostic["request"] == 1 and diagnostic["session"] == "opaque-fixture"
    validation = diagnostic["validation"]
    assert validation["stage"] == stage and validation["code"] == code
    expected_status = "ACCEPTED" if stage == "accepted" else "REJECTED"
    expected_stop = stop_status or {
        "accepted": None,
        "response": "INCOMPLETE",
        "transport": "INFRA_UNAVAILABLE",
    }.get(stage, "FAIL")
    assert validation["status"] == expected_status and validation["stop_status"] == expected_stop
    events = [
        json.loads(item.read_bytes())
        for item in sorted((exchange.evidence.root / "trace").glob("*.json"))
    ]
    bindings = [item for item in events if item["kind"] == "model_diagnostic"]
    assert len(bindings) == 1
    binding = bindings[0]
    assert binding["path"] == "model/01-diagnostic.json"
    assert binding["sha256"] == hashlib.sha256(raw).hexdigest()
    assert binding["validation"] == validation
    if metadata_event:
        metadata = [item for item in events if item["kind"] == "model_metadata"]
        assert len(metadata) == 1
        assert metadata[0]["sequence"] < binding["sequence"]
        assert metadata[0]["session"] == "opaque-fixture" and metadata[0]["request"] == 1
        assert all(metadata[0][field] == value for field, value in diagnostic["metadata"].items())
    exchange.summarize(stage, code, validation["stage"], validation["code"])
    return diagnostic


def assert_no_fixture_text(exchange, *forbidden):
    def inspect(value):
        if isinstance(value, str):
            assert all(item not in value for item in forbidden)
            try:
                decoded = json.loads(value)
            except (ValueError, RecursionError):
                return
            if decoded != value:
                inspect(decoded)
        elif isinstance(value, dict):
            for key, item in value.items():
                inspect(key)
                inspect(item)
        elif isinstance(value, list):
            for item in value:
                inspect(item)

    for path in exchange.case_root.rglob("*"):
        if path.is_file():
            saved = path.read_bytes()
            for value in forbidden:
                assert value.encode() not in saved
            inspect(json.loads(saved))


def test_model_diagnostic_preserves_safe_usage_and_valid_action(model_exchange):
    action = {"action": "run", "command": "printf public-action-only"}
    usage = {
        "prompt_tokens": 7,
        "completion_tokens": 2,
        "total_tokens": 9,
        "input_tokens": True,
        "output_tokens": 2.0,
        "prompt_tokens_details": {"cached_tokens": 3, "provider_prose": "omit-usage-prose"},
        "completion_tokens_details": {"reasoning_tokens": 1},
        "input_tokens_details": {"cached_tokens": -1},
        "output_tokens_details": {"reasoning_tokens": 2**63},
        "untrusted": "omit-arbitrary-provider-text",
    }
    exchange = model_exchange(
        "accepted-partial-usage",
        diagnostic_envelope(json.dumps(action), usage=usage, extra="omit-envelope-text"),
    )
    assert exchange.invoke() == action
    diagnostic = checked_diagnostic(exchange, "accepted", "ok")
    assert diagnostic["validation"]["status"] == "ACCEPTED"
    assert diagnostic["metadata"]["usage"] == {
        "prompt_tokens": 7,
        "completion_tokens": 2,
        "total_tokens": 9,
        "prompt_tokens_details": {"cached_tokens": 3},
        "completion_tokens_details": {"reasoning_tokens": 1},
    }
    assert diagnostic["metadata"]["returned_model"] == "CONTROL_FIXTURE_ONLY"
    assert diagnostic["metadata"]["response_id"].startswith("sha256:")
    assert_no_fixture_text(
        exchange,
        "public-action-only",
        "omit-usage-prose",
        "omit-arbitrary-provider-text",
        "omit-envelope-text",
        "fixture-response-id",
    )


@pytest.mark.parametrize("case", ["missing", "wrong-type", "invalid-counters", "explicit-zero"])
def test_unavailable_usage_is_not_invented_as_zero(model_exchange, case):
    content = json.dumps({"action": "finish", "verdict": "blocked", "summary": "public"})
    envelope = json.loads(diagnostic_envelope(content))
    if case == "missing":
        del envelope["usage"]
    elif case == "wrong-type":
        envelope["usage"] = "omit-untrusted-usage-text"
    elif case == "invalid-counters":
        envelope["usage"] = {
            "prompt_tokens": False,
            "completion_tokens": -1,
            "total_tokens": 2.0,
            "input_tokens": 2**63,
            "completion_tokens_details": {"reasoning_tokens": True},
        }
    else:
        envelope["usage"] = {"prompt_tokens": 0}
    exchange = model_exchange("usage-" + case, json.dumps(envelope).encode())
    assert exchange.invoke()["action"] == "finish"
    diagnostic = checked_diagnostic(exchange, "accepted", "ok")
    expected = {"prompt_tokens": 0} if case == "explicit-zero" else "UNKNOWN"
    assert diagnostic["metadata"]["usage"] == expected
    assert_no_fixture_text(exchange, "omit-untrusted-usage-text")


def test_missing_provider_identifiers_are_not_invented(model_exchange):
    envelope = json.loads(diagnostic_envelope('{"action":"run","command":"true"}'))
    del envelope["id"]
    del envelope["model"]
    exchange = model_exchange(
        "missing-provider-identifiers", json.dumps(envelope).encode(), headers={}
    )
    assert exchange.invoke() == {"action": "run", "command": "true"}
    diagnostic = checked_diagnostic(exchange, "accepted", "ok")
    assert diagnostic["metadata"]["response_id"] in ("UNKNOWN", "UNKNOWN_OR_REDACTED")
    assert diagnostic["metadata"]["returned_model"] == "UNKNOWN_OR_REDACTED"
    assert diagnostic["metadata"]["requested_model_match"] == "UNKNOWN"
    events = [
        json.loads(path.read_bytes()) for path in (exchange.evidence.root / "trace").glob("*.json")
    ]
    response = next(event for event in events if event["kind"] == "model_response")
    assert response["request_id"] in ("UNKNOWN", "UNKNOWN_OR_REDACTED")


@pytest.mark.parametrize(
    ("case_id", "content", "stage", "code"),
    [
        (
            "action-fenced",
            '```json\n{"action":"run","command":"true"}\n```',
            "action_json",
            "json_syntax",
        ),
        ("action-syntax", '{"action":', "action_json", "json_syntax"),
        (
            "action-duplicate",
            '{"action":"run","action":"run","command":"true"}',
            "action_json",
            "json_duplicate_key",
        ),
        (
            "action-nonfinite",
            '{"action":"run","command":"true","unknown":NaN}',
            "action_json",
            "json_nonfinite",
        ),
        ("action-null", "null", "action_schema", "action_object_required"),
        ("action-list", "[]", "action_schema", "action_object_required"),
        (
            "action-unknown-fields",
            '{"action":"run","command":"true","omit-unknown-key":"omit-value"}',
            "action_schema",
            "action_unknown_fields",
        ),
        ("action-missing-fields", '{"action":"run"}', "action_schema", "action_missing_fields"),
        ("command-type", '{"action":"run","command":1}', "action_schema", "command_type"),
        ("command-empty", '{"action":"run","command":""}', "action_schema", "command_empty"),
        (
            "command-length",
            json.dumps({"action": "run", "command": "x" * 8193}),
            "action_schema",
            "command_length",
        ),
        (
            "command-nul",
            '{"action":"run","command":"bad\\u0000command"}',
            "action_schema",
            "command_nul",
        ),
        (
            "command-surrogate",
            '{"action":"run","command":"\\ud800"}',
            "action_json",
            "json_encoding",
        ),
        (
            "verdict-value",
            '{"action":"finish","verdict":"PASS","summary":"omit-summary"}',
            "action_schema",
            "verdict_value",
        ),
        (
            "summary-type",
            '{"action":"finish","verdict":"blocked","summary":[]}',
            "action_schema",
            "summary_type",
        ),
        ("action-size", " " * (16 * 1024 + 1), "action_json", "json_too_large"),
    ],
    ids=[
        "fenced",
        "syntax",
        "duplicate",
        "nonfinite",
        "null",
        "list",
        "unknown-fields",
        "missing-fields",
        "command-type",
        "command-empty",
        "command-length",
        "command-nul",
        "command-surrogate",
        "verdict",
        "summary-type",
        "content-size",
    ],
)
def test_rejected_action_keeps_specific_diagnostic_and_usage(
    controller, model_exchange, case_id, content, stage, code
):
    exchange = model_exchange(case_id, diagnostic_envelope(content))
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    assert caught.value.status == "FAIL"
    assert caught.value.stage == stage and caught.value.code == code
    diagnostic = checked_diagnostic(exchange, stage, code)
    assert diagnostic["validation"]["status"] == "REJECTED"
    assert diagnostic["metadata"]["usage"]["prompt_tokens"] == 7
    if code == "json_syntax":
        location = diagnostic["validation"]["location"]
        assert location["scope"] == "action_json"
        assert type(location["character_offset"]) is int
        assert location["character_offset"] >= 0
        assert type(location["line"]) is int and location["line"] >= 1
        assert type(location["column"]) is int and location["column"] >= 1
    if case_id == "action-fenced":
        assert diagnostic["snapshot"]["content"]["fence_present"] is True
    assert_no_fixture_text(exchange, "omit-unknown-key", "omit-value", "omit-summary")


@pytest.mark.parametrize(
    ("case_id", "raw", "code"),
    [
        ("envelope-syntax", b'{"usage":', "json_syntax"),
        (
            "envelope-duplicate",
            b'{"usage":{"prompt_tokens":1},"usage":{"prompt_tokens":2}}',
            "json_duplicate_key",
        ),
        ("envelope-nonfinite", b'{"usage":{"prompt_tokens":NaN}}', "json_nonfinite"),
        ("envelope-utf8", b"\xff", "json_encoding"),
        (
            "envelope-surrogate",
            b'{"usage":{"prompt_tokens":7},"unknown":"\\ud800"}',
            "json_encoding",
        ),
        ("envelope-nul", b"{}\x00", "json_nul"),
        ("envelope-nesting", None, "json_nesting"),
        (
            "envelope-decoder-exhaustion",
            b'{"synthetic_decoder_exhaustion":true}',
            "json_nesting",
        ),
    ],
    ids=[
        "syntax",
        "duplicate",
        "nonfinite",
        "utf8",
        "surrogate",
        "nul",
        "nesting",
        "decoder-exhaustion",
    ],
)
def test_invalid_envelope_is_not_reparsed_to_invent_usage(
    controller, model_exchange, monkeypatch, case_id, raw, code
):
    if case_id == "envelope-nesting":
        # Decoder limits vary by Python version; either decoding or shape must reject.
        depth = 10000
        assert 2 * depth + 1 <= 128 * 1024
        raw = b"[" * depth + b"0" + b"]" * depth
        assert len(raw) == 20001
    decoder_failures = []
    decoder_error = "omit-synthetic-decoder-recursion"
    if case_id == "envelope-decoder-exhaustion":
        original_loads = controller.json.loads

        def exhausting_loads(value, *args, **kwargs):
            # The json module is shared: request/diagnostic reads still use the real decoder.
            if value == raw and "object_pairs_hook" in kwargs:
                decoder_failures.append(True)
                raise RecursionError(decoder_error)
            return original_loads(value, *args, **kwargs)

        monkeypatch.setattr(controller.json, "loads", exhausting_loads)
    exchange = model_exchange(case_id, raw)
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    observed = (caught.value.stage, caught.value.code)
    if case_id == "envelope-nesting":
        assert observed in {
            ("envelope_json", "json_nesting"),
            ("envelope_shape", "envelope_object_required"),
        }
    else:
        assert observed == ("envelope_json", code)
    assert caught.value.status == "FAIL"
    diagnostic = checked_diagnostic(exchange, *observed)
    assert diagnostic["metadata"]["usage"] == "UNKNOWN"
    if case_id == "envelope-decoder-exhaustion":
        assert decoder_failures == [True]
        assert decoder_error not in str(caught.value)
        assert_no_fixture_text(exchange, decoder_error)


@pytest.mark.parametrize(
    ("case_id", "envelope", "code"),
    [
        ("envelope-null", None, "envelope_object_required"),
        ("envelope-list", [], "envelope_object_required"),
        ("choices-missing", {"usage": {"prompt_tokens": 7}}, "choices_missing"),
        ("choices-type", {"usage": {"prompt_tokens": 7}, "choices": {}}, "choices_type"),
        ("choices-empty", {"usage": {"prompt_tokens": 7}, "choices": []}, "choices_empty"),
        (
            "choice-type",
            {"usage": {"prompt_tokens": 7}, "choices": [None]},
            "choice_object_required",
        ),
        ("message-missing", {"usage": {"prompt_tokens": 7}, "choices": [{}]}, "message_missing"),
        (
            "message-type",
            {"usage": {"prompt_tokens": 7}, "choices": [{"message": "omit-message-text"}]},
            "message_object_required",
        ),
        (
            "content-missing",
            {"usage": {"prompt_tokens": 7}, "choices": [{"message": {}}]},
            "content_missing",
        ),
        (
            "content-type",
            {"usage": {"prompt_tokens": 7}, "choices": [{"message": {"content": 42}}]},
            "content_type",
        ),
    ],
    ids=[
        "null",
        "list",
        "missing-choices",
        "choices-object",
        "choices-empty",
        "choice-null",
        "missing-message",
        "message-string",
        "missing-content",
        "content-integer",
    ],
)
def test_envelope_shape_errors_keep_usage_when_strict_parse_succeeded(
    controller, model_exchange, case_id, envelope, code
):
    exchange = model_exchange(case_id, json.dumps(envelope).encode())
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    assert caught.value.stage == "envelope_shape" and caught.value.code == code
    diagnostic = checked_diagnostic(exchange, "envelope_shape", code)
    expected = {"prompt_tokens": 7} if isinstance(envelope, dict) else "UNKNOWN"
    assert diagnostic["metadata"]["usage"] == expected
    assert_no_fixture_text(exchange, "omit-message-text")


@pytest.mark.parametrize(
    "encoding",
    ["literal", "unicode", "base64", "base64-folded", "urlsafe", "hex", "hex-mixed", "url"],
)
def test_credential_echo_variants_never_become_action_or_saved_text(
    controller, model_exchange, encoding
):
    secret = "fixture-CREDENTIAL-Aa9+/=%not-a-real-key"
    hexadecimal = secret.encode().hex()
    first_hex_letter = next(
        index for index, character in enumerate(hexadecimal) if character in "abcdef"
    )
    mixed_hex = (
        hexadecimal[:first_hex_letter]
        + hexadecimal[first_hex_letter].upper()
        + hexadecimal[first_hex_letter + 1 :]
    )
    encoded = base64.b64encode(secret.encode()).decode()
    variants = {
        "literal": secret,
        "unicode": "".join(f"\\u{ord(character):04x}" for character in secret),
        "base64": encoded,
        "base64-folded": " \r\n".join(
            encoded[index : index + 8] for index in range(0, len(encoded), 8)
        ),
        "urlsafe": base64.urlsafe_b64encode(secret.encode()).decode(),
        "hex": hexadecimal,
        "hex-mixed": mixed_hex,
        "url": quote(secret, safe=""),
    }
    if encoding == "unicode":
        content = '{"action":"finish","verdict":"blocked","summary":"' + variants[encoding] + '"}'
    else:
        content = json.dumps(
            {"action": "finish", "verdict": "blocked", "summary": variants[encoding]}
        )
    exchange = model_exchange("credential-" + encoding, diagnostic_envelope(content))
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    assert caught.value.stage == "credential" and caught.value.code == "credential_echo"
    diagnostic = checked_diagnostic(exchange, "credential", "credential_echo")
    assert diagnostic["metadata"]["usage"]["prompt_tokens"] == 7
    assert_no_fixture_text(exchange, *variants.values())


def test_untrusted_metadata_is_projected_without_rejecting_public_action(model_exchange):
    secret = "fixture-CREDENTIAL-Aa9+/=%not-a-real-key"
    encoded = base64.b64encode(secret.encode()).decode()
    action = {"action": "finish", "verdict": "blocked", "summary": "omit-public-summary"}
    exchange = model_exchange(
        "unknown-metadata-echo",
        diagnostic_envelope(
            json.dumps(action),
            model=encoded,
            id=secret,
            usage={"prompt_tokens": 7, "unknown-counter": encoded},
            **{encoded: {"nested": secret}},
        ),
        headers={"x-request-id": encoded},
    )
    assert exchange.invoke() == action
    diagnostic = checked_diagnostic(exchange, "accepted", "ok")
    assert diagnostic["metadata"]["returned_model"] == "UNKNOWN_OR_REDACTED"
    assert diagnostic["metadata"]["usage"] == {"prompt_tokens": 7}
    assert_no_fixture_text(exchange, secret, encoded, "unknown-counter", "omit-public-summary")


def test_response_overflow_retains_incomplete_provenance_not_usage(controller, model_exchange):
    raw = diagnostic_envelope('{"action":"run","command":"true"}') + b" " * (128 * 1024)
    exchange = model_exchange("response-overflow", raw)
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    assert caught.value.status == "INCOMPLETE"
    diagnostic = checked_diagnostic(exchange, "response", "response_overflow")
    assert diagnostic["metadata"]["usage"] == "UNKNOWN"
    descriptor = json.loads(
        (exchange.evidence.root / "model/01-response.redacted.json").read_bytes()
    )
    assert descriptor["complete"] is False and descriptor["wire_total_known"] is False
    assert descriptor["observed_prefix_bytes"] == 128 * 1024


@pytest.mark.parametrize("failure", ["quota", "io"])
def test_diagnostic_write_failures_are_not_recast_as_model_validation_fail(
    controller, model_exchange, monkeypatch, failure
):
    exchange = model_exchange("evidence-" + failure, diagnostic_envelope("invalid JSON"))
    original_save = exchange.evidence.save

    def failed_save(name, raw, *, final=False):
        if name == "model/01-diagnostic.json":
            if failure == "io":
                raise OSError("CONTROL_FIXTURE_ONLY write failure")
            monkeypatch.setattr(
                controller, "EVIDENCE_LIMIT", exchange.evidence.total + 64 * 1024 + 1
            )
        return original_save(name, raw, final=final)

    monkeypatch.setattr(exchange.evidence, "save", failed_save)
    with pytest.raises((controller.StopCampaign, OSError)) as caught:
        exchange.invoke()
    if isinstance(caught.value, controller.StopCampaign):
        assert caught.value.status == "INCOMPLETE"
    else:
        assert failure == "io"
    assert len(exchange.calls) == 1 and exchange.budget.requests == 1
    assert exchange.budget.commands == 0 and exchange.messages == exchange.before
    exchange.summarize("evidence", "write_failure", "evidence", "write_failure")


@pytest.mark.parametrize(
    ("case_id", "key"),
    [
        ("key-newline", "fixture-key\nheader"),
        ("key-control", "fixture-key\x1fheader"),
        ("key-space", "fixture key"),
        ("key-unicode", "fixture-key-\u4e0d\u53ef\u4f20"),
        ("key-length", "fixture-key-" + "x" * 10000),
    ],
    ids=["newline", "control", "space", "non-ascii", "length"],
)
def test_invalid_bearer_credentials_are_rejected_before_admission(
    controller, model_exchange, case_id, key
):
    exchange = model_exchange(case_id, key=key, construct=False)
    with pytest.raises(controller.StopCampaign) as caught:
        exchange.build_adapter()
    assert caught.value.status == "INFRA_UNAVAILABLE"
    assert key not in str(caught.value)
    assert exchange.budget.requests == 0 and not exchange.calls
    assert exchange.budget.commands == 0 and exchange.messages == exchange.before
    assert not list(exchange.evidence.root.rglob("*.json"))
    exchange.summarize("pre_admission", "credential_rejected", "not_admitted", "no_model_request")


@pytest.mark.parametrize("failure", ["http", "timeout", "network"])
def test_transport_failures_have_safe_diagnostics_without_echoing_errors(
    controller, model_exchange, failure
):
    secret = "fixture-CREDENTIAL-Aa9+/=%not-a-real-key"

    class UnreadableErrorBody(io.BytesIO):
        def read(self, *_args, **_kwargs):
            raise AssertionError("HTTP error prose must not be read into diagnostics")

    errors = {
        "http": controller.urllib.error.HTTPError(
            "https://example.invalid/" + secret,
            401,
            "omit-http-error-prose-" + secret,
            {"authorization": secret},
            UnreadableErrorBody(secret.encode()),
        ),
        "timeout": TimeoutError("omit-timeout-error-prose-" + secret),
        "network": controller.urllib.error.URLError("omit-network-error-prose-" + secret),
    }
    code = {
        "http": "transport_http_error",
        "timeout": "transport_timeout",
        "network": "transport_network_error",
    }[failure]
    exchange = model_exchange("transport-" + failure, error=errors[failure])
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    assert caught.value.status == "INFRA_UNAVAILABLE"
    diagnostic = checked_diagnostic(exchange, "transport", code)
    assert diagnostic["metadata"]["usage"] == "UNKNOWN"
    if failure == "http":
        assert diagnostic["snapshot"]["http_status"] == 401
    assert_no_fixture_text(
        exchange,
        secret,
        "omit-http-error-prose",
        "omit-timeout-error-prose",
        "omit-network-error-prose",
    )


def test_existing_timer_is_not_cleared_when_admitted_request_stops(
    controller, model_exchange, monkeypatch
):
    exchange = model_exchange("transport-existing-timer")
    timer_changes = []
    monkeypatch.setattr(controller.signal, "getitimer", lambda *_args: (12.0, 0.0))
    monkeypatch.setattr(controller.signal, "setitimer", lambda *args: timer_changes.append(args))
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    assert caught.value.status == "INFRA_UNAVAILABLE"
    assert timer_changes == []
    diagnostic = checked_diagnostic(exchange, "transport", "transport_timer_active", open_calls=0)
    assert diagnostic["metadata"]["usage"] == "UNKNOWN"


def test_deadline_after_admission_keeps_original_stop_and_diagnostic(
    controller, model_exchange, monkeypatch
):
    exchange = model_exchange("transport-deadline-after-admission")
    original_save = exchange.evidence.save
    original_deadline = exchange.budget.deadline

    def expire_after_request(name, raw, *, final=False):
        result = original_save(name, raw, final=final)
        if name == "model/01-request.json":
            monkeypatch.setattr(exchange.budget, "clock", lambda: original_deadline)
        return result

    monkeypatch.setattr(exchange.evidence, "save", expire_after_request)
    with pytest.raises(controller.ModelValidationError) as caught:
        exchange.invoke()
    assert caught.value.status == "INCOMPLETE"
    assert exchange.budget.deadline == original_deadline
    diagnostic = checked_diagnostic(
        exchange,
        "transport",
        "transport_deadline_exhausted",
        open_calls=0,
        stop_status="INCOMPLETE",
    )
    assert diagnostic["metadata"]["usage"] == "UNKNOWN"
