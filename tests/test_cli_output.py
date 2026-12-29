"""What the commands print does not depend on the terminal, the kind of record or a mistyped ID."""

import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from test_queue_run_failures import FAMILY, TAGGED, freeze

from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import canonical
from tickwitness.infrastructure.attempt_ledger import LocalAttemptLedger

EXAMPLES = Path(__file__).parents[1] / "examples"
SNAPSHOT = {
    "schema_version": 1,
    "type": "snapshot",
    "source": "synthetic",
    "instrument": "合成é-USD",
    "session": "output-test",
    "capture_seq": 1,
    "event_time_ns": 1,
    "receive_time_ns": 1,
    "last_sequence": 1,
    "bids": [[99, 5]],
    "asks": [[101, 5]],
}


@pytest.mark.parametrize("encoding", ["utf-8", "gbk", "latin-1", "ascii"])
def test_a_receipt_is_utf8_whatever_the_terminal_uses(tmp_path, encoding):
    (tmp_path / "events.jsonl").write_bytes(canonical(SNAPSHOT) + b"\n")
    entry = "import sys; from tickwitness.cli import main; sys.exit(main(sys.argv[1:]))"

    def run(*arguments):
        done = subprocess.run(
            [sys.executable, "-c", entry, *arguments, "--store", str(tmp_path / "data")],
            env={**os.environ, "PYTHONIOENCODING": encoding},
            capture_output=True,
            timeout=60,
            check=False,
        )
        assert (done.returncode, done.stderr) == (0, b"")
        return done.stdout

    printed = run("import-events", "events.jsonl", "--input-root", str(tmp_path))
    receipt = json.loads(printed.decode("utf-8"))
    assert printed == canonical(receipt) + b"\n"
    assert receipt["report"]["book_epochs"][0]["stream"]["instrument"] == "合成é-USD"
    inspected = json.loads(run("inspect-dataset", receipt["dataset_id"]).decode("utf-8"))
    assert inspected["report"] == receipt["report"]


def test_a_text_stream_in_place_of_stdout_still_gets_the_receipt(tmp_path):
    """Such a stream, unlike a terminal or a file, has no byte buffer."""
    (tmp_path / "events.jsonl").write_bytes(canonical(SNAPSHOT) + b"\n")
    text = io.StringIO()
    with redirect_stdout(text):
        code = main(
            [
                "import-events",
                "events.jsonl",
                "--input-root",
                str(tmp_path),
                "--store",
                str(tmp_path / "data"),
            ]
        )
    assert code == 0 and text.getvalue().endswith("}\n")
    receipt = json.loads(text.getvalue())
    assert receipt["report"]["book_epochs"][0]["stream"]["instrument"] == "合成é-USD"


def undelivered(fault, *command):
    """Run a command whose standard output cannot take its result."""
    if fault == "full disk":
        if not os.path.exists("/dev/full"):
            pytest.skip("Needs a device that is always full")
        output = os.open("/dev/full", os.O_WRONLY)
    else:
        reader, output = os.pipe()
        os.close(reader)
    entry = "from tickwitness.cli import main; raise SystemExit(main())"
    start = ["sh", "-c", 'exec "$@" >&-', "sh"] if fault == "closed stdout" else []
    try:
        done = subprocess.run(
            [*start, sys.executable, "-c", entry, *command],
            stdout=output,
            stderr=subprocess.PIPE,
            timeout=60,
            check=False,
        )
    finally:
        os.close(output)
    failure = json.loads(done.stderr)["error"]
    assert (done.returncode, failure["code"]) == (3, "io_failure")
    assert failure["message"].startswith("The command finished, but its result could not")


@pytest.mark.parametrize("id_only", [False, True])
@pytest.mark.parametrize("fault", ["full disk", "closed pipe", "closed stdout"])
def test_a_receipt_that_cannot_be_written_is_a_storage_error(tmp_path, fault, id_only):
    """Python found out at its own end and returned 120, or it dropped the receipt and said 0."""
    (tmp_path / "events.jsonl").write_bytes(canonical(SNAPSHOT) + b"\n")
    command = ["import-events", "events.jsonl", "--input-root", str(tmp_path)]
    command += ["--store", str(tmp_path / "data"), *(["--id-only"] if id_only else [])]
    undelivered(fault, *command)


@pytest.mark.parametrize(
    ("command", "fixture", "options"),
    [
        ("inspect-spot-cash", "spot-cash.synthetic.json", []),
        ("inspect-spot-preflight", "spot-preflight.synthetic.json", []),
        ("map-synthetic-spot", "spot-source-mapping.synthetic.json", []),
        (
            "query-synthetic-spot",
            "spot-prefix-query.synthetic.json",
            ["--carrier-prefix", "4", "--utc-ceiling-ns", "400"],
        ),
    ],
)
def test_a_spot_result_that_cannot_be_written_is_a_storage_error(command, fixture, options):
    undelivered("closed pipe", command, fixture, "--input-root", str(EXAMPLES), *options)


@pytest.mark.parametrize("unbuffered", ["", "1"])
def test_a_result_that_fits_only_in_part_is_a_storage_error(tmp_path, unbuffered):
    """With PYTHONUNBUFFERED=1 the file ended in the middle and the exit status was 0."""
    room = "import resource; resource.setrlimit(resource.RLIMIT_FSIZE, (100, 100)); "
    entry = room + "from tickwitness.cli import main; raise SystemExit(main())"
    command = ["inspect-spot-cash", "spot-cash.synthetic.json", "--input-root", str(EXAMPLES)]
    with (tmp_path / "result.json").open("wb") as output:
        done = subprocess.run(
            [sys.executable, "-B", "-c", entry, *command],
            stdout=output,
            stderr=subprocess.PIPE,
            env={**os.environ, "PYTHONUNBUFFERED": unbuffered},
            timeout=60,
            check=False,
        )
    assert (tmp_path / "result.json").stat().st_size == 100
    assert done.returncode == 3
    assert json.loads(done.stderr)["error"]["code"] == "io_failure"


@pytest.mark.parametrize("command", [["inspect-dataset"], ["inspect-protocol", "--registry", "x"]])
def test_a_refusal_that_nobody_can_read_keeps_its_exit_status(tmp_path, command):
    """The failed write replaced the refusal: the status was 1 instead of 4."""
    reader, writer = os.pipe()
    os.close(reader)
    command = [command[0], "a" * 64, "--store", str(tmp_path / "missing"), *command[1:]]
    entry = "from tickwitness.cli import main; raise SystemExit(main())"
    try:
        done = subprocess.run(
            [sys.executable, "-c", entry, *command], stderr=writer, timeout=60, check=False
        )
    finally:
        os.close(writer)
    assert done.returncode == 4


@pytest.mark.parametrize("malformed", ["abc", "A" * 64, "a" * 65, ""])
def test_a_malformed_attempt_id_is_invalid_input(tmp_path, capsys, malformed):
    LocalAttemptLedger(tmp_path / "runs")
    command = ["inspect-scenario-attempt", malformed, "--runs", str(tmp_path / "runs")]
    assert main(command) == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert json.loads(captured.err)["error"]["message"].startswith("Identity must be")


@pytest.mark.parametrize("kind", [FAMILY, TAGGED], ids=["family", "tagged"])
@pytest.mark.parametrize("name", ["inspect-attempt", "inspect-scenario-attempt"])
def test_an_attempt_with_a_large_record_can_be_inspected(tmp_path, capsys, kind, name):
    """The record of a queue attempt repeats all checkpoints of its frozen protocol."""
    owner, options = freeze(tmp_path, capsys, kind, extra=200)
    _pair, single, _inspect, policy = kind
    assert main([single, owner, policy, *options, "--engine-python", "/nonexistent/python"]) == 6
    attempt_id = json.loads(capsys.readouterr().err)["error"]["attempt_id"]
    raw = LocalAttemptLedger(tmp_path / "ledger", create=False).get_outcome(attempt_id)
    assert len(raw) > 16 * 1024

    assert main([name, attempt_id, "--runs", str(tmp_path / "ledger")]) == 0
    state = json.loads(capsys.readouterr().out)
    assert state["state"] == "finalized" and state["outcome"] == json.loads(raw)
