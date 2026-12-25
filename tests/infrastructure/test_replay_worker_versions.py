"""A worker of another TickWitness version, or none at all, is unavailable and never accepted."""

import json
import re
import subprocess
import sys
import venv
from importlib.metadata import version

import pytest
from test_subprocess_replay import fake_interpreter, replay_input

from tickwitness.domain.replay._validation import ReplayResultLimitError, canonical_result
from tickwitness.domain.replay.specs import ReplayValidationError
from tickwitness.infrastructure import nautilus_replay, subprocess_replay
from tickwitness.infrastructure.nautilus_replay import NautilusReplayAdapter, ReplayEngineError
from tickwitness.infrastructure.subprocess_replay import (
    ReplayProcessError,
    SubprocessReplayAdapter,
    worker_document,
    worker_request,
)

WORKERS = ("replay_worker", "_queue_worker", "_tagged_queue_worker")


def run(tmp_path, body):
    with pytest.raises(ReplayProcessError) as caught:
        SubprocessReplayAdapter(python_executable=fake_interpreter(tmp_path, body)).run(
            replay_input()
        )
    return caught.value.code, caught.value.exit_code, str(caught.value)


def start_worker(module, raw):
    done = subprocess.run(
        [sys.executable, "-m", f"tickwitness.infrastructure.{module}"],
        input=raw,
        capture_output=True,
        timeout=60,
        check=False,
    )
    return done.returncode, json.loads(done.stderr)["error"]


def test_a_request_names_the_version_of_its_sender():
    raw = worker_request({"text": "合成"})
    assert raw == f'tickwitness {version("tickwitness")}\n{{"text":"合成"}}'.encode()
    assert worker_document(raw) == '{"text":"合成"}'.encode()


@pytest.mark.parametrize("module", WORKERS)
@pytest.mark.parametrize("first", [b"tickwitness 0.1.0a1\n", b"tickwitness\n", b"", b"\n"])
def test_a_worker_refuses_a_request_of_another_version(module, first):
    code, error = start_worker(module, first + b"{}")
    assert (code, error["code"]) == (6, "engine_unavailable")
    assert "another TickWitness version: " + version("tickwitness") in error["message"]


@pytest.mark.parametrize("module", WORKERS)
def test_a_worker_reads_a_request_of_its_own_version(module):
    code, error = start_worker(module, worker_request({}))
    assert (code, error["code"]) == (2, "invalid_replay")


@pytest.mark.parametrize(
    "message", ["Worker request is invalid JSON", "Invalid bounded UTF-8 JSON"]
)
def test_a_worker_from_before_the_version_line_is_unavailable(tmp_path, message):
    """Such a worker reads the version line as broken JSON; its reply must not blame the data."""
    reply = json.dumps({"error": {"code": "invalid_replay", "message": message}})
    body = f"import sys\nsys.stdin.buffer.read()\nprint({reply!r}, file=sys.stderr)\nsys.exit(2)\n"
    assert run(tmp_path, body) == (
        "engine_unavailable",
        6,
        "The engine environment has another TickWitness version",
    )


def test_an_environment_without_tickwitness_is_unavailable(tmp_path):
    venv.EnvBuilder(with_pip=False, symlinks=True).create(tmp_path / "empty")
    with pytest.raises(ReplayProcessError, match="cannot import its worker") as caught:
        SubprocessReplayAdapter(python_executable=tmp_path / "empty" / "bin" / "python").run(
            replay_input()
        )
    assert (caught.value.code, caught.value.exit_code) == ("engine_unavailable", 6)


def test_any_other_silent_exit_stays_an_engine_failure(tmp_path):
    assert run(tmp_path, "import sys\nsys.exit(1)\n") == (
        "engine_failure",
        7,
        "Replay worker exited with status 1",
    )


def test_a_result_above_its_limit_is_named_as_an_output_limit(tmp_path, monkeypatch):
    """The limit used to be reported as an input that is too large, with a small input."""
    monkeypatch.setattr("tickwitness.domain.replay._validation.MAX_RESULT_BYTES", 10)
    with pytest.raises(ReplayResultLimitError, match="needs 15 bytes; at most 10 are supported"):
        canonical_result({"value": "abc"})

    def oversized(_prepared):
        raise ReplayResultLimitError("The replay result needs 11 bytes")

    monkeypatch.setattr(nautilus_replay.metadata, "version", lambda _name: "1.231.0")
    monkeypatch.setitem(
        sys.modules,
        "tickwitness.infrastructure._nautilus_native",
        type("Native", (), {"run_native": staticmethod(oversized)}),
    )
    with pytest.raises(ReplayEngineError, match="needs 11 bytes") as caught:
        NautilusReplayAdapter().run(replay_input())
    assert caught.value.code == "engine_output_limit"

    reply = json.dumps({"error": {"code": "engine_output_limit", "message": "needs 11 bytes"}})
    body = f"import sys\nprint({reply!r}, file=sys.stderr)\nsys.exit(7)\n"
    assert run(tmp_path, body) == ("engine_output_limit", 7, "needs 11 bytes")


def test_the_version_line_counts_towards_the_request_limit(monkeypatch):
    raw = worker_request({"value": 1})
    monkeypatch.setattr(subprocess_replay, "MAX_REQUEST_BYTES", len(raw))
    assert worker_request({"value": 1}) == raw
    with pytest.raises(ReplayValidationError, match=re.escape("exceeds its byte bound")):
        worker_request({"value": 10})
