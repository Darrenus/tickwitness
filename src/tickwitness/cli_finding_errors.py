"""Opt-in bounded reading aids for existing typed finding verification refusals."""

import json

from tickwitness.application.research import ConfirmationAccessDenied
from tickwitness.domain.evidence.run_records import EvidenceValidationError
from tickwitness.domain.evidence.tagged_finding_report import TaggedFindingIneligibleError
from tickwitness.infrastructure.evidence_bundles import BundleError, BundleNotFoundError
from tickwitness.infrastructure.tagged_finding_bundles import TaggedFindingMissingObjectError

MAX_REFUSAL_BYTES = 16_384
FINDING_REFUSAL_EXCEPTIONS = (
    ConfirmationAccessDenied,
    EvidenceValidationError,
    BundleError,
    OSError,
)
_BOUNDARY = (
    "Verification did not complete; this is not evidence of no counterexample.\n"
    "Live consumed and remaining budget are UNKNOWN; no retry or refund is authorized.\n"
)


def _refusal_route(error: Exception) -> tuple[int, str, str, bool]:
    if isinstance(error, ConfirmationAccessDenied):
        return (
            5,
            "confirmation_access_denied",
            "Confirmation is unavailable here. Do not bypass split controls.",
            False,
        )
    if isinstance(error, TaggedFindingIneligibleError):
        return (
            error.exit_code,
            error.code,
            "The source pair is valid, but this report authority cannot issue a finding for it. "
            "Retain the pair; do not treat the refusal as damaged evidence.",
            False,
        )
    if isinstance(error, EvidenceValidationError):
        return (
            2,
            "invalid_research_evidence",
            "Evidence or pin/profile is invalid. Retain originals and independently check "
            "the complete package and pin.",
            False,
        )
    if isinstance(error, BundleNotFoundError):
        return (
            4,
            "research_evidence_not_found",
            "Locate the complete original directory. Do not create an empty replacement.",
            False,
        )
    if (
        isinstance(error, TaggedFindingMissingObjectError)
        and error.reason == "tagged_finding_object_missing"
    ):
        return (
            3,
            "research_store_integrity_or_io_failure",
            "Request the complete sealed package matching the independently obtained pin. "
            "Do not patch individual objects.",
            True,
        )
    if isinstance(error, BundleError):
        return (
            3,
            "research_store_integrity_or_io_failure",
            "Preserve the package and diagnostic. Integrity/IO is unresolved; "
            "no automatic repair is authorized.",
            False,
        )
    if isinstance(error, OSError):
        return (
            3,
            "io_failure",
            "Preserve the diagnostic and inspect access/storage outside this command. "
            "No automatic repair is authorized.",
            False,
        )
    raise TypeError("Unsupported finding refusal type")


def render_finding_refusal(error: Exception) -> tuple[int, str]:
    """Render a whole refusal without IO, changing neither its route nor its exit."""
    exit_code, code, guidance, missing_leaf = _refusal_route(error)
    heading = f"Finding verification refused\nExit: {exit_code}\nCode: {code}\n\n"
    fallback = (
        heading
        + "Details omitted: exceeded the 16384-byte limit or could not be serialized.\n"
        + _BOUNDARY
        + "Retain original evidence and diagnostics. No automatic repair was attempted.\n"
    )
    try:
        context: dict[str, object] = {"code": code, "message": str(error)}
        if isinstance(error, TaggedFindingIneligibleError):
            context.update(
                reason=error.reason,
                source_pair_bundle_id=error.source_pair_bundle_id,
                finding_issued=False,
            )
        if missing_leaf:
            assert isinstance(error, TaggedFindingMissingObjectError)
            context.update(
                reason=error.reason,
                role=error.role,
                roles=list(error.roles),
                sha256=error.sha256,
            )
        details = json.dumps(context, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2)
        rendered = (
            heading
            + _BOUNDARY
            + "\nGuidance\n"
            + guidance
            + "\n\nDetails (escaped JSON data)\n```json\n"
            + details
            + "\n```\n"
        )
        if len(rendered.encode("utf-8")) > MAX_REFUSAL_BYTES:
            return exit_code, fallback
    except (TypeError, ValueError, OverflowError, RecursionError):
        return exit_code, fallback
    return exit_code, rendered
