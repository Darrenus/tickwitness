"""An order whose fees can exceed the starting cash is refused when it is frozen.

Every audit refuses an account below zero, but only after the run has used an attempt.
"""

import json
import shutil
import sys
from contextlib import contextmanager
from importlib.util import find_spec
from pathlib import Path

import pytest

from tickwitness.application import experiments, search_planning
from tickwitness.cli import main
from tickwitness.domain.research_contracts import queue_family, tagged_queue_protocol
from tickwitness.infrastructure.queue_replay import QueueSubprocessReplayAdapter

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
QUEUE = "queue-constraint-request.json"
DERIVED = {  # the requests of each declaration and the name of its identity
    "freeze-queue-family": ("queue-family-request.json", QUEUE, "family_id"),
    "freeze-tagged-queue": ("tagged-queue-request.json", QUEUE, "protocol_id"),
    "freeze-search-plan": ("assumption-request.json", "search-grid-request.json", "plan_id"),
}
LATER = {  # the commands that run and inspect what was frozen
    "freeze-experiment": ("replay-protocol", "inspect-experiment"),
    "freeze-queue-family": ("run-queue-family", "inspect-queue-family"),
    "freeze-tagged-queue": ("run-tagged-queue-pair", "inspect-tagged-queue"),
    "freeze-search-plan": ("run-search-plan", "inspect-search-plan"),
}
ROOTS = {
    "import-events": "store",
    "freeze-experiment": "store registry",
    "replay-protocol": "store registry runs",
    "export-evidence": "store registry runs",
    "inspect-experiment": "store registry",
    "freeze-queue-family": "store registry families",
    "run-queue-family": "store families runs",
    "inspect-queue-family": "store families runs",
    "inspect-queue-run": "store families runs",
    "freeze-tagged-queue": "store registry",
    "run-tagged-queue-pair": "store registry ledger",
    "inspect-tagged-queue": "store registry ledger",
    "export-tagged-queue-pair": "store registry ledger",
    "freeze-search-plan": "store registry plans",
    "run-search-plan": "store registry plans runs",
    "inspect-search-plan": "store registry plans",
}


def command(root, capsys, name, *values):
    options = [f"--{place}={root / place}" for place in ROOTS.get(name, "").split()]
    if name.startswith(("import-", "freeze-")):
        options.append(f"--input-root={root / 'inputs'}")
    code = main([name, *values, *options])
    captured = capsys.readouterr()
    return code, json.loads(captured.out or captured.err)


def freeze_source(
    root, capsys, cash, *, data="queue-observations.jsonl", price="1.00", rate="0.01"
):
    """Freeze the shipped experiment with this cash: its order of two lots can cost 2 USD."""
    inputs = root / "inputs"
    shutil.copytree(EXAMPLES, inputs, ignore=shutil.ignore_patterns("*.py"), dirs_exist_ok=True)
    request = json.loads((inputs / "experiment-request.json").read_bytes())
    request["replay_spec"]["account"]["starting_cash"] = cash
    request["replay_spec"]["instrument"]["price_increment"] = price
    request["replay_spec"]["fees"]["maker_rate"] = rate
    (inputs / "experiment-request.json").write_text(json.dumps(request))
    development, confirmation = (
        command(root, capsys, "import-events", name)[1]["dataset_id"]
        for name in (data, "replay-confirmation.jsonl")
    )
    return command(
        root,
        capsys,
        "freeze-experiment",
        "experiment-request.json",
        f"--development-dataset={development}",
        f"--confirmation-dataset={confirmation}",
    )


@contextmanager
def earlier_version(monkeypatch):
    """Freeze without this rule, like the versions before it."""
    with monkeypatch.context() as patch:
        for module in (experiments, search_planning, queue_family, tagged_queue_protocol):
            patch.setattr(module, "refuse_uncovered_fees", lambda _prepared: None)
        yield


@pytest.fixture
def older(tmp_path, capsys, monkeypatch):
    """One declaration of every kind, all with 1 USD for an order that can cost 2 USD."""
    with earlier_version(monkeypatch):
        frozen = {"freeze-experiment": freeze_source(tmp_path, capsys, "1.00")[1]["protocol_id"]}
        for freeze, (*requests, identity) in DERIVED.items():
            source = frozen["freeze-experiment"]
            code, record = command(tmp_path, capsys, freeze, source, *requests)
            assert code == 0, record
            frozen[freeze] = record[identity]
    return frozen


def test_an_experiment_is_refused_before_its_registry_exists(tmp_path, capsys):
    code, refused = freeze_source(tmp_path, capsys, "1.99")
    assert (code, refused["error"]["code"]) == (2, "invalid_replay")
    assert refused["error"]["message"] == (
        "Fees can reach 2.00 USD, more than the starting cash of 1.99 USD"
    )
    assert not (tmp_path / "registry").exists()
    assert freeze_source(tmp_path, capsys, "2.00")[0] == 0


@pytest.mark.parametrize("freeze", DERIVED)
def test_nothing_new_is_derived_from_an_older_protocol(tmp_path, capsys, monkeypatch, freeze):
    with earlier_version(monkeypatch):
        source = freeze_source(tmp_path, capsys, "1.00")[1]["protocol_id"]
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    code, refused = command(tmp_path, capsys, freeze, source, *DERIVED[freeze][:2])
    assert code == 2
    assert refused["error"]["message"].endswith(
        "Fees can reach 2.00 USD, more than the starting cash of 1.00 USD"
    )
    assert {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()} == before


@pytest.mark.parametrize("freeze", LATER)
def test_an_older_declaration_can_still_be_run_and_inspected(tmp_path, capsys, older, freeze):
    run, inspect = LATER[freeze]
    missing = f"--engine-python={tmp_path / 'missing'}"
    assert command(tmp_path, capsys, run, older[freeze], missing)[0] == 6  # only the engine
    assert command(tmp_path, capsys, inspect, older[freeze])[0] == 0


def test_an_older_family_still_gives_evidence(
    tmp_path, capsys, older, monkeypatch, queue_result_factory
):
    """One model fills one lot, the other none: 1 USD is enough for what really happens."""
    monkeypatch.setattr(
        QueueSubprocessReplayAdapter, "run", lambda _self, request: queue_result_factory(request)
    )
    code, pair = command(tmp_path, capsys, "run-queue-family", older["freeze-queue-family"])
    assert (code, pair["status"]) == (0, "completed"), pair
    assert [run["evaluation"]["actual_commission"] for run in pair["runs"]] == ["1", "0"]
    for run in pair["runs"]:
        assert command(tmp_path, capsys, "inspect-queue-run", run["run_id"])[0] == 0


native = pytest.mark.skipif(
    find_spec("nautilus_trader") is None, reason="optional Nautilus extra absent"
)


@native
@pytest.mark.parametrize(
    "price,rate,least,charged",
    [
        pytest.param("1.00", "0.01", "2.00", "2", id="the account ends at zero"),
        pytest.param("0.01", "0.006", "0.04", "0.02", id="0.006 is charged as 0.01"),
    ],
)
def test_the_least_cash_is_enough_for_the_real_engine(
    tmp_path, capsys, price, rate, least, charged
):
    """Both lots of this order fill, each by its own trade."""
    order = {"data": "replay-partials.jsonl", "price": price, "rate": rate}
    code, frozen = freeze_source(tmp_path, capsys, least, **order)
    assert code == 0, frozen
    engine = f"--engine-python={sys.executable}"
    code, run = command(tmp_path, capsys, "replay-protocol", frozen["protocol_id"], engine)
    assert code == 0, run
    assert run["evaluation"]["replay_evaluation"]["ledger"]["actual_commission"] == charged
    package = str(tmp_path / "evidence")
    assert command(tmp_path, capsys, "export-evidence", run["run_id"], package)[0] == 0
    assert command(tmp_path, capsys, "verify-evidence", package)[0] == 0


@native
def test_a_tagged_pair_may_use_up_the_whole_cash(tmp_path, capsys):
    source = freeze_source(tmp_path, capsys, "2.00")[1]["protocol_id"]
    *requests, identity = DERIVED["freeze-tagged-queue"]
    frozen = command(tmp_path, capsys, "freeze-tagged-queue", source, *requests)[1][identity]
    engine = f"--engine-python={sys.executable}"
    code, pair = command(tmp_path, capsys, "run-tagged-queue-pair", frozen, engine)
    assert (code, pair["status"]) == (0, "completed"), pair
    assert [run["evaluation"]["actual_commission"] for run in pair["runs"]] == ["2", "0"]
    package = tmp_path / "pair"
    runs = [run["run_id"] for run in pair["runs"]]
    output = f"--output={package}"
    assert command(tmp_path, capsys, "export-tagged-queue-pair", *runs, output)[0] == 0
    assert command(tmp_path, capsys, "verify-tagged-queue-pair", str(package))[0] == 0
