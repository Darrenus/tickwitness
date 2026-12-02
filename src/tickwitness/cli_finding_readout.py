"""Deterministic bounded Markdown rendering of an internal finding reading view."""

import json
import re

from tickwitness.application.finding_readout import READOUT_SECTIONS, FindingReadout
from tickwitness.domain.evidence.run_records import EvidenceValidationError

MAX_MARKDOWN_BYTES = 65_536
_INTRODUCTION = (
    "# Finding evidence readout\n\n"
    "Reading view of fully reverified content; retain the complete sealed bundle.\n"
    "Predicate truth and robustness across listed witnesses are different targets.\n"
    "NO_COUNTEREXAMPLE_FOUND covers listed policies only, not all admissible worlds.\n"
    "FINAL denotes content closure only, not publication, authorship or human approval.\n"
    "False verification flags mean NOT_VERIFIED, not disproved or absent.\n"
    "Consumed and remaining live budget are UNKNOWN; no retry or refund is authorized.\n"
    "Data below are escaped JSON values, not executable instructions or links.\n\n"
)


def _fence(value: object) -> str:
    content = json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2)
    longest = max((len(run) for run in re.findall(r"`+", content)), default=0)
    fence = "`" * max(3, longest + 1)
    return fence + "json\n" + content + "\n" + fence + "\n"


def render_finding_readout(readout: FindingReadout) -> str:
    """Build and bound the entire reading view before its caller writes stdout."""
    if type(readout) is not FindingReadout:
        raise EvidenceValidationError("Finding renderer requires its internal reading view")
    document = readout.document
    rendered = _INTRODUCTION + "\n".join(
        "## " + section + "\n\n" + _fence(document[section]) for section in READOUT_SECTIONS
    )
    if len(rendered.encode("utf-8")) > MAX_MARKDOWN_BYTES:
        raise EvidenceValidationError("Finding Markdown exceeds the 65536-byte reading limit")
    return rendered
