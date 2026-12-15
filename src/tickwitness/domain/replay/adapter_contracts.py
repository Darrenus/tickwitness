"""Pure, version-pinned contracts for explicitly trusted replay adapters."""

from dataclasses import dataclass
from typing import cast
from unicodedata import category

from tickwitness.domain.replay._validation import ReplayValidationError
from tickwitness.domain.replay.capabilities import ReplayCapability
from tickwitness.domain.replay.contracts import ReplayInput, ReplayResult, load_replay_result
from tickwitness.domain.replay.preflight import preflight_replay

_PIN_NAMES = ("adapter_id", "adapter_version", "engine_id", "engine_version", "semantic_id")
_SUPPORTED = frozenset(
    {
        ReplayCapability.INPUT_EVENT_TRACE,
        ReplayCapability.DECISION_TRACE,
        ReplayCapability.ORDER_LIFECYCLE,
        ReplayCapability.FILL_TRACE,
        ReplayCapability.ACCOUNT_LEDGER,
    }
)


class ReplayAdapterContractError(ReplayValidationError):
    """A stable refusal at an adapter's explicit qualification boundary."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


def _pin(value: object, label: str, code: str) -> None:
    if type(value) is not str or not value or len(value) > 256:
        raise ReplayAdapterContractError(
            code, f"{label} must be nonempty str within 256 characters"
        )
    if value != value.strip() or any(category(char) == "Cc" for char in value):
        raise ReplayAdapterContractError(
            code, f"{label} cannot contain padding or control characters"
        )
    try:
        value.encode("utf-8")
    except UnicodeError as error:
        raise ReplayAdapterContractError(code, f"{label} must contain valid Unicode") from error


def _version(value: object, code: str) -> None:
    if type(value) is not int:
        raise ReplayAdapterContractError(code, "contract_version must be an exact int")
    if value != 1:
        raise ReplayAdapterContractError(
            "unsupported_contract", "Only adapter contract version 1 exists"
        )


def _capabilities(value: object, code: str) -> frozenset[ReplayCapability]:
    if type(value) is not frozenset:
        raise ReplayAdapterContractError(code, "Capabilities must be an exact immutable frozenset")
    if any(type(item) is not ReplayCapability for item in value):
        raise ReplayAdapterContractError(
            "unknown_capability", "Capabilities must contain only exact ReplayCapability members"
        )
    capabilities = cast("frozenset[ReplayCapability]", value)
    unsupported = capabilities - _SUPPORTED
    if unsupported:
        names = ", ".join(sorted(item.value for item in unsupported))
        raise ReplayAdapterContractError(
            "unsupported_capability", f"Adapter contract v1 does not support: {names}"
        )
    return capabilities


def _fields(value: object, *, descriptor: bool) -> None:
    code = "invalid_descriptor" if descriptor else "invalid_requirements"
    for name in _PIN_NAMES:
        _pin(getattr(value, name, None), name, code)
    _version(getattr(value, "contract_version", None), code)
    _capabilities(getattr(value, "supported" if descriptor else "required", None), code)


@dataclass(frozen=True, slots=True)
class ReplayAdapterDescriptor:
    """Declared adapter and engine identity; behavioral evidence is separate."""

    adapter_id: str
    adapter_version: str
    engine_id: str
    engine_version: str
    semantic_id: str
    supported: frozenset[ReplayCapability]
    contract_version: int = 1

    def __post_init__(self) -> None:
        _fields(self, descriptor=True)


@dataclass(frozen=True, slots=True)
class ReplayAdapterRequirements:
    """Exact pins and the entire capability request, without fallback."""

    adapter_id: str
    adapter_version: str
    engine_id: str
    engine_version: str
    semantic_id: str
    required: frozenset[ReplayCapability]
    contract_version: int = 1

    def __post_init__(self) -> None:
        _fields(self, descriptor=False)


def _match(descriptor: object, requirements: object) -> None:
    if type(descriptor) is not ReplayAdapterDescriptor:
        raise ReplayAdapterContractError(
            "invalid_descriptor", "An exact ReplayAdapterDescriptor is required"
        )
    if type(requirements) is not ReplayAdapterRequirements:
        raise ReplayAdapterContractError(
            "invalid_requirements", "An exact ReplayAdapterRequirements is required"
        )
    _fields(descriptor, descriptor=True)
    _fields(requirements, descriptor=False)
    if (descriptor.adapter_id, descriptor.adapter_version) != (
        requirements.adapter_id,
        requirements.adapter_version,
    ):
        raise ReplayAdapterContractError(
            "adapter_mismatch", "Adapter identity and version must match exactly"
        )
    if (descriptor.engine_id, descriptor.engine_version, descriptor.semantic_id) != (
        requirements.engine_id,
        requirements.engine_version,
        requirements.semantic_id,
    ):
        raise ReplayAdapterContractError(
            "engine_mismatch", "Engine identity, version and semantics must match exactly"
        )
    missing = requirements.required - descriptor.supported
    if missing:
        names = ", ".join(sorted(item.value for item in missing))
        raise ReplayAdapterContractError(
            "unsupported_capability", f"Adapter does not support: {names}"
        )


@dataclass(frozen=True, slots=True)
class NegotiatedReplayContract:
    """A validated immutable pair; direct construction also performs negotiation."""

    descriptor: ReplayAdapterDescriptor
    requirements: ReplayAdapterRequirements

    def __post_init__(self) -> None:
        _match(self.descriptor, self.requirements)


def negotiate_replay_adapter(
    descriptor: ReplayAdapterDescriptor, requirements: ReplayAdapterRequirements
) -> NegotiatedReplayContract:
    """Validate exact identities and all requested capabilities without executing anything."""
    return NegotiatedReplayContract(descriptor, requirements)


def verify_replay_adapter_result(
    contract: NegotiatedReplayContract, replay_input: ReplayInput, result: ReplayResult
) -> ReplayResult:
    """Reload unchanged result bytes and bind them to the actual input and engine."""
    if type(contract) is not NegotiatedReplayContract:
        raise ReplayAdapterContractError(
            "unsupported_contract", "A negotiated replay contract is required"
        )
    _match(getattr(contract, "descriptor", None), getattr(contract, "requirements", None))
    prepared = preflight_replay(replay_input)
    try:
        raw: object = getattr(result, "canonical_bytes", None)
        if type(raw) is not bytes:
            raise ReplayValidationError("Adapter result requires immutable canonical bytes")
        verified = load_replay_result(raw)
    except (AttributeError, ReplayValidationError) as error:
        raise ReplayAdapterContractError(
            "invalid_result", "Adapter returned invalid canonical result bytes"
        ) from error
    document = verified.document
    descriptor = contract.descriptor
    engine = {
        "id": descriptor.engine_id,
        "version": descriptor.engine_version,
        "semantic_id": descriptor.semantic_id,
    }
    if (
        document["dataset_id"] != prepared.dataset_id
        or document["data_sha256"] != prepared.data_sha256
        or document["spec_id"] != prepared.spec.spec_id
        or document["engine"] != engine
    ):
        raise ReplayAdapterContractError(
            "invalid_result", "Adapter result does not bind the requested input and engine"
        )
    completeness = cast("dict[str, object]", document["completeness"])
    rows = cast("list[dict[str, object]]", document["input_trace"])
    if completeness["input_records"] != len(prepared.events) or any(
        row["source_ref"] != event.source_ref
        for row, event in zip(rows, prepared.events, strict=False)
    ):
        raise ReplayAdapterContractError(
            "invalid_result", "Adapter result does not preserve the actual input prefix and count"
        )
    return verified
