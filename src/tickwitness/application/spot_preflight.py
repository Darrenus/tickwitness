"""Immutable synthetic spot inspection over the native-free domain kernel."""

import hashlib
import json
from dataclasses import dataclass
from typing import cast

from tickwitness.domain.data_evidence.spot_preflight import (
    MAX_RESULT_BYTES,
    SpotPreflightValidationError,
    inspect_spot_fixture,
)

type Row = dict[str, object]


@dataclass(frozen=True, slots=True, init=False)
class SpotPreflightInspection:
    """Compute once from a request; never accept an injected report or cache."""

    canonical_bytes: bytes

    def __init__(self, request: bytes) -> None:
        document = inspect_spot_fixture(request)
        try:
            encoded = json.dumps(
                document,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeError, RecursionError) as error:
            raise SpotPreflightValidationError("INVALID_TYPE_OR_VALUE", "/receipt") from error
        if len(encoded) > MAX_RESULT_BYTES:
            raise SpotPreflightValidationError("OUTPUT_TOO_LARGE", "/receipt")
        object.__setattr__(self, "canonical_bytes", encoded)

    @property
    def inspection_id(self) -> str:
        """Identify the complete canonical receipt, without a self-reference."""
        return hashlib.sha256(self.canonical_bytes).hexdigest()

    @property
    def document(self) -> Row:
        """Return a detached deep copy; getters do not repeat the inspection."""
        return cast("Row", json.loads(self.canonical_bytes.decode("utf-8")))


def inspect_spot_preflight(request: bytes) -> SpotPreflightInspection:
    """Inspect only the bounded synthetic request, without runtime authority."""
    return SpotPreflightInspection(request)
