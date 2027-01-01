"""Map supplied DTO bytes into carrier-local drafts without source authority."""

import re
from dataclasses import dataclass

from tickwitness.domain.data_evidence.actual_spot_input_grouping import (
    ActualInputGrouping,
    group_actual_inputs,
)
from tickwitness.domain.data_evidence.actual_spot_source_mapping import (
    _IDENTIFIER,
    _INT64_MAX,
    _OUTPUT_BYTES,
    ActualCarrierResult,
    _fail,
    map_actual_carrier,
)


@dataclass(frozen=True, slots=True)
class ActualInputMapping:
    """Aligned internal drafts; construction supplies no validation credential."""

    grouping: ActualInputGrouping
    carrier_results: tuple[ActualCarrierResult, ...]
    next_segment: int

    def __post_init__(self) -> None:
        if (
            type(self.grouping) is not ActualInputGrouping
            or type(self.carrier_results) is not tuple
            or len(self.carrier_results) != len(self.grouping.carriers)
            or type(self.next_segment) is not int
            or not 0 <= self.next_segment <= _INT64_MAX
        ):
            _fail("INVALID_CONTEXT")
        for result in self.carrier_results:
            if type(result) is not ActualCarrierResult:
                _fail("INVALID_CONTEXT")


def map_actual_inputs(
    events_raw: bytes,
    parents_raw: bytes,
    *,
    source_profile_semantics_id: str,
    segment_before: int = 0,
) -> ActualInputMapping:
    """Group all supplied records before retaining each carrier-local result.

    Supplied bytes do not prove file EOF, custody, permission or source truth.
    Local draft and link indices remain within each carrier result; this is
    neither a global crosswalk nor an accepted observation bundle.
    """
    if (
        type(source_profile_semantics_id) is not str
        or re.fullmatch(_IDENTIFIER, source_profile_semantics_id) is None
        or type(segment_before) is not int
        or not 0 <= segment_before <= _INT64_MAX
    ):
        _fail("INVALID_CONTEXT")

    grouping = group_actual_inputs(events_raw, parents_raw)
    results: list[ActualCarrierResult] = []
    next_segment = segment_before
    draft_bytes = 0
    link_bytes = 0
    for carrier in grouping.carriers:
        result = map_actual_carrier(
            carrier.events,
            carrier.parents,
            source_profile_semantics_id=source_profile_semantics_id,
            segment_before=next_segment,
        )
        draft_bytes += sum(map(len, result.draft_records))
        link_bytes += len(result.carrier_link) + sum(map(len, result.atom_links))
        if draft_bytes > _OUTPUT_BYTES or link_bytes > _OUTPUT_BYTES:
            _fail("SOURCE_LIMIT")
        results.append(result)
        next_segment = result.next_segment

    return ActualInputMapping(grouping, tuple(results), next_segment)
