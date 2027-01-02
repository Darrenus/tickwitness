"""A journal that lost its first record is damaged evidence, not one that never started.

"Not found" is the answer for a mistyped identity, and a script may start the campaign then.
"""

import json

import pytest
from test_campaign_budget_cli import common
from test_reduction_execution import reduction_case as reduction_case
from test_reduction_search import freeze, run
from test_reduction_search import search_case as search_case
from test_search_execution import factories, prepare
from test_search_findings import execute
from test_search_findings import prepare as prepare_findings

from tickwitness.application.search_execution import run_search_plan
from tickwitness.cli import main
from tickwitness.infrastructure.campaign_budget_store import LocalCampaignBudgetStore
from tickwitness.infrastructure.reduction_campaign_store import LocalReductionCampaignStore
from tickwitness.infrastructure.search_campaign_store import LocalSearchCampaignStore


def searched(request):
    case = request.getfixturevalue("experiment_case")
    plan_id = prepare(case, values=[0])
    assert run_search_plan(plan_id, **factories(case))["status"] == "completed"
    header = case.root / "runs" / "search-campaigns" / plan_id / "campaign.json"
    return ["inspect-search-campaign", plan_id, *common(case.root)], header


def bounded(request):
    case = request.getfixturevalue("experiment_case")
    plan_id, _authority = prepare_findings(case, values=[0])
    assert execute(case, plan_id)["status"] == "completed"
    header = case.root / "runs" / "bounded-search-campaigns" / plan_id / "budget.json"
    return ["inspect-bounded-search-campaign", plan_id, *common(case.root)], header


def coordinated(request):
    command, budget = bounded(request)
    execution = LocalCampaignBudgetStore(budget.parents[2], create=False).managed_root(command[1])
    return command, execution / "search-campaigns" / command[1] / "campaign.json"


def reduced(request):
    value = request.getfixturevalue("search_case")
    plan_id, root = freeze(value, steps=1)["plan_id"], value.case.root
    assert run(value, plan_id)["stop_reason"] == "step_limit"
    command = ["inspect-reduction-search", plan_id, "--source-evidence", "portable-source"]
    command += ["--input-root", str(root), "--runs", str(root / "runs")]
    return command, root / "runs" / "reduction-campaigns" / plan_id / "campaign.json"


KINDS = [
    pytest.param(searched, LocalSearchCampaignStore, "get_campaign", id="search"),
    pytest.param(bounded, LocalCampaignBudgetStore, "get_budget", id="bounded"),
    pytest.param(coordinated, LocalSearchCampaignStore, "get_campaign", id="coordinator"),
    pytest.param(reduced, LocalReductionCampaignStore, "get_campaign", id="reduction"),
]


@pytest.mark.parametrize(("finished", "store", "read"), KINDS)
def test_a_lost_header_is_damaged_evidence(request, capsys, finished, store, read):
    command, header = finished(request)
    header.unlink()
    capsys.readouterr()
    assert main(command) == 2
    refusal = capsys.readouterr()
    assert refusal.out == ""
    assert "orphaned" in json.loads(refusal.err)["error"]["message"]


@pytest.mark.parametrize(("finished", "store", "read"), KINDS)
def test_a_start_between_two_reads_is_no_damage(
    request, capsys, monkeypatch, finished, store, read
):
    command, _header = finished(request)
    capsys.readouterr()
    assert main(command) == 0
    report = capsys.readouterr().out
    actual, early = getattr(store, read), [True]

    def not_yet_there(self, plan_id):
        return None if early and early.pop() else actual(self, plan_id)

    monkeypatch.setattr(store, read, not_yet_there)
    assert main(command) == 0, capsys.readouterr().err
    assert (early, capsys.readouterr().out) == ([], report)
