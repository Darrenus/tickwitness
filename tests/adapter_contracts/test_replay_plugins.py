"""Reusable consumer contracts; recorded evidence never certifies a native execution.

These cases exercise the public facade with explicit trusted factories. The real
Nautilus tests retain their existing business oracles and replay invocation count.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import FrozenInstanceError
from enum import StrEnum
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tickwitness.adapter_contracts import (
    ContractReplayAdapter,
    NegotiatedReplayContract,
    ReplayAdapterContractError,
    ReplayAdapterDescriptor,
    ReplayAdapterRequirements,
    negotiate_replay_adapter,
    verify_replay_adapter_result,
)
from tickwitness.domain.data_evidence import normalize_events
from tickwitness.domain.replay.capabilities import ReplayCapability
from tickwitness.domain.replay.contracts import (
    TRACE_CHANNELS,
    ReplayInput,
    ReplayResult,
    build_replay_result,
    load_replay_result,
)
from tickwitness.domain.replay.specs import ReplayValidationError, build_replay_spec

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PINS = {
    "adapter_id": "tickwitness.nautilus-replay",
    "adapter_version": "1.0.0",
    "engine_id": "nautilus-trader",
    "engine_version": "1.231.0",
    "semantic_id": "nautilus_v1_receive_order_single_limit_buy_v1",
}
FIVE = frozenset(
    {
        ReplayCapability.INPUT_EVENT_TRACE,
        ReplayCapability.DECISION_TRACE,
        ReplayCapability.ORDER_LIFECYCLE,
        ReplayCapability.FILL_TRACE,
        ReplayCapability.ACCOUNT_LEDGER,
    }
)


def descriptor(**changes: Any) -> ReplayAdapterDescriptor:
    values = dict(PINS, supported=FIVE)
    values.update(changes)
    return ReplayAdapterDescriptor(**values)


def requirements(**changes: Any) -> ReplayAdapterRequirements:
    values = dict(PINS, required=FIVE)
    values.update(changes)
    return ReplayAdapterRequirements(**values)


def contract() -> NegotiatedReplayContract:
    return negotiate_replay_adapter(descriptor(), requirements())


@pytest.fixture
def saved_case() -> tuple[ReplayInput, ReplayResult]:
    """Read an existing native receipt; do not execute or impersonate its engine."""
    result = load_replay_result((FIXTURES / "evidence-result.json").read_bytes())
    normalized = normalize_events((FIXTURES / "evidence-events.jsonl").read_bytes())
    request = ReplayInput(
        result.document["dataset_id"],
        normalized.normalized_bytes,
        build_replay_spec((FIXTURES / "evidence-replay-spec.json").read_bytes()),
    )
    assert hashlib.sha256(request.normalized_bytes).hexdigest() == result.document["data_sha256"]
    assert request.spec.spec_id == result.document["spec_id"]
    return request, result


class RecordingProvider:
    def __init__(self, result: object, declared: object | None = None) -> None:
        self.descriptor = descriptor() if declared is None else declared
        self.result = result
        self.received: list[ReplayInput] = []

    def run(self, request: ReplayInput) -> object:
        self.received.append(request)
        return self.result


def execute_once(
    request: ReplayInput, provider: RecordingProvider
) -> tuple[ReplayResult, list[str]]:
    calls: list[str] = []

    def factory() -> RecordingProvider:
        calls.append("factory")
        return provider

    adapter = ContractReplayAdapter(contract(), factory)
    assert calls == []
    result = adapter.run(request)
    assert calls == ["factory"]
    assert provider.received == [request]
    assert provider.received[0] is request
    return result, calls


def forbidden_boundaries(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    from tickwitness.infrastructure import _nautilus_native

    counts = dict.fromkeys(("factory", "dependency", "native", "Popen"), 0)

    def trap(name: str):
        def forbidden(*args: object, **kwargs: object) -> None:
            counts[name] += 1
            raise AssertionError(f"Forbidden {name} boundary reached")

        return forbidden

    monkeypatch.setattr(metadata, "version", trap("dependency"))
    monkeypatch.setattr(_nautilus_native, "run_native", trap("native"))
    monkeypatch.setattr(subprocess, "Popen", trap("Popen"))
    return counts


def test_public_import_is_engine_and_test_framework_independent() -> None:
    script = """
import builtins
import subprocess
from importlib import metadata

def forbidden(*args, **kwargs):
    raise AssertionError("Import performed a runtime lookup or execution")

original_import = builtins.__import__
def guarded(name, *args, **kwargs):
    if name.startswith(("pytest", "nautilus_trader")):
        raise AssertionError("Optional engine or test framework was imported")
    if name == "tickwitness.infrastructure._nautilus_native":
        raise AssertionError("Native bridge was imported")
    return original_import(name, *args, **kwargs)

metadata.version = forbidden
subprocess.Popen = forbidden
builtins.__import__ = guarded
import tickwitness.adapter_contracts as api
assert set(api.__all__) == {
    "ContractReplayAdapter", "DescribedReplayPort", "NegotiatedReplayContract",
    "ReplayAdapterContractError", "ReplayAdapterDescriptor", "ReplayAdapterRequirements",
    "negotiate_replay_adapter", "verify_replay_adapter_result",
}
"""
    subprocess.run(
        [sys.executable, "-I", "-c", script], check=True, capture_output=True, timeout=10
    )


@pytest.mark.parametrize("owner", [descriptor, requirements])
@pytest.mark.parametrize("pin", list(PINS))
@pytest.mark.parametrize("value", ["", False])
def test_every_pin_requires_a_nonempty_string(owner, pin: str, value: object) -> None:
    with pytest.raises(ReplayAdapterContractError) as caught:
        owner(**{pin: value})
    assert caught.value.code == (
        "invalid_descriptor" if owner is descriptor else "invalid_requirements"
    )


@pytest.mark.parametrize("owner", [descriptor, requirements])
@pytest.mark.parametrize(
    "value", [" leading", "trailing ", "line\nbreak", "\x00", "\ud800", "x" * 257]
)
def test_pins_are_bounded_exact_text_without_normalization(owner, value: str) -> None:
    with pytest.raises(ReplayAdapterContractError) as caught:
        owner(adapter_id=value)
    assert caught.value.code == (
        "invalid_descriptor" if owner is descriptor else "invalid_requirements"
    )


@pytest.mark.parametrize("owner", [descriptor, requirements])
@pytest.mark.parametrize("value", [True, 1.0, "1"])
def test_contract_version_is_exact_integer(owner, value: object) -> None:
    with pytest.raises(ReplayAdapterContractError) as caught:
        owner(contract_version=value)
    assert caught.value.code == (
        "invalid_descriptor" if owner is descriptor else "invalid_requirements"
    )


@pytest.mark.parametrize("owner", [descriptor, requirements])
def test_unknown_integer_contract_version_is_explicit(owner) -> None:
    with pytest.raises(ReplayAdapterContractError) as caught:
        owner(contract_version=2)
    assert caught.value.code == "unsupported_contract"


class OtherCapability(StrEnum):
    FILL_TRACE = "fill_trace"


class CapabilitySet(frozenset):
    pass


@pytest.mark.parametrize("owner", [descriptor, requirements])
@pytest.mark.parametrize(
    "members",
    [
        frozenset({"fill_trace"}),
        frozenset({"unknown_future_capability"}),
        frozenset({ReplayCapability.FILL_TRACE, "unknown_future_capability"}),
        frozenset({OtherCapability.FILL_TRACE}),
    ],
)
def test_only_exact_capability_enum_members_are_accepted(owner, members: object) -> None:
    field = "supported" if owner is descriptor else "required"
    with pytest.raises(ReplayAdapterContractError) as caught:
        owner(**{field: members})
    assert caught.value.code == "unknown_capability"


@pytest.mark.parametrize("owner", [descriptor, requirements])
@pytest.mark.parametrize("members", [set(FIVE), list(FIVE), tuple(FIVE), CapabilitySet(FIVE)])
def test_capabilities_do_not_accept_mutable_or_coerced_containers(owner, members: object) -> None:
    field = "supported" if owner is descriptor else "required"
    with pytest.raises(ReplayAdapterContractError) as caught:
        owner(**{field: members})
    assert caught.value.code == (
        "invalid_descriptor" if owner is descriptor else "invalid_requirements"
    )


@pytest.mark.parametrize("owner", [descriptor, requirements])
@pytest.mark.parametrize(
    "capability", [ReplayCapability.CHECKPOINT, ReplayCapability.EXPLICIT_QUEUE_ALLOCATION]
)
def test_known_capability_cannot_expand_v1_scope(owner, capability: ReplayCapability) -> None:
    field = "supported" if owner is descriptor else "required"
    with pytest.raises(ReplayAdapterContractError) as caught:
        owner(**{field: frozenset({capability})})
    assert caught.value.code == "unsupported_capability"


@pytest.mark.parametrize(
    "required", [frozenset(), frozenset({ReplayCapability.FILL_TRACE}), FIVE]
)
def test_negotiation_preserves_the_entire_requested_subset(required) -> None:
    declared = descriptor()
    requested = requirements(required=required)
    negotiated = negotiate_replay_adapter(declared, requested)
    assert negotiated.descriptor == declared
    assert negotiated.requirements == requested
    assert negotiated.requirements.required == required


@pytest.mark.parametrize("pin", list(PINS))
def test_each_pin_is_compared_exactly(pin: str) -> None:
    requested = requirements(**{pin: PINS[pin] + ".different"})
    with pytest.raises(ReplayAdapterContractError) as caught:
        negotiate_replay_adapter(descriptor(), requested)
    assert caught.value.code == (
        "adapter_mismatch" if pin.startswith("adapter_") else "engine_mismatch"
    )


def test_contract_cannot_be_directly_constructed_with_unnegotiated_pins() -> None:
    with pytest.raises(ReplayAdapterContractError):
        NegotiatedReplayContract(descriptor(), requirements(semantic_id="different-model"))


@pytest.mark.parametrize("value", [descriptor(), requirements(), contract()])
def test_declarations_and_negotiated_contract_are_frozen_and_slotted(value) -> None:
    field = "descriptor" if isinstance(value, NegotiatedReplayContract) else "adapter_id"
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, "changed")
    assert not hasattr(value, "__dict__")


@pytest.mark.parametrize("owner,field", [(descriptor, "supported"), (requirements, "required")])
def test_unknown_and_missing_constructor_fields_are_not_silently_saved(owner, field: str) -> None:
    with pytest.raises(TypeError):
        owner(new_semantics=True)
    values = dict(PINS, **{field: FIVE})
    del values["semantic_id"]
    constructor = ReplayAdapterDescriptor if owner is descriptor else ReplayAdapterRequirements
    with pytest.raises(TypeError):
        constructor(**values)


@pytest.mark.parametrize(
    "problem,expected",
    [
        ("raw_supported", "unknown_capability"),
        ("mixed_required", "unknown_capability"),
        ("mutable_required", "invalid_requirements"),
        ("bool_version", "invalid_descriptor"),
        ("outside_v1", "unsupported_capability"),
        ("missing_capability", "unsupported_capability"),
        ("adapter_pin", "adapter_mismatch"),
        ("engine_pin", "engine_mismatch"),
        ("unverified_descriptor", "invalid_descriptor"),
        ("unverified_requirements", "invalid_requirements"),
        ("unverified_contract", "unsupported_contract"),
    ],
)
def test_rejection_precedes_all_four_execution_boundaries(
    monkeypatch: pytest.MonkeyPatch, problem: str, expected: str
) -> None:
    calls = forbidden_boundaries(monkeypatch)

    def factory():
        calls["factory"] += 1
        raise AssertionError("Factory must not be called")

    with pytest.raises(ReplayAdapterContractError) as caught:
        declared = descriptor()
        requested = requirements()
        if problem == "raw_supported":
            declared = descriptor(supported=frozenset({"fill_trace"}))
        elif problem == "mixed_required":
            requested = requirements(required=frozenset({ReplayCapability.FILL_TRACE, "future"}))
        elif problem == "mutable_required":
            requested = requirements(required=set(FIVE))
        elif problem == "bool_version":
            declared = descriptor(contract_version=True)
        elif problem == "outside_v1":
            declared = descriptor(supported=frozenset({ReplayCapability.CHECKPOINT}))
        elif problem == "missing_capability":
            declared = descriptor(supported=frozenset({ReplayCapability.FILL_TRACE}))
        elif problem == "adapter_pin":
            requested = requirements(adapter_version="1.0.1")
        elif problem == "engine_pin":
            requested = requirements(semantic_id="another-model")
        elif problem == "unverified_descriptor":
            declared = SimpleNamespace(**PINS, supported=FIVE)
        elif problem == "unverified_requirements":
            requested = SimpleNamespace(**PINS, required=FIVE)
        if problem == "unverified_contract":
            ContractReplayAdapter(
                SimpleNamespace(descriptor=declared, requirements=requested), factory
            )
        else:
            ContractReplayAdapter(negotiate_replay_adapter(declared, requested), factory)
    assert caught.value.code == expected
    assert calls == dict.fromkeys(calls, 0)


def test_noncallable_factory_is_refused_during_construction() -> None:
    with pytest.raises(ReplayAdapterContractError) as caught:
        ContractReplayAdapter(contract(), None)
    assert caught.value.code == "invalid_requirements"


def test_invalid_input_is_refused_before_any_provider_construction(saved_case) -> None:
    request, _ = saved_case
    events = [json.loads(line) for line in request.normalized_bytes.splitlines()]
    events[0]["receive_time_ns"] = None
    normalized = normalize_events(b"".join(json.dumps(row).encode() + b"\n" for row in events))
    invalid = ReplayInput(request.dataset_id, normalized.normalized_bytes, request.spec)
    calls: list[str] = []

    def factory():
        calls.append("factory")
        raise AssertionError("Invalid preflight reached a provider")

    with pytest.raises(ReplayValidationError):
        ContractReplayAdapter(contract(), factory).run(invalid)
    assert calls == []


def test_admitted_execution_passes_the_exact_input_once_and_returns_fresh_bytes(saved_case) -> None:
    request, old_result = saved_case
    provider = RecordingProvider(old_result)
    result, _ = execute_once(request, provider)
    assert type(result) is ReplayResult
    assert result is not old_result
    assert result.canonical_bytes == old_result.canonical_bytes
    assert provider.received[0].normalized_bytes is request.normalized_bytes
    assert provider.received[0].spec is request.spec


@pytest.mark.parametrize("pin", [*PINS, "supported", "wrong_type", "missing"])
def test_provider_descriptor_is_checked_after_one_factory_before_run(saved_case, pin: str) -> None:
    request, result = saved_case
    if pin in PINS:
        declared = descriptor(**{pin: PINS[pin] + ".different"})
    elif pin == "supported":
        declared = descriptor(supported=frozenset({ReplayCapability.FILL_TRACE}))
    else:
        declared = SimpleNamespace(**PINS)
    provider = RecordingProvider(result, declared)
    if pin == "missing":
        del provider.descriptor
    calls: list[str] = []

    def factory():
        calls.append("factory")
        return provider

    with pytest.raises(ReplayAdapterContractError) as caught:
        ContractReplayAdapter(contract(), factory).run(request)
    assert caught.value.code == "provider_mismatch"
    assert calls == ["factory"]
    assert provider.received == []


@pytest.mark.parametrize("boundary", ["factory", "run"])
def test_real_provider_errors_are_not_retried_or_changed_to_success(
    saved_case, boundary: str
) -> None:
    request, result = saved_case
    calls: list[str] = []
    failure = RuntimeError("Original trusted provider failure")

    class FailingProvider(RecordingProvider):
        def run(self, request: ReplayInput) -> object:
            self.received.append(request)
            raise failure

    provider = FailingProvider(result)

    def factory():
        calls.append("factory")
        if boundary == "factory":
            raise failure
        return provider

    with pytest.raises(RuntimeError) as caught:
        ContractReplayAdapter(contract(), factory).run(request)
    assert caught.value is failure
    assert calls == ["factory"]
    assert provider.received == ([] if boundary == "factory" else [request])


@pytest.mark.parametrize(
    "identity", ["dataset_id", "data_sha256", "spec_id", "id", "version", "semantic_id"]
)
def test_structurally_valid_results_cannot_switch_any_of_six_bindings(
    saved_case, identity: str
) -> None:
    request, old_result = saved_case
    document = old_result.document
    if identity in {"dataset_id", "data_sha256", "spec_id"}:
        document[identity] = "b" * 64
    else:
        document["engine"][identity] += ".different"
    wrong = build_replay_result(document)
    assert load_replay_result(wrong.canonical_bytes).canonical_bytes == wrong.canonical_bytes
    with pytest.raises(ReplayAdapterContractError) as caught:
        verify_replay_adapter_result(contract(), request, wrong)
    assert caught.value.code == "invalid_result"
    provider = RecordingProvider(wrong)
    calls: list[str] = []

    def factory():
        calls.append("factory")
        return provider

    with pytest.raises(ReplayAdapterContractError) as caught:
        ContractReplayAdapter(contract(), factory).run(request)
    assert caught.value.code == "invalid_result"
    assert calls == ["factory"]
    assert provider.received == [request]


def test_old_native_receipt_keeps_all_11941_bytes_and_original_environment(saved_case) -> None:
    request, result = saved_case
    raw = (FIXTURES / "evidence-result.json").read_bytes()
    assert len(raw) == 11941
    assert hashlib.sha256(raw).hexdigest() == (
        "eafd1aadccb8b8853459b0a5cdbe19be4a29cb0dc816ca9fc3383f50a6cd848e"
    )
    verified = verify_replay_adapter_result(contract(), request, result)
    assert verified.canonical_bytes == raw
    assert verified.document["environment"] == result.document["environment"]
    assert verified.document["environment"]["package_versions"]["nautilus_trader"] == "1.231.0"
    assert "adapter_version" not in verified.document


def test_valid_bytes_are_reloaded_without_trusting_a_document_property(saved_case) -> None:
    request, result = saved_case

    class BytesOnlyReceipt:
        canonical_bytes = result.canonical_bytes

        @property
        def document(self):
            raise AssertionError("A provider's self-reported document was trusted")

    verified = verify_replay_adapter_result(contract(), request, BytesOnlyReceipt())
    assert type(verified) is ReplayResult
    assert verified.canonical_bytes == result.canonical_bytes
    wrapped, _ = execute_once(request, RecordingProvider(BytesOnlyReceipt()))
    assert wrapped.canonical_bytes == result.canonical_bytes


@pytest.mark.parametrize("raw", [b"{}", b"not-json", bytearray(b"{}")])
def test_canonical_bytes_are_validated_even_with_a_plausible_document(
    saved_case, raw: object
) -> None:
    request, result = saved_case
    forged = SimpleNamespace(canonical_bytes=raw, document=result.document)
    with pytest.raises(ReplayAdapterContractError) as caught:
        verify_replay_adapter_result(contract(), request, forged)
    assert caught.value.code == "invalid_result"


def remap_references(value: object, transform) -> None:
    if isinstance(value, dict):
        if set(value) == {"line", "capture_seq", "event_type"}:
            transform(value)
        else:
            for child in value.values():
                remap_references(child, transform)
    elif isinstance(value, list):
        for child in value:
            remap_references(child, transform)


@pytest.mark.parametrize("problem", ["capture_seq", "event_type", "record_count"])
def test_self_consistent_receipts_must_bind_the_actual_input_prefix(
    saved_case, problem: str
) -> None:
    request, result = saved_case
    document = result.document
    if problem == "capture_seq":
        def shift(reference):
            reference["capture_seq"] += 10

        remap_references(document, shift)
    elif problem == "event_type":
        def switch(reference):
            if reference["capture_seq"] == 1:
                reference["event_type"] = "trade"

        remap_references(document, switch)
    else:
        document["execution_status"] = "failed"
        document["completeness"]["input_records"] = 8
        document["completeness"]["stop_reason"] = "engine_error"
    coherent = build_replay_result(document)
    assert load_replay_result(coherent.canonical_bytes).canonical_bytes == coherent.canonical_bytes
    with pytest.raises(ReplayAdapterContractError) as caught:
        verify_replay_adapter_result(contract(), request, coherent)
    assert caught.value.code == "invalid_result"


@pytest.mark.parametrize("status", ["incomplete", "failed"])
def test_valid_noncompleted_states_and_the_processed_prefix_are_preserved(
    saved_case, status: str
) -> None:
    request, result = saved_case
    document = result.document
    document["execution_status"] = status
    for channel in TRACE_CHANNELS[1:]:
        document[channel] = []
    if status == "incomplete":
        document["completeness"]["open_orders"] = [{"order_id": "resting-1", "status": "ACCEPTED"}]
        document["completeness"]["stop_reason"] = "input_exhausted_with_open_orders"
    else:
        document["completeness"]["processed_records"] = 3
        document["completeness"]["stop_reason"] = "engine_error"
        document["input_trace"] = document["input_trace"][:3]
    receipt = build_replay_result(document)
    verified, _ = execute_once(request, RecordingProvider(receipt))
    assert verified.canonical_bytes == receipt.canonical_bytes
    assert verified.document["execution_status"] == status
    assert verified.document["completeness"] == document["completeness"]
