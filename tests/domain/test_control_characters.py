"""New evidence takes no Unicode control character; sealed evidence that has one stays readable."""

import json

import pytest
from test_confirmation_protocol import build as build_confirmation
from test_data_evidence import _jsonl, _snapshot
from test_executable_protocol import build as build_executable
from test_executable_protocol import request as executable_request
from test_research_protocols import _build as build_frozen
from test_research_protocols import _request as frozen_request
from test_search_finding_protocol import finding_request, frozen_plan
from test_tagged_finding_protocol import build as build_tagged_finding
from test_tagged_finding_protocol import finding_request as tagged_finding_request
from test_tagged_queue_protocol import build as build_tagged_queue
from test_tagged_queue_protocol import request as tagged_queue_request

from tickwitness.application.datasets import import_events
from tickwitness.domain.data_evidence.events import DataValidationError, normalize_events
from tickwitness.domain.evidence.run_records import canonical
from tickwitness.domain.research_contracts.confirmation import load_confirmation_protocol
from tickwitness.domain.research_contracts.executable import load_executable_protocol
from tickwitness.domain.research_contracts.protocols import (
    ProtocolValidationError,
    load_frozen_protocol,
)
from tickwitness.domain.research_contracts.search_finding_protocol import (
    build_search_finding_protocol,
    load_search_finding_protocol,
)
from tickwitness.domain.research_contracts.tagged_finding_protocol import (
    load_tagged_finding_protocol,
)
from tickwitness.domain.research_contracts.tagged_queue_protocol import load_tagged_queue_protocol

# U+009B alone starts a terminal escape sequence.
CONTROLS = ["\x07", "\x7f", "\x80", "\x85", "\x9b", "\x9f"]
NAMES = [f"U+{ord(character):04X}" for character in CONTROLS]


def claim(request, field, value):
    request["claim"][field] = value
    return request


BUILDERS = {
    "frozen title": (
        lambda value: build_frozen(claim(frozen_request(), "title", value)),
        load_frozen_protocol,
    ),
    "frozen parameter": (
        lambda value: build_frozen({**frozen_request(), "parameters": {"note": value}}),
        load_frozen_protocol,
    ),
    "executable hypothesis": (
        lambda value: build_executable(claim(executable_request(), "hypothesis", value)),
        load_executable_protocol,
    ),
    "confirmation title": (
        lambda value: build_confirmation(title=value),
        load_confirmation_protocol,
    ),
    "search finding title": (
        lambda value: build_search_finding_protocol(
            canonical(finding_request(title=value)), plan=frozen_plan()
        ),
        load_search_finding_protocol,
    ),
    "tagged finding title": (
        lambda value: build_tagged_finding(tagged_finding_request(title=value)),
        load_tagged_finding_protocol,
    ),
    "tagged queue title": (
        lambda value: build_tagged_queue(claim(tagged_queue_request(), "title", value)),
        load_tagged_queue_protocol,
    ),
}


@pytest.mark.parametrize("character", CONTROLS, ids=NAMES)
@pytest.mark.parametrize("build", [pair[0] for pair in BUILDERS.values()], ids=BUILDERS)
def test_a_new_declaration_takes_no_control_character(build, character):
    with pytest.raises(ProtocolValidationError):
        build(f"a{character}b")
    assert build("a\u00a0合成é b")  # the neighbours of the refused range are ordinary text


@pytest.mark.parametrize("build,load", BUILDERS.values(), ids=BUILDERS)
def test_a_declaration_frozen_before_this_rule_still_loads(monkeypatch, build, load):
    with monkeypatch.context() as patch:
        for _build, loader in BUILDERS.values():
            patch.setattr(loader.__module__ + ".refuse_c1_controls", lambda _value: None)
        older = build("a\x9bb").canonical_bytes
    assert "\x9b".encode() in older
    assert load(older).canonical_bytes == older


@pytest.mark.parametrize("character", CONTROLS, ids=NAMES)
def test_a_new_dataset_takes_no_control_character(character):
    good, bad = _snapshot(), {**_snapshot(2, 20), "source": f"a{character}b"}
    for raw in (_jsonl(good, bad), _jsonl(good) + json.dumps(bad).encode()):  # plain and escaped
        with pytest.raises(DataValidationError, match="line 2"):
            import_events(raw, lambda: pytest.fail("Nothing may be stored"))


def test_a_dataset_sealed_before_this_rule_is_still_valid():
    raw = _jsonl({**_snapshot(), "source": "a\x9bb", "session": "é\u00a0合成"})
    older = normalize_events(raw).normalized_bytes
    assert "\x9b".encode() in older and normalize_events(older).normalized_bytes == older
