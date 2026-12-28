"""Request-only, cached receipt for a bounded original synthetic prefix query."""

import hashlib
import json
from dataclasses import dataclass
from typing import cast

from tickwitness.domain.data_evidence.spot_prefix_query import (
    CONTRACT_SHA256,
    MAPPING_CONTRACT_SHA256,
    MAX_RESULT_BYTES,
    PRODUCT_SPOT_CONTRACT_SHA256,
    SpotPrefixQueryValidationError,
    query_synthetic_spot_prefix,
    validate_synthetic_spot_cutoffs,
)
from tickwitness.domain.data_evidence.spot_source_mapping import map_synthetic_spot_transcript
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    SpotSourceMappingValidationError,
)

type Row = dict[str, object]


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def _fingerprint(raw: bytes) -> Row:
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


@dataclass(frozen=True, slots=True, init=False)
class SpotPrefixQueryInspection:
    """Derive once, independently verify once in the core, then cache exact bytes."""

    canonical_bytes: bytes

    def __init__(self, request: bytes, *, carrier_prefix: int, utc_ceiling_ns: int) -> None:
        validate_synthetic_spot_cutoffs(
            carrier_prefix=carrier_prefix, utc_ceiling_ns=utc_ceiling_ns
        )
        try:
            mapped = map_synthetic_spot_transcript(request)
        except SpotSourceMappingValidationError as error:
            raise SpotPrefixQueryValidationError("INVALID_MAPPING_BUNDLE", "/") from error
        observations = mapped.observations_bytes
        crosswalk = mapped.crosswalk_bytes
        manifest = mapped.manifest_bytes
        core = query_synthetic_spot_prefix(
            request,
            observations,
            crosswalk,
            manifest,
            carrier_prefix=carrier_prefix,
            utc_ceiling_ns=utc_ceiling_ns,
        )
        document = {
            "format_id": "tickwitness.synthetic-spot-prefix-receipt.v1",
            "schema_version": 1,
            "contract_sha256": CONTRACT_SHA256,
            "mapping_contract_sha256": MAPPING_CONTRACT_SHA256,
            "product_spot_contract_sha256": PRODUCT_SPOT_CONTRACT_SHA256,
            "source_role": "ORIGINAL_SYNTHETIC",
            "case_id": core["case_id"],
            "input_fingerprints": {
                "request": _fingerprint(request),
                "observations": _fingerprint(observations),
                "crosswalk": _fingerprint(crosswalk),
                "manifest": _fingerprint(manifest),
            },
            "core": core,
        }
        encoded = _canonical(document)
        if len(encoded) > MAX_RESULT_BYTES:
            raise SpotPrefixQueryValidationError("OUTPUT_LIMIT", "/")
        object.__setattr__(self, "canonical_bytes", encoded)

    @property
    def inspection_id(self) -> str:
        """Identify all exact receipt bytes, including full-input fingerprints."""
        return hashlib.sha256(self.canonical_bytes).hexdigest()

    @property
    def document(self) -> Row:
        """Return a detached receipt; never derive, verify or replay again."""
        return cast("Row", json.loads(self.canonical_bytes))

    @property
    def projection_document(self) -> Row:
        """Return the complete detached core, including its ID, projection and gates."""
        return cast("Row", self.document["core"])

    @property
    def projection_id(self) -> str:
        """Identify the selected prefix core without the full-input fingerprints."""
        return cast("str", self.projection_document["projection_id"])


def query_synthetic_spot(
    request: bytes, *, carrier_prefix: int, utc_ceiling_ns: int
) -> SpotPrefixQueryInspection:
    """Query a declared synthetic model without worker, research or store authority."""
    return SpotPrefixQueryInspection(
        request, carrier_prefix=carrier_prefix, utc_ceiling_ns=utc_ceiling_ns
    )
