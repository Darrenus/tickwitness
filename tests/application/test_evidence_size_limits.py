"""Data that no evidence bundle could hold is refused before a run spends anything on it."""

import json
import shutil
from pathlib import Path

import pytest
from test_bounded_search import request as budget_request
from test_research import snapshot
from test_search_execution import forbidden, inspect, prepare, run
from test_search_planning import freeze as freeze_plan
from test_tagged_queue_execution import EXAMPLES, tagged_app

from tickwitness.application.data_access import DataAccessError, read_accepted_events
from tickwitness.application.datasets import import_events
from tickwitness.application.experiments import run_experiment
from tickwitness.application.tagged_queue_execution import freeze_tagged_queue
from tickwitness.cli import main
from tickwitness.domain.data_evidence.events import (
    EVIDENCE_BYTES,
    DataValidationError,
    ValidationLimits,
    normalize_events,
)
from tickwitness.domain.evidence.run_records import canonical
from tickwitness.domain.research_contracts.protocols import ProtocolValidationError
from tickwitness.domain.research_contracts.tagged_queue_protocol import (
    TAGGED_POLICY_IDS,
    TaggedQueueValidationError,
)
from tickwitness.domain.search.plans import SearchPlanValidationError
from tickwitness.infrastructure.local_dataset_store import DatasetStoreError, LocalDatasetStore

__all__ = ["tagged_app"]


def sizes(case, dataset_id):
    objects = case.data.get(dataset_id).manifest["objects"]
    return {role: objects[role]["size_bytes"] for role in EVIDENCE_BYTES}


def command(capsys, *arguments):
    code = main([str(value) for value in arguments])
    captured = capsys.readouterr()
    return code, json.loads(captured.out or captured.err)


def test_a_raw_file_above_the_evidence_limit_is_imported_but_not_frozen(tmp_path, capsys):
    """Padding makes the raw file too large; its normalized form is small."""
    raw = b"".join(snapshot(capture).rstrip().ljust(60_000) + b"\n" for capture in range(1, 141))
    assert EVIDENCE_BYTES["raw"] < len(raw) < 2 * EVIDENCE_BYTES["raw"]
    (tmp_path / "large.jsonl").write_bytes(raw)
    (tmp_path / "later.jsonl").write_bytes(snapshot(1_000))
    shutil.copyfile(EXAMPLES / "experiment-request.json", tmp_path / "experiment-request.json")
    options = ["--input-root", tmp_path, "--store", tmp_path / "data"]
    code, large = command(
        capsys, "import-events", "large.jsonl", *options, "--max-bytes", 2 * EVIDENCE_BYTES["raw"]
    )
    assert code == 0 and large["report"]["quality_status"] == "accepted"
    code, later = command(capsys, "import-events", "later.jsonl", *options)
    assert code == 0

    code, refused = command(
        capsys,
        "freeze-experiment",
        "experiment-request.json",
        "--development-dataset",
        large["dataset_id"],
        "--confirmation-dataset",
        later["dataset_id"],
        *options,
        "--registry",
        tmp_path / "registry",
    )
    assert (code, refused["error"]["code"]) == (2, "invalid_protocol")
    assert f"raw content has {len(raw)} bytes" in refused["error"]["message"]
    assert not (tmp_path / "registry").exists()


@pytest.mark.parametrize("role", sorted(EVIDENCE_BYTES))
def test_a_run_refuses_oversized_data_before_it_reserves_an_attempt(
    experiment_case, monkeypatch, role
):
    case = experiment_case
    size = sizes(case, case.development)[role]
    monkeypatch.setitem(EVIDENCE_BYTES, role, size - 1)

    def forbidden(*_arguments):
        raise AssertionError("Oversized data must not reach the ledger or an engine")

    with pytest.raises(ProtocolValidationError, match=f"{role} content has {size} bytes"):
        run_experiment(
            case.frozen.protocol_id,
            split="development",
            registry_factory=lambda: case.registry,
            datasets_factory=lambda: case.data,
            ledger_factory=forbidden,
            engine_factory=forbidden,
        )
    assert not (case.root / "runs").exists()


@pytest.mark.parametrize("role", ["raw", "report"])
def test_a_plan_and_a_tagged_pair_are_not_frozen_for_oversized_data(
    experiment_case, tagged_app, monkeypatch, role
):
    case, tagged = experiment_case, tagged_app  # both use one directory and one registry
    with monkeypatch.context() as patch:
        patch.setitem(EVIDENCE_BYTES, role, sizes(case, case.development)[role] - 1)
        with pytest.raises(SearchPlanValidationError, match=f"{role} content has"):
            freeze_plan(case)
    assert not (case.root / "plans").exists()

    source = tagged.protocol.source_protocol
    development = source.document["datasets"]["development"]
    monkeypatch.setitem(EVIDENCE_BYTES, role, sizes(tagged, development)[role] - 1)
    with pytest.raises(TaggedQueueValidationError, match=f"{role} content has"):
        freeze_tagged_queue(
            source.protocol_id,
            canonical(json.loads((EXAMPLES / "tagged-queue-request.json").read_bytes())),
            (EXAMPLES / "queue-constraint-request.json").read_bytes(),
            split="development",
            registry_factory=lambda: case.registry,
            datasets_factory=lambda: tagged.data,
            protocols_factory=lambda: pytest.fail("Nothing may be frozen"),
        )


@pytest.mark.parametrize("kind", ["plan", "bounded plan", "tagged pair", "tagged model"])
def test_an_older_declaration_for_oversized_data_spends_no_attempt(
    experiment_case, tagged_app, monkeypatch, capsys, kind
):
    """Older versions froze it without this limit; its runs could not be exported either."""
    case, root = experiment_case, experiment_case.root
    where = ["--store", root / "data", "--registry", root / "registry"]
    plans = ["--plans", root / "plans"]
    if "plan" in kind:
        declared, code = prepare(case), "invalid_search_plan"
        inspection = ["inspect-search-plan", declared, *where, *plans]
        command_line = ["run-search-plan", declared, *where, *plans, "--runs", root / "runs"]
        if kind == "bounded plan":
            (root / "budget.json").write_bytes(budget_request())
            command_line[0] = "run-bounded-search-plan"
            command_line[2:2] = ["budget.json", "--input-root", root]
    else:
        declared, code = tagged_app.protocol.protocol_id, "invalid_protocol"
        inspection = ["inspect-tagged-queue", declared, *where, "--ledger", root / "ledger"]
        command_line = ["run-tagged-queue-pair", declared, *where, "--ledger", root / "ledger"]
        if kind == "tagged model":
            command_line[0] = "run-tagged-queue-model"
            command_line.insert(2, TAGGED_POLICY_IDS[0])
    monkeypatch.setitem(EVIDENCE_BYTES, "raw", 1)
    exit_code, refused = command(capsys, *command_line, "--engine-python", root / "no-engine")
    assert (exit_code, refused["error"]["code"]) == (2, code), refused
    assert "raw content has" in refused["error"]["message"]
    records = [path for name in ("runs", "ledger") for path in (root / name).rglob("*.json")]
    assert not records
    assert command(capsys, *inspection)[0] == 0


def test_a_finished_campaign_for_oversized_data_is_still_reported(experiment_case, monkeypatch):
    case = experiment_case
    plan_id = prepare(case)
    report = run(case, plan_id)
    assert report["status"] == "completed"
    monkeypatch.setitem(EVIDENCE_BYTES, "raw", 1)
    assert run(case, plan_id, engine_factory=forbidden, nonce_factory=forbidden) == report
    assert inspect(case, plan_id) == report


def test_oversized_normalized_data_is_an_input_limit_and_not_a_damaged_store(
    experiment_case, monkeypatch
):
    case = experiment_case
    size = sizes(case, case.development)["normalized"]
    monkeypatch.setitem(EVIDENCE_BYTES, "normalized", size - 1)
    with pytest.raises(DataAccessError, match=f"at most {size - 1}"):
        read_accepted_events(case.development, case.data)
    # The export of an older run still says which part does not fit.
    with pytest.raises(DatasetStoreError, match="normalized evidence exceeds its byte limit"):
        case.data.read_artifacts(case.development)


def test_reading_without_evidence_accepts_a_large_raw_file(experiment_case, monkeypatch):
    case = experiment_case
    for role in ("raw", "report"):
        monkeypatch.setitem(EVIDENCE_BYTES, role, 1)
    assert read_accepted_events(case.development, case.data)
    with pytest.raises(DataAccessError, match="raw content has"):
        read_accepted_events(case.development, case.data, for_evidence=True)


def test_an_omitted_final_newline_counts_towards_the_limit_of_an_import(tmp_path: Path):
    """Normalization writes that newline, so the sealed data would pass the limit by one byte."""
    complete = canonical(json.loads(snapshot(1))) + b"\n"
    exact = ValidationLimits(max_bytes=len(complete))
    for raw in (complete, complete[:-1]):
        assert normalize_events(raw, exact).normalized_bytes == complete
    short = ValidationLimits(max_bytes=len(complete) - 1)
    for raw in (complete, complete[:-1]):
        with pytest.raises(DataValidationError, match="exceeds max_bytes"):
            import_events(raw, lambda: LocalDatasetStore(tmp_path / "data"), limits=short)
    assert not (tmp_path / "data").exists()
    # A raw file of exactly the limit may already be sealed: its evidence must stay verifiable.
    assert normalize_events(complete[:-1], short).normalized_bytes == complete
