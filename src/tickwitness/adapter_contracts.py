"""Pure replay adapter negotiation and trusted local execution contracts.

Importing this facade does not discover providers or load an optional engine.
"""

from tickwitness.application.replay_plugins import ContractReplayAdapter, DescribedReplayPort
from tickwitness.domain.replay.adapter_contracts import (
    NegotiatedReplayContract,
    ReplayAdapterContractError,
    ReplayAdapterDescriptor,
    ReplayAdapterRequirements,
    negotiate_replay_adapter,
    verify_replay_adapter_result,
)

__all__ = [
    "ContractReplayAdapter",
    "DescribedReplayPort",
    "NegotiatedReplayContract",
    "ReplayAdapterContractError",
    "ReplayAdapterDescriptor",
    "ReplayAdapterRequirements",
    "negotiate_replay_adapter",
    "verify_replay_adapter_result",
]
