"""Immutable read-only DTO audit receipts over owned snapshot/stream ports.

This service does not open files, grant execution, parse DTOs or reset budgets.
Actual inputs and the contract are fixed by the separate domain entrypoint.
"""

import hashlib
import json
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Protocol, cast

from tickwitness.domain.data_evidence.sealed_dto_audit import (
    SealedDtoAuditValidationError,
    SyntheticDtoAuditBinding,
    audit_sealed_dto_streams,
    audit_synthetic_dto_streams,
)

type Row = dict[str, object]

CONTRACT_SHA256 = "db839977113c2da6f7d9e300c6ea5ecd68434bc3561d12f55f248baafb07677c"
MAX_RECEIPT_BYTES = 1_048_576
_ACTUAL_SIZES = {"source_events": 7_199_395, "dispositions": 15_178_575}
_ROLES = ("source_events", "dispositions")


def _failure(code: str, role: str = "binding") -> SealedDtoAuditValidationError:
    return SealedDtoAuditValidationError(
        code, input_role=role, dto_ordinal=None, field_pointer="/input_immutability"
    )


def _integer_string(value: object, *, signed: bool) -> bool:
    if type(value) is not str or len(value) > 20:
        return False
    pattern = r"-?(0|[1-9][0-9]*)" if signed else r"0|[1-9][0-9]*"
    if re.fullmatch(pattern, value) is None or value == "-0":
        return False
    number = int(value)
    return -(1 << 63) <= number < (1 << 63) if signed else 0 <= number < (1 << 64)


@dataclass(frozen=True, slots=True)
class SealedDtoSnapshot:
    """Owned descriptor metadata, separate from any market/source timestamp."""

    device: str
    inode: str
    size_bytes: int
    mtime_ns: str

    def __post_init__(self) -> None:
        if (
            not _integer_string(self.device, signed=False)
            or not _integer_string(self.inode, signed=False)
            or type(self.size_bytes) is not int
            or not 0 <= self.size_bytes < (1 << 63)
            or not _integer_string(self.mtime_ns, signed=True)
        ):
            raise _failure("IMMUTABILITY_UNKNOWN")

    def document(self) -> Row:
        """Describe metadata without opening or rereading its file."""
        return {
            "device": self.device,
            "inode": self.inode,
            "size_bytes": self.size_bytes,
            "mtime_ns": self.mtime_ns,
        }


class SealedDtoReadPort(Protocol):
    """A supervisor-owned regular read-only descriptor, never an arbitrary path."""

    def initial_snapshot(self) -> SealedDtoSnapshot: ...

    def chunks(self) -> Iterable[bytes]: ...

    def final_snapshot(self) -> SealedDtoSnapshot: ...


def _snapshot(port: SealedDtoReadPort, role: str, *, final: bool) -> SealedDtoSnapshot | None:
    try:
        result = port.final_snapshot() if final else port.initial_snapshot()
        if type(result) is not SealedDtoSnapshot:
            return None
        # A forged/mutated object cannot bypass the declared snapshot representation.
        result.__post_init__()
        return result
    except Exception:
        # Third-party reader errors may contain paths, credentials or raw values.
        # Only a fixed status leaves the application boundary.
        return None


def _chunks(port: SealedDtoReadPort) -> Iterator[bytes]:
    # Defer a failing chunks() call until inside the domain's safe iterator handling.
    yield from port.chunks()


def _request(value: str) -> None:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise SealedDtoAuditValidationError(
            "INVALID_BINDING",
            input_role="binding",
            dto_ordinal=None,
            field_pointer="/request_sha256",
        )


def _canonical(document: Row) -> bytes:
    try:
        encoded = json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise _failure("RESULT_LIMIT_EXCEEDED") from None
    if len(encoded) > MAX_RECEIPT_BYTES:
        raise _failure("RESULT_LIMIT_EXCEEDED")
    return encoded


def _inspect(
    source_events: SealedDtoReadPort,
    dispositions: SealedDtoReadPort,
    *,
    request_sha256: str,
    sizes: dict[str, int],
    kernel: Callable[[Iterable[bytes], Iterable[bytes]], Row],
) -> bytes:
    _request(request_sha256)
    ports = {"source_events": source_events, "dispositions": dispositions}
    initial: dict[str, SealedDtoSnapshot] = {}
    for role in _ROLES:
        stamp = _snapshot(ports[role], role, final=False)
        if stamp is None:
            raise _failure("IMMUTABILITY_UNKNOWN", role)
        if stamp.size_bytes != sizes[role]:
            raise _failure("INPUT_IDENTITY_MISMATCH", role)
        initial[role] = stamp

    document = kernel(_chunks(source_events), _chunks(dispositions))
    # Only the service that consumed the kernel result may commit these reserved fields.
    immutable: Row = {"status": "VERIFIED"}
    changed, unknown = False, False
    for role in _ROLES:
        final = _snapshot(ports[role], role, final=True)
        status = "UNKNOWN" if final is None else "VERIFIED" if final == initial[role] else "CHANGED"
        changed |= status == "CHANGED"
        unknown |= status == "UNKNOWN"
        immutable[role] = {
            "status": status,
            "initial_snapshot": initial[role].document(),
            "final_snapshot": final.document() if final is not None else None,
        }
    immutable["status"] = "CHANGED" if changed else "UNKNOWN" if unknown else "VERIFIED"
    document["input_immutability"] = immutable
    if changed or unknown:
        # Preserve the domain's true validated counters; metadata cannot fabricate a tail.
        document["completion"] = "REFUSED" if changed else "INCOMPLETE"
        findings = cast("Row", document["findings"])
        samples = cast("list[Row]", findings["samples"])
        findings["total_observed"] = cast("int", findings["total_observed"]) + 1
        if len(samples) < 32:
            samples.append(
                {
                    "code": "INPUT_CHANGED" if changed else "IMMUTABILITY_UNKNOWN",
                    "input_role": "binding",
                    "dto_ordinal": None,
                    "field_pointer": "/input_immutability",
                }
            )
        else:
            findings["truncated"] = True
    return _canonical(document)


@dataclass(frozen=True, slots=True, init=False)
class SealedDtoAuditInspection:
    """Compute the actual fixed-input audit once; accept neither reports nor pins."""

    canonical_bytes: bytes

    def __init__(
        self,
        source_events: SealedDtoReadPort,
        dispositions: SealedDtoReadPort,
        *,
        request_sha256: str,
    ) -> None:
        def kernel(events: Iterable[bytes], rows: Iterable[bytes]) -> Row:
            return audit_sealed_dto_streams(
                events,
                rows,
                contract_sha256=CONTRACT_SHA256,
                request_sha256=request_sha256,
            )

        encoded = _inspect(
            source_events,
            dispositions,
            request_sha256=request_sha256,
            sizes=_ACTUAL_SIZES,
            kernel=kernel,
        )
        object.__setattr__(self, "canonical_bytes", encoded)

    @property
    def inspection_id(self) -> str:
        """Hash a committed receipt; this getter never reopens an input."""
        return hashlib.sha256(self.canonical_bytes).hexdigest()

    @property
    def document(self) -> Row:
        """Return a detached deep copy, without parsing the DTOs again."""
        return cast("Row", json.loads(self.canonical_bytes.decode("utf-8")))


def inspect_sealed_dto_audit(
    source_events: SealedDtoReadPort,
    dispositions: SealedDtoReadPort,
    *,
    request_sha256: str,
) -> SealedDtoAuditInspection:
    """Inspect only the exact two sealed actual inputs, with no execution authority."""
    return SealedDtoAuditInspection(source_events, dispositions, request_sha256=request_sha256)


def inspect_synthetic_dto_audit(
    source_events: SealedDtoReadPort,
    dispositions: SealedDtoReadPort,
    *,
    binding: SyntheticDtoAuditBinding,
    request_sha256: str,
) -> SealedDtoAuditInspection:
    """Inspect an independent synthetic fixture; never confer actual-source identity."""
    if type(binding) is not SyntheticDtoAuditBinding:
        raise SealedDtoAuditValidationError(
            "INVALID_BINDING",
            input_role="binding",
            dto_ordinal=None,
            field_pointer="/input_profile",
        )

    def kernel(events: Iterable[bytes], rows: Iterable[bytes]) -> Row:
        return audit_synthetic_dto_streams(
            events,
            rows,
            binding=binding,
            contract_sha256=CONTRACT_SHA256,
            request_sha256=request_sha256,
        )

    encoded = _inspect(
        source_events,
        dispositions,
        request_sha256=request_sha256,
        sizes={
            "source_events": binding.source_events_bytes,
            "dispositions": binding.dispositions_bytes,
        },
        kernel=kernel,
    )
    result = object.__new__(SealedDtoAuditInspection)
    object.__setattr__(result, "canonical_bytes", encoded)
    return result
