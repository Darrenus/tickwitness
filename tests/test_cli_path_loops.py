"""A path argument that runs in a circle is refused with a JSON error, never a traceback.

`Path.resolve()` raises RuntimeError for such a path on Python 3.12 only; later versions
return it, and the command then refuses it when it opens the file.
"""

import json

import pytest
from test_alpha_cli import export_arguments, export_kit, qualify_arguments
from test_alpha_reproduction_runner import arguments as runner_arguments
from test_alpha_reproduction_runner import load_runner
from test_reduction_cli import _args as reduction_arguments
from test_reduction_cli import _request as reduction_request

from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import canonical


@pytest.fixture
def loop(tmp_path):
    path = tmp_path / "loop"
    path.symlink_to(path)
    return path


def command(kind, tmp_path, loop, capsys):
    if kind == "alpha output":
        _kit, arguments = export_arguments(tmp_path)
        arguments[arguments.index("--output") + 1] = str(loop / "kit")
    elif kind == "alpha probe":
        kit, kit_id = export_kit(tmp_path, capsys)
        arguments = qualify_arguments(kit, kit_id, loop / "probe")
    elif kind == "alpha kit":
        arguments = qualify_arguments(loop, "a" * 64, tmp_path / "probe")
    elif kind == "evidence output":
        arguments = ["export-search-evidence", "a" * 64, "--expected-report-id", "b" * 64]
        for name in ("plans", "store", "registry", "runs", "finding-registry"):
            arguments += ["--" + name, str(tmp_path / name)]
        arguments += ["--output", str(loop / "bundle")]
    else:
        inputs = tmp_path / "inputs"
        inputs.mkdir()
        (inputs / "source").symlink_to(inputs / "source")
        (inputs / "request.json").write_bytes(canonical(reduction_request()))
        arguments = reduction_arguments(tmp_path)
    return arguments


@pytest.mark.parametrize(
    "kind", ["alpha output", "alpha probe", "alpha kit", "evidence output", "reduction source"]
)
def test_commands_refuse_a_path_loop_with_a_typed_error(tmp_path, loop, capsys, kind):
    arguments = command(kind, tmp_path, loop, capsys)
    before = sorted(tmp_path.rglob("*"))
    assert main(arguments) in (2, 3)
    refusal = capsys.readouterr()
    assert refusal.out == ""
    assert json.loads(refusal.err)["error"]["code"]
    assert sorted(tmp_path.rglob("*")) == before


def test_the_participant_runner_refuses_a_path_loop_with_its_own_error(tmp_path, loop, capsys):
    run = load_runner()
    assert run(runner_arguments(tmp_path / "kit", "a" * 64, loop / "submission")) == 3
    refusal = capsys.readouterr()
    assert refusal.out == ""
    assert json.loads(refusal.err)["error"]["code"] == "alpha_submission_io_failure"
