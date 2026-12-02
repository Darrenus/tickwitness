"""Rendering safety uses verified seeds; mutated DTOs are not semantic evidence."""

import builtins
import json
import os
import re
from types import SimpleNamespace

import pytest
from test_finding_readout import finding_package

from tickwitness.application import finding_readout as application
from tickwitness.application.finding_readout import FindingReadout, read_finding_readout
from tickwitness.cli_finding_readout import MAX_MARKDOWN_BYTES, render_finding_readout
from tickwitness.domain.evidence.run_records import EvidenceValidationError, canonical

SECTIONS = (
    "identities",
    "claim",
    "scope",
    "model",
    "strategy",
    "witnesses",
    "findings",
    "coverage",
    "budget",
    "finalization",
    "verification",
    "limitations",
)


def markdown_blocks(rendered):
    """Read actual fence boundaries independently of the production renderer."""
    lines = rendered.splitlines(keepends=True)
    blocks = []
    outside = []
    index = 0
    while index < len(lines):
        opening = re.fullmatch(r"(`{3,})json\n", lines[index])
        if opening is None:
            outside.append(lines[index])
            index += 1
            continue
        fence = opening[1]
        index += 1
        first = index
        while index < len(lines) and lines[index] != fence + "\n":
            index += 1
        assert index < len(lines), "A JSON block must have its exact closing fence"
        body = "".join(lines[first:index])
        assert body.endswith("\n")
        body = body[:-1]
        blocks.append((fence, body, json.loads(body)))
        index += 1
    assert len(blocks) == 12
    return blocks, "".join(outside)


def view(document):
    """Build an internal safety-test DTO, without asserting semantic validity."""
    return FindingReadout(canonical(document))


@pytest.fixture(scope="module")
def verified_readout():
    return read_finding_readout(finding_package())


def test_fixed_headings_and_all_twelve_exact_json_blocks(verified_readout):
    rendered = render_finding_readout(verified_readout)
    blocks, outside = markdown_blocks(rendered)
    document = verified_readout.document
    assert [line for line in outside.splitlines() if line.startswith("#")] == [
        "# Finding evidence readout",
        *("## " + section for section in SECTIONS),
    ]
    assert outside.isascii()
    assert "NOT_VERIFIED, not disproved or absent" in outside
    assert "live budget are UNKNOWN" in outside
    assert "content closure only, not publication, authorship or human approval" in outside
    assert "listed policies only, not all admissible worlds" in outside
    assert rendered.endswith("\n")
    assert "\r" not in rendered
    for section, (fence, body, value) in zip(SECTIONS, blocks, strict=True):
        assert value == document[section]
        assert body == json.dumps(
            document[section], sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2
        )
        longest = max((len(run) for run in re.findall(r"`+", body)), default=0)
        assert fence == "`" * max(3, longest + 1)


@pytest.mark.parametrize("case", ["false_false", "true_false", "true_true"])
def test_recorded_outcomes_render_without_reclassification(case):
    readout = read_finding_readout(finding_package(case))
    document = readout.document
    blocks, _ = markdown_blocks(render_finding_readout(readout))
    actual = dict(zip(SECTIONS, (block[2] for block in blocks), strict=True))
    assert actual == document
    assert actual["witnesses"] == document["witnesses"]
    assert actual["findings"] == document["findings"]
    assert sum(value is True for value in actual["verification"].values()) == 5
    assert sum(value is False for value in actual["verification"].values()) == 7


@pytest.mark.parametrize("section", SECTIONS)
def test_every_section_contains_escaped_data_only(verified_readout, section):
    _, original_outside = markdown_blocks(render_finding_readout(verified_readout))
    document = verified_readout.document
    hostile = (
        "unique-untrusted-title\n## Forged heading\n"
        "`````````\n<script>alert('unsafe')</script>\n"
        "[run](javascript:alert(1)) ![image](https://invalid.example/image)\n"
        "\x00\x07\x1b[31m\r\t\x7f\u202e\u2066\u2028\u2029\u00e9\U0001f600"
    )
    document[section] = {
        "z_untrusted": hostile,
        "a_exact_values": [False, None, 0, 9_007_199_254_740_993],
        "threshold": "-0.000000000000001234567890123456789",
    }
    rendered = render_finding_readout(view(document))
    blocks, outside = markdown_blocks(rendered)
    assert outside == original_outside
    assert "unique-untrusted-title" not in outside
    assert "<script>" not in outside
    assert "javascript:" not in outside
    assert rendered.isascii()
    assert all(ord(char) >= 32 or char == "\n" for char in rendered)
    assert "\x7f" not in rendered
    assert "\\u001b" in rendered
    assert "\\u202e" in rendered
    assert "\\u2066" in rendered
    assert "\\u00e9" in rendered
    assert "\\ud83d\\ude00" in rendered
    block = blocks[SECTIONS.index(section)]
    assert block[0] == "`" * 10
    assert block[2] == document[section]
    assert block[1] == json.dumps(
        document[section], sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2
    )


@pytest.mark.parametrize("length", [0, 1, 2, 3, 4, 17, 256])
def test_each_fence_exceeds_the_longest_data_backtick_run(verified_readout, length):
    document = verified_readout.document
    document["claim"] = {"title": "before" + "`" * length + "after"}
    blocks, _ = markdown_blocks(render_finding_readout(view(document)))
    for section, (fence, _, value) in zip(SECTIONS, blocks, strict=True):
        if section == "claim":
            assert fence == "`" * max(3, length + 1)
            assert value == document[section]
        else:
            assert fence == "```"


@pytest.mark.parametrize("token", ["x", "\u00e9", "\U0001f600"])
def test_complete_utf8_output_accepts_exact_limit_and_refuses_one_more_byte(
    verified_readout, token, capsys
):
    assert MAX_MARKDOWN_BYTES == 65_536
    document = verified_readout.document
    document["claim"] = ""
    base = render_finding_readout(view(document))
    available = MAX_MARKDOWN_BYTES - len(base.encode("utf-8"))
    escaped_width = len(json.dumps(token, ensure_ascii=True)) - 2
    count, remainder = divmod(available, escaped_width)
    document["claim"] = token * count + "x" * remainder
    accepted = render_finding_readout(view(document))
    assert len(accepted.encode("utf-8")) == MAX_MARKDOWN_BYTES
    assert accepted.endswith("\n")
    blocks, _ = markdown_blocks(accepted)
    assert blocks[SECTIONS.index("claim")][2] == document["claim"]
    assert len(blocks[SECTIONS.index("claim")][1].encode()) < MAX_MARKDOWN_BYTES
    document["claim"] += "x"
    with pytest.raises(EvidenceValidationError, match=r"65536|limit"):
        render_finding_readout(view(document))
    streams = capsys.readouterr()
    assert streams.out == streams.err == ""


@pytest.mark.parametrize("change", ["extra", "missing", "future_profile"])
def test_unknown_or_incomplete_projection_is_refused(verified_readout, change, capsys):
    document = verified_readout.document
    if change == "extra":
        document["unrecognized_future_section"] = {"safe": True}
    elif change == "missing":
        del document["limitations"]
    else:
        document["kind"] = "finding_readout_v2"
        document["schema_version"] = 2
    with pytest.raises(EvidenceValidationError):
        render_finding_readout(view(document))
    streams = capsys.readouterr()
    assert streams.out == streams.err == ""


@pytest.mark.parametrize("kind", ["mapping", "bytes", "text", "namespace", "none"])
def test_renderer_accepts_only_internal_dto(verified_readout, kind, capsys):
    inputs = {
        "mapping": verified_readout.document,
        "bytes": verified_readout.canonical_bytes,
        "text": verified_readout.canonical_bytes.decode(),
        "namespace": SimpleNamespace(document=verified_readout.document),
        "none": None,
    }
    with pytest.raises(EvidenceValidationError):
        render_finding_readout(inputs[kind])
    streams = capsys.readouterr()
    assert streams.out == streams.err == ""


def test_rendering_does_not_reverify_or_open_files(verified_readout, monkeypatch):
    expected = render_finding_readout(verified_readout)
    attempts = []

    def forbidden(*args, **kwargs):
        attempts.append("io_or_reverification")
        raise AssertionError("Rendering must consume only the already verified internal DTO")

    with monkeypatch.context() as scoped:
        scoped.setattr(builtins, "open", forbidden)
        scoped.setattr(os, "open", forbidden)
        scoped.setattr(application, "verify_finding_package", forbidden)
        actual = render_finding_readout(verified_readout)
    assert actual == expected
    assert attempts == []


def test_environment_does_not_change_rendered_bytes(verified_readout, monkeypatch):
    expected = render_finding_readout(verified_readout).encode("utf-8")
    for name, value in (
        ("COLUMNS", "7"),
        ("TERM", "xterm-256color"),
        ("NO_COLOR", "1"),
        ("LC_ALL", "unavailable_locale"),
        ("TZ", "unavailable_timezone"),
    ):
        monkeypatch.setenv(name, value)
    assert render_finding_readout(verified_readout).encode("utf-8") == expected
