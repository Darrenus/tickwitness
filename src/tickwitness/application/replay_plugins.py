"""Explicit trusted factories for the versioned replay adapter boundary."""

from collections.abc import Callable
from typing import Protocol

from tickwitness.domain.replay.adapter_contracts import (
    NegotiatedReplayContract,
    ReplayAdapterContractError,
    ReplayAdapterDescriptor,
    negotiate_replay_adapter,
    verify_replay_adapter_result,
)
from tickwitness.domain.replay.contracts import ReplayInput, ReplayResult
from tickwitness.domain.replay.preflight import preflight_replay


class DescribedReplayPort(Protocol):
    """An additive port; the original run-only ReplayPort remains unchanged."""

    @property
    def descriptor(self) -> ReplayAdapterDescriptor: ...

    def run(self, replay_input: ReplayInput) -> ReplayResult: ...


class ContractReplayAdapter:
    """Preflight, construct once, check the provider, execute once and verify bytes."""

    def __init__(
        self,
        contract: NegotiatedReplayContract,
        engine_factory: Callable[[], DescribedReplayPort],
    ) -> None:
        if type(contract) is not NegotiatedReplayContract:
            raise ReplayAdapterContractError(
                "unsupported_contract", "A negotiated replay contract is required"
            )
        self._contract = negotiate_replay_adapter(
            getattr(contract, "descriptor", None), getattr(contract, "requirements", None)
        )
        if not callable(engine_factory):
            raise ReplayAdapterContractError(
                "invalid_requirements", "engine_factory must be callable"
            )
        self._engine_factory = engine_factory

    def run(self, replay_input: ReplayInput) -> ReplayResult:
        preflight_replay(replay_input)
        provider = self._engine_factory()
        descriptor = getattr(provider, "descriptor", None)
        try:
            negotiate_replay_adapter(descriptor, self._contract.requirements)
        except ReplayAdapterContractError as error:
            raise ReplayAdapterContractError(
                "provider_mismatch", "The actual provider has an invalid or mismatched descriptor"
            ) from error
        if descriptor != self._contract.descriptor:
            raise ReplayAdapterContractError(
                "provider_mismatch",
                "The actual provider descriptor differs from the negotiated one",
            )
        result = provider.run(replay_input)
        return verify_replay_adapter_result(self._contract, replay_input, result)
