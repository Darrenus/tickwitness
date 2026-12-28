"""Inspecting a healthy campaign while it runs is never an accusation of damage.

Threads only fix the interleaving. The coordinator, stores, ledger and command are real.
"""

import json
import threading
from contextlib import contextmanager

import pytest
from test_campaign_budget_cli import common
from test_reduction_execution import reduction_case as reduction_case
from test_reduction_search import OfflinePrefixEngine, freeze, run
from test_reduction_search import search_case as search_case
from test_search_execution import factories, prepare
from test_search_findings import execute
from test_search_findings import prepare as prepare_findings

from tickwitness.application.search_execution import run_search_plan
from tickwitness.cli import main
from tickwitness.infrastructure.attempt_ledger import LocalAttemptLedger
from tickwitness.infrastructure.campaign_budget_store import LocalCampaignBudgetStore
from tickwitness.infrastructure.campaign_resource_guard import CampaignResourceGuard
from tickwitness.infrastructure.reduction_campaign_store import LocalReductionCampaignStore
from tickwitness.infrastructure.search_campaign_store import LocalSearchCampaignStore

pytestmark = pytest.mark.usefixtures("evidence_verified_once")

WAIT = 60


class Interleaving:
    """The coordinator rests before one step and goes on right after one read of the inspector."""

    def __init__(self, paused_before):
        self.paused_before, self.reader = paused_before, threading.current_thread()
        self.paused, self.proceed, self.advanced = (threading.Event() for _ in range(3))

    def pause(self, step):
        if step == self.paused_before:
            self.paused.set()
            assert self.proceed.wait(WAIT)

    def ledger(self, actual):
        pause = self.pause

        class PausingLedger:
            def __getattr__(self, name):
                return getattr(actual, name)

            def reserve_with_nonce(self, owner, nonce):
                pause("reserve")
                return actual.reserve_with_nonce(owner, nonce)

            def bind_intent(self, *args, **kwargs):
                pause("bind_intent")
                return actual.bind_intent(*args, **kwargs)

        return PausingLedger()

    def engine(self, factory):
        def paused_engine(timeout):
            self.pause("engine")
            return factory(timeout)

        return paused_engine

    @contextmanager
    def coordinator(self, run):
        """Run it up to its pause; when the block ends, it has finished."""
        finished = {}

        def coordinate():
            try:
                finished["report"] = run()
            finally:
                self.advanced.set()

        writer = threading.Thread(target=coordinate, daemon=True)
        writer.start()
        assert self.paused.wait(WAIT)
        try:
            yield finished
        finally:
            self.proceed.set()
            writer.join(WAIT)

    def continue_after(self, monkeypatch, owner, method, *, when=lambda value: True):
        original = getattr(owner, method)

        def read_then_let_writer_continue(store, *args, **kwargs):
            value = original(store, *args, **kwargs)
            mine = threading.current_thread() is self.reader
            if mine and not self.proceed.is_set() and when(value):
                self.proceed.set()
                assert self.advanced.wait(WAIT)
            return value

        monkeypatch.setattr(owner, method, read_then_let_writer_continue)


def inspect(command, case, plan_id, capsys):
    capsys.readouterr()
    code = main([command, plan_id, *common(case.root)])
    output = capsys.readouterr()
    return code, json.loads(output.out or output.err)


@pytest.mark.parametrize(
    "paused_before,reader_step",
    [
        # Slot and link appear after the slot scan, result and outcome after the journal
        # was listed or the captured result was read, intent and outcome after the intent.
        ("reserve", (LocalAttemptLedger, "list_reservations")),
        ("engine", (LocalSearchCampaignStore, "check_tree")),
        ("engine", (LocalSearchCampaignStore, "get_result")),
        ("bind_intent", (LocalAttemptLedger, "get_intent")),
    ],
)
def test_a_running_campaign_gives_one_consistent_report(
    experiment_case, capsys, monkeypatch, paused_before, reader_step
):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    turn = Interleaving(paused_before)
    options = factories(case)
    options.update(
        ledger_factory=lambda: turn.ledger(LocalAttemptLedger(case.root / "runs")),
        engine_factory=turn.engine(case.engine_factory),
    )
    with turn.coordinator(lambda: run_search_plan(plan_id, **options)) as finished:
        with monkeypatch.context() as interleaving:
            turn.continue_after(interleaving, *reader_step)
            code, live = inspect("inspect-search-campaign", case, plan_id, capsys)
        assert turn.advanced.is_set()
    assert finished["report"]["status"] == "completed"
    assert code == 0, live["error"]
    # Its terminal record is younger than this report.
    assert live["status"] == "unfinalized"
    assert inspect("inspect-search-campaign", case, plan_id, capsys) == (0, finished["report"])


@pytest.mark.parametrize(
    "paused_before,reader_step",
    [
        ("engine", (LocalReductionCampaignStore, "check_tree")),
        ("reserve", (LocalAttemptLedger, "list_reservations")),
        ("bind_intent", (LocalAttemptLedger, "get_intent")),
    ],
)
def test_a_running_reduction_search_gives_one_consistent_report(
    search_case, capsys, monkeypatch, paused_before, reader_step
):
    value, listed = search_case, []
    plan_id = freeze(value, steps=1)["plan_id"]
    turn = Interleaving(paused_before)
    root = value.case.root
    command = ["inspect-reduction-search", plan_id, "--source-evidence", "portable-source"]
    command += ["--input-root", str(root), "--runs", str(root / "runs")]

    def inspect_reduction():
        capsys.readouterr()
        code = main(command)
        output = capsys.readouterr()
        return code, json.loads(output.out or output.err)

    def execute_search():
        return run(
            value,
            plan_id,
            ledger_factory=lambda: turn.ledger(value.ledger),
            engine_factory=turn.engine(lambda _timeout: OfflinePrefixEngine(value)),
        )

    original_list = LocalReductionCampaignStore.check_tree

    def list_journal(store, *args):
        if threading.current_thread() is turn.reader:
            listed.append(True)
        return original_list(store, *args)

    with turn.coordinator(execute_search) as finished:
        with monkeypatch.context() as interleaving:
            interleaving.setattr(LocalReductionCampaignStore, "check_tree", list_journal)
            # Earlier reads belong to the source, whose own attempts have an intent.
            turn.continue_after(
                interleaving,
                *reader_step,
                when=lambda found: bool(listed) and (paused_before != "bind_intent" or not found),
            )
            code, live = inspect_reduction()
        assert turn.advanced.is_set()
    assert finished["report"]["stop_reason"] == "step_limit"
    assert code == 0, live["error"]
    assert live["status"] == "UNFINALIZED"
    assert inspect_reduction() == (0, finished["report"])


def test_an_unchanged_mismatch_is_still_refused_with_its_own_reason(experiment_case, capsys):
    case = experiment_case
    plan_id = prepare(case, values=[0])
    assert run_search_plan(plan_id, **factories(case))["status"] == "completed"
    links = case.root / "runs" / "search-campaigns" / plan_id / "links"
    (link,) = links.iterdir()
    link.unlink()
    code, refusal = inspect("inspect-search-campaign", case, plan_id, capsys)
    assert code == 2 and "pre-execution link" in refusal["error"]["message"]


@pytest.mark.parametrize(
    "reader_step,dispatched",
    [
        # The next candidate starts before or after the inspector lists the inner journal.
        ((LocalSearchCampaignStore, "get_campaign"), 2),
        ((LocalAttemptLedger, "list_reservations"), 1),
    ],
)
def test_an_admission_during_inspection_does_not_end_it(
    experiment_case, capsys, monkeypatch, reader_step, dispatched
):
    """Each finished candidate is audited again, so in a long campaign every read meets one."""
    case = experiment_case
    plan_id, _authority = prepare_findings(case, values=[0, 1])
    second_running, release = threading.Event(), threading.Event()
    calls = []

    def engine(timeout):
        calls.append(timeout)
        if len(calls) == 2:
            second_running.set()
            assert release.wait(WAIT)
        return case.engine_factory(timeout)

    turn = Interleaving("second admission")
    # The inspector waits for the second engine run, not for the end of the campaign.
    turn.advanced = second_running
    original_admit = CampaignResourceGuard.admit

    def admit(self, ordinal):
        if ordinal == 2:
            turn.pause("second admission")
        return original_admit(self, ordinal)

    monkeypatch.setattr(CampaignResourceGuard, "admit", admit)
    with turn.coordinator(lambda: execute(case, plan_id, engine_factory=engine)) as finished:
        try:
            with monkeypatch.context() as interleaving:
                turn.continue_after(interleaving, *reader_step)
                code, live = inspect("inspect-bounded-search-campaign", case, plan_id, capsys)
            assert len(LocalCampaignBudgetStore(case.root / "runs").get_allocations(plan_id)) == 2
        finally:
            release.set()
    assert code == 0, live["error"]
    assert live["status"] == "unfinalized"
    assert live["execution"]["counts"]["dispatched"] == dispatched
    assert [item["index"] for item in live["allocations"]] == list(range(1, dispatched + 1))
    final = inspect("inspect-bounded-search-campaign", case, plan_id, capsys)
    assert final == (0, finished["report"])
