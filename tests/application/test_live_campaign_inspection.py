"""Inspecting a healthy campaign while it runs is never an accusation of damage.

Threads only fix the interleaving. The coordinator, stores, ledger and command are real.
"""

import json
import threading

import pytest
from test_campaign_budget_cli import common
from test_search_execution import factories, prepare
from test_search_findings import execute
from test_search_findings import prepare as prepare_findings

from tickwitness.application.search_execution import run_search_plan
from tickwitness.cli import main
from tickwitness.infrastructure.attempt_ledger import LocalAttemptLedger
from tickwitness.infrastructure.campaign_budget_store import LocalCampaignBudgetStore
from tickwitness.infrastructure.campaign_resource_guard import CampaignResourceGuard
from tickwitness.infrastructure.search_campaign_store import LocalSearchCampaignStore

WAIT = 20


def inspect(command, case, plan_id, capsys):
    capsys.readouterr()
    code = main([command, plan_id, *common(case.root)])
    output = capsys.readouterr()
    return code, json.loads(output.out or output.err)


@pytest.mark.parametrize(
    "paused_before,reader_step",
    [
        # Slot and link appear after the slot scan, result and outcome after the captured
        # result read, intent and outcome after the intent read.
        ("reserve", (LocalAttemptLedger, "list_reservations")),
        ("engine", (LocalSearchCampaignStore, "get_result")),
        ("bind_intent", (LocalAttemptLedger, "get_intent")),
    ],
)
def test_a_running_campaign_gives_one_consistent_report(
    experiment_case, capsys, monkeypatch, paused_before, reader_step
):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    reader = threading.current_thread()
    paused, proceed, advanced = threading.Event(), threading.Event(), threading.Event()
    actual = LocalAttemptLedger(case.root / "runs")

    def pause(step):
        if step == paused_before:
            paused.set()
            assert proceed.wait(WAIT)

    class PausingLedger:
        def __getattr__(self, name):
            return getattr(actual, name)

        def reserve_with_nonce(self, owner, nonce):
            pause("reserve")
            return actual.reserve_with_nonce(owner, nonce)

        def bind_intent(self, *args, **kwargs):
            pause("bind_intent")
            return actual.bind_intent(*args, **kwargs)

    def engine(timeout):
        pause("engine")
        return case.engine_factory(timeout)

    finished = {}

    def coordinate():
        options = factories(case)
        options.update(ledger_factory=PausingLedger, engine_factory=engine)
        try:
            finished["report"] = run_search_plan(plan_id, **options)
        finally:
            advanced.set()

    writer = threading.Thread(target=coordinate, daemon=True)
    writer.start()
    assert paused.wait(WAIT)

    # The coordinator continues exactly after this one read of the inspector.
    owner, method = reader_step
    original = getattr(owner, method)

    def read_then_let_writer_continue(self, *args, **kwargs):
        value = original(self, *args, **kwargs)
        if threading.current_thread() is reader and not proceed.is_set():
            proceed.set()
            assert advanced.wait(WAIT)
        return value

    with monkeypatch.context() as interleaving:
        interleaving.setattr(owner, method, read_then_let_writer_continue)
        code, live = inspect("inspect-search-campaign", case, plan_id, capsys)
    writer.join(WAIT)
    assert finished["report"]["status"] == "completed"
    assert code == 0
    assert live["status"] == "unfinalized" or live == finished["report"]
    assert inspect("inspect-search-campaign", case, plan_id, capsys) == (0, finished["report"])


def test_an_unchanged_mismatch_is_still_refused_with_its_own_reason(experiment_case, capsys):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    assert run_search_plan(plan_id, **factories(case))["status"] == "completed"
    links = case.root / "runs" / "search-campaigns" / plan_id / "links"
    (link,) = links.iterdir()
    link.unlink()
    code, refusal = inspect("inspect-search-campaign", case, plan_id, capsys)
    assert code == 2 and "pre-execution link" in refusal["error"]["message"]


def test_an_admission_during_inspection_asks_for_another_read(experiment_case, capsys, monkeypatch):
    case = experiment_case
    plan_id, _authority = prepare_findings(case, values=[0, 1])
    reader = threading.current_thread()
    before_second, admit_second = threading.Event(), threading.Event()
    second_running, release = threading.Event(), threading.Event()
    calls = []

    def engine(timeout):
        calls.append(timeout)
        if len(calls) == 2:
            second_running.set()
            assert release.wait(WAIT)
        return case.engine_factory(timeout)

    original_admit = CampaignResourceGuard.admit

    def admit(self, ordinal):
        if ordinal == 2:
            before_second.set()
            assert admit_second.wait(WAIT)
        return original_admit(self, ordinal)

    monkeypatch.setattr(CampaignResourceGuard, "admit", admit)
    writer = threading.Thread(
        target=lambda: execute(case, plan_id, engine_factory=engine), daemon=True
    )
    writer.start()
    try:
        assert before_second.wait(WAIT)
        original_read = LocalSearchCampaignStore.get_campaign

        def let_writer_continue_then_read(self, identity):
            # The inspector has read the admissions and starts to audit the execution.
            if threading.current_thread() is reader and not admit_second.is_set():
                admit_second.set()
                assert second_running.wait(WAIT)
            return original_read(self, identity)

        with monkeypatch.context() as interleaving:
            interleaving.setattr(
                LocalSearchCampaignStore, "get_campaign", let_writer_continue_then_read
            )
            code, live = inspect("inspect-bounded-search-campaign", case, plan_id, capsys)
        assert len(LocalCampaignBudgetStore(case.root / "runs").get_allocations(plan_id)) == 2
    finally:
        admit_second.set()
        release.set()
        writer.join(WAIT)
    assert code == 2 and "changed during inspection; retry" in live["error"]["message"]
