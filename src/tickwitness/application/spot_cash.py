"""Immutable inspections of declared synthetic funded CASH accounting."""

import hashlib
import json
from dataclasses import dataclass
from typing import cast

from tickwitness.domain.replay.spot_cash import (
    MAX_RESULT_BYTES,
    SpotCashValidationError,
    inspect_cash_transcript,
)

type Row = dict[str, object]


@dataclass(frozen=True, slots=True, init=False)
class SpotCashInspection:
    """Compute from request bytes once, without a caller-supplied report or cache."""

    canonical_bytes: bytes

    def __init__(self, request: bytes) -> None:
        document = inspect_cash_transcript(request)
        try:
            encoded = json.dumps(
                document,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeError, RecursionError) as error:
            raise SpotCashValidationError("INTERNAL_INVARIANT", "/") from error
        if len(encoded) > MAX_RESULT_BYTES:
            raise SpotCashValidationError("RESULT_SIZE_LIMIT", "/")
        object.__setattr__(self, "canonical_bytes", encoded)

    @property
    def inspection_id(self) -> str:
        """Identify all canonical receipt bytes without a self-referential field."""
        return hashlib.sha256(self.canonical_bytes).hexdigest()

    @property
    def document(self) -> Row:
        """Return a detached copy; access never repeats the accounting model."""
        return cast("Row", json.loads(self.canonical_bytes.decode("utf-8")))


def inspect_spot_cash(request: bytes) -> SpotCashInspection:
    """Inspect synthetic accounting without acquiring execution authority."""
    return SpotCashInspection(request)
