"""Group complete supplied DTO bytes without file, custody or mapping authority."""

from dataclasses import dataclass

from tickwitness.domain.data_evidence.actual_spot_source_mapping import (
    _PARENT_BYTES,
    _PARENT_RECORDS,
    _RECORD_BYTES,
    _SOURCE_BYTES,
    _SOURCE_RECORDS,
    DtoLine,
    _Carrier,
    _Event,
    _event,
    _fail,
    _Parent,
    _parent,
)


def _check_lines(lines: tuple[DtoLine, ...], *, nonempty: bool = False) -> None:
    if (
        type(lines) is not tuple
        or (nonempty and not lines)
        or any(
            type(line) is not DtoLine
            or type(line.ordinal) is not int
            or line.ordinal < 0
            or type(line.raw) is not bytes
            for line in lines
        )
    ):
        _fail("INVALID_CONTEXT")


@dataclass(frozen=True, slots=True)
class ActualInputCarrier:
    """Original role-global DTO coordinates, with no validation credential."""

    events: tuple[DtoLine, ...]
    parents: tuple[DtoLine, ...]

    def __post_init__(self) -> None:
        _check_lines(self.events)
        _check_lines(self.parents, nonempty=True)


@dataclass(frozen=True, slots=True)
class ActualInputGrouping:
    """Immutable supplied-byte groups, never proof of physical source completeness."""

    carriers: tuple[ActualInputCarrier, ...]

    def __post_init__(self) -> None:
        if type(self.carriers) is not tuple or any(
            type(carrier) is not ActualInputCarrier for carrier in self.carriers
        ):
            _fail("INVALID_CONTEXT")

    @property
    def source_event_count(self) -> int:
        return sum(len(carrier.events) for carrier in self.carriers)

    @property
    def parent_disposition_count(self) -> int:
        return sum(len(carrier.parents) for carrier in self.carriers)


def _record_limits(raw: bytes, maximum: int) -> None:
    candidates = raw.count(b"\n") + int(bool(raw) and not raw.endswith(b"\n"))
    if candidates > maximum:
        _fail("SOURCE_LIMIT")
    start = 0
    while start < len(raw):
        end = raw.find(b"\n", start)
        end = len(raw) if end < 0 else end + 1
        if end - start > _RECORD_BYTES:
            _fail("SOURCE_LIMIT")
        start = end


def _lines(raw: bytes) -> tuple[DtoLine, ...]:
    lines: list[DtoLine] = []
    start = 0
    while start < len(raw):
        end = raw.find(b"\n", start)
        end = len(raw) if end < 0 else end + 1
        lines.append(DtoLine(len(lines), raw[start:end]))
        start = end
    return tuple(lines)


def _global_identity(events: tuple[_Event, ...], parents: tuple[_Parent, ...]) -> None:
    hashes: dict[str, str] = {}
    line_coordinates: dict[tuple[str, int], _Carrier] = {}
    offset_coordinates: dict[tuple[str, int], _Carrier] = {}
    records_by_role: tuple[tuple[_Parent | _Event, ...], ...] = (parents, events)
    for records in records_by_role:
        for record in records:
            carrier = record.origin.carrier
            line = (carrier.raw_path, carrier.line_number)
            offset = (carrier.raw_path, carrier.byte_offset)
            if (
                hashes.setdefault(carrier.raw_path, carrier.raw_sha256) != carrier.raw_sha256
                or line_coordinates.setdefault(line, carrier) != carrier
                or offset_coordinates.setdefault(offset, carrier) != carrier
            ):
                _fail("SOURCE_TOPOLOGY_FAILURE")


def _parent_groups(parents: tuple[_Parent, ...]) -> list[list[_Parent]]:
    groups: list[list[_Parent]] = []
    seen: set[_Carrier] = set()
    for parent in parents:
        carrier = parent.origin.carrier
        if parent.kind == "line":
            if carrier in seen:
                _fail("SOURCE_TOPOLOGY_FAILURE")
            seen.add(carrier)
            groups.append([parent])
        elif (
            not groups
            or groups[-1][0].origin.carrier != carrier
            or parent.origin.row_index != len(groups[-1]) - 1
        ):
            _fail("SOURCE_TOPOLOGY_FAILURE")
        else:
            groups[-1].append(parent)
    return groups


def _source_groups(
    events: tuple[_Event, ...], parent_groups: list[list[_Parent]]
) -> tuple[list[list[_Event]], bool]:
    ordinals = {group[0].origin.carrier: index for index, group in enumerate(parent_groups)}
    groups: list[list[_Event]] = [[] for _ in parent_groups]
    seen: set[_Carrier] = set()
    current: _Carrier | None = None
    previous_row = -1
    previous_known_ordinal = -1
    missing_parent = False
    for event in events:
        carrier = event.origin.carrier
        ordinal = ordinals.get(carrier)
        if carrier != current:
            if carrier in seen:
                _fail("SOURCE_TOPOLOGY_FAILURE")
            seen.add(carrier)
            current = carrier
            previous_row = -1
            if ordinal is not None:
                if ordinal <= previous_known_ordinal:
                    _fail("SOURCE_TOPOLOGY_FAILURE")
                previous_known_ordinal = ordinal
        row = event.origin.row_index
        if row is None or row <= previous_row:
            _fail("SOURCE_TOPOLOGY_FAILURE")
        previous_row = row
        if ordinal is None:
            missing_parent = True
        else:
            groups[ordinal].append(event)
    return groups, missing_parent


def _exact_joins(
    events: list[list[_Event]], parents: list[list[_Parent]], *, missing_parent: bool
) -> None:
    if missing_parent:
        _fail("SOURCE_JOIN_FAILURE")
    for source_group, parent_group in zip(events, parents, strict=True):
        source_rows = {event.origin.row_index for event in source_group}
        applied_rows = {
            parent.origin.row_index for parent in parent_group[1:] if parent.status == "applied"
        }
        if source_rows != applied_rows or (applied_rows and parent_group[0].status != "parsed"):
            _fail("SOURCE_JOIN_FAILURE")


def group_actual_inputs(events_raw: bytes, parents_raw: bytes) -> ActualInputGrouping:
    """Validate every supplied record before atomically returning original groups.

    Bytes supplied by a caller cannot establish file EOF, custody, source truth,
    permission, effective runtime bounds or any authority to publish or execute.
    """
    if type(events_raw) is not bytes or type(parents_raw) is not bytes:
        _fail("INVALID_CONTEXT")
    if len(events_raw) > _SOURCE_BYTES or len(parents_raw) > _PARENT_BYTES:
        _fail("SOURCE_LIMIT")
    _record_limits(events_raw, _SOURCE_RECORDS)
    _record_limits(parents_raw, _PARENT_RECORDS)

    events = tuple(_event(line) for line in _lines(events_raw))
    parents = tuple(_parent(line) for line in _lines(parents_raw))
    _global_identity(events, parents)
    parent_groups = _parent_groups(parents)
    event_groups, missing_parent = _source_groups(events, parent_groups)
    _exact_joins(event_groups, parent_groups, missing_parent=missing_parent)
    return ActualInputGrouping(
        tuple(
            ActualInputCarrier(
                tuple(event.line for event in source_group),
                tuple(parent.line for parent in parent_group),
            )
            for source_group, parent_group in zip(event_groups, parent_groups, strict=True)
        )
    )
