"""Request-only application boundary for original synthetic observation derivation."""

import hashlib
import json
from dataclasses import dataclass
from typing import cast

from tickwitness.domain.data_evidence.spot_source_mapping import map_synthetic_spot_transcript
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    CONTRACT_SHA256,
    MAX_TRANSPORT_BYTES,
    PRODUCT_SPOT_CONTRACT_SHA256,
    SpotSourceMappingValidationError,
)


@dataclass(frozen=True, slots=True, init=False)
class SpotObservationMapping:
    """Derive once; cache exact artifacts without accepting a trusted report."""

    canonical_bytes: bytes
    observations_bytes: bytes
    crosswalk_bytes: bytes
    manifest_bytes: bytes
    request_sha256: str

    def __init__(self, request: bytes) -> None:
        derived = map_synthetic_spot_transcript(request)
        observations = derived.observations_bytes
        crosswalk = derived.crosswalk_bytes
        manifest = derived.manifest_bytes
        if len(observations) + len(crosswalk) + len(manifest) > 1048576:
            raise SpotSourceMappingValidationError("OUTPUT_LIMIT", "/")
        document = {
            "format_id": "tickwitness.synthetic-spot-source-derivation.v1",
            "schema_version": 1,
            "contract_sha256": CONTRACT_SHA256,
            "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
            "request_sha256": derived.request_sha256,
            "observations_jsonl": observations.decode("utf-8"),
            "crosswalk_jsonl": crosswalk.decode("utf-8"),
            "manifest_json": manifest.decode("utf-8"),
        }
        encoded = json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("utf-8")
        if len(encoded) > MAX_TRANSPORT_BYTES:
            raise SpotSourceMappingValidationError("OUTPUT_LIMIT", "/")
        for name, value in (
            ("canonical_bytes", encoded),
            ("observations_bytes", observations),
            ("crosswalk_bytes", crosswalk),
            ("manifest_bytes", manifest),
            ("request_sha256", derived.request_sha256),
        ):
            object.__setattr__(self, name, value)

    @property
    def mapping_id(self) -> str:
        """Identify exact transport bytes without a self-referential field."""
        return hashlib.sha256(self.canonical_bytes).hexdigest()

    @property
    def document(self) -> dict[str, object]:
        """Return a detached transport view, retaining the artifact strings."""
        return cast("dict[str, object]", json.loads(self.canonical_bytes))

    @property
    def manifest_document(self) -> dict[str, object]:
        """Return a detached manifest; no parsing of source or remapping occurs."""
        return cast("dict[str, object]", json.loads(self.manifest_bytes))


def derive_synthetic_spot(request: bytes) -> SpotObservationMapping:
    """Derive synthetic records without store, worker or research authority."""
    return SpotObservationMapping(request)
