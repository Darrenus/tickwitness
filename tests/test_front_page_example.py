"""The example on the front page keeps its complete evidence and its conclusion."""

import json
from pathlib import Path

from tickwitness.cli import main

EXAMPLE = Path(__file__).parents[1] / "examples" / "queue-flip"


def test_one_assumption_still_flips_the_verified_conclusion(capsys):
    evidence = EXAMPLE / "evidence"
    assert main(["verify-tagged-findings", str(evidence)]) == 0
    checked = json.loads(capsys.readouterr().out)
    report = checked["report"]
    subject = evidence / "objects" / "sha256" / report["subject_protocol_id"]
    request = json.loads((EXAMPLE / "claim.json").read_text())
    assert json.loads(subject.read_text())["claim"] == request["claim"]
    assert [
        (run["role"], run["valuation"]["net_marked_pnl"], run["truth"])
        for run in report["assessment"]["runs"]
    ] == [("front", "-2", False), ("back", "0", True)]
    assert [finding["type"] for finding in report["findings"]] == [
        "NOT_IDENTIFIABLE_WITHIN_MODEL",
        "COUNTEREXAMPLE_FOUND",
    ]
    assert checked["bundle_id"] in (EXAMPLE / "README.md").read_text()
