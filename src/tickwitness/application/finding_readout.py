"""Internal reading projection of freshly and completely verified finding evidence.

This view is neither an evidence input format nor an authentication capability.
Live budget balances cannot be inferred from the two recorded witnesses.
"""

from dataclasses import dataclass
from typing import cast

from tickwitness.application.tagged_findings import verify_finding_package
from tickwitness.application.tagged_pair_evidence import TaggedPairPackage
from tickwitness.domain.evidence.run_records import EvidenceValidationError, canonical, parse
from tickwitness.domain.research_contracts.tagged_finding_protocol import (
    FINDING_LIMITATIONS,
    FINDING_REPORT_POLICY,
    FINDING_SCOPE,
)

READOUT_SECTIONS = (
    "identities",
    "claim",
    "scope",
    "model",
    "strategy",
    "witnesses",
    "findings",
    "coverage",
    "budget",
    "finalization",
    "verification",
    "limitations",
)
WITNESS_FIELDS = (
    "role",
    "policy_id",
    "run_id",
    "attempt_id",
    "attempt_index",
    "intent_id",
    "result_sha256",
    "evaluation_sha256",
    "truth",
)
VERIFICATION_FIELDS = (
    "integrity_verified",
    "bindings_verified",
    "source_revalidated",
    "queue_execution_audited",
    "findings_recomputed",
    "native_replayed",
    "author_signature_verified",
    "human_domain_approval_verified",
    "original_publication_verified",
    "confirmation_reference_checked",
    "full_attempt_ledger_checked",
    "ledger_commitment_checked",
)
_RECEIPT_FIELDS = {
    "bundle_id",
    "source_pair_bundle_id",
    "finding_protocol_id",
    "report_id",
    "report",
    "finalization_status",
    "finalization_basis",
    *VERIFICATION_FIELDS,
}
_MAX_VIEW_BYTES = 512 * 1024
_REPORT_FIELDS = {
    "kind",
    "schema_version",
    "report_policy",
    "finding_protocol",
    "finding_protocol_id",
    "subject_protocol_id",
    "claim_revision_id",
    "source_pair_bundle_id",
    "assessment",
    "assessment_id",
    "evidence_bindings",
    "scope",
    "execution_status",
    "finalization",
    "findings",
    "completeness",
    "limitations",
}
_SCOPE_BINDINGS = {
    "finding_protocol_id",
    "subject_protocol_id",
    "claim_revision_id",
    "source_protocol_id",
    "dataset_id",
    "normalized_sha256",
    "gross_constraint_id",
    "source_pair_bundle_id",
    "assessment_id",
    "witness_pair_id",
    "model_id",
    "projection_id",
    "intervention_id",
    "evaluated_policy_ids",
}


@dataclass(frozen=True, slots=True)
class FindingReadout:
    """Immutable internal presentation data, not independently verified evidence."""

    canonical_bytes: bytes

    def __post_init__(self) -> None:
        if self.document.keys() != set(READOUT_SECTIONS):
            raise EvidenceValidationError("Finding readout has missing or unsupported sections")

    @property
    def document(self) -> dict[str, object]:
        return parse(self.canonical_bytes, limit=_MAX_VIEW_BYTES)


def read_finding_readout(
    package: TaggedPairPackage,
    *,
    expected_bundle_id: str | None = None,
    split: str = "development",
) -> FindingReadout:
    """Verify the entire package once, then project its exact supported facts."""
    receipt = verify_finding_package(package, expected_bundle_id=expected_bundle_id, split=split)
    if receipt.keys() != _RECEIPT_FIELDS:
        raise EvidenceValidationError("Unsupported verified finding receipt fields")
    report = cast("dict[str, object]", receipt["report"])
    scope = cast("dict[str, object]", report["scope"])
    if (
        report.keys() != _REPORT_FIELDS
        or report["kind"] != "tagged_finding_report_v1"
        or type(report["schema_version"]) is not int
        or report["schema_version"] != 1
        or report["report_policy"] != FINDING_REPORT_POLICY
        or receipt["finalization_status"] != "FINAL"
        or receipt["finalization_basis"] != "sealed_finding_evidence_content_v1"
        or report["finalization"]
        != {"source_evidence_state": "CONTENT_CLOSED", "report_publication_state": "UNASSERTED"}
        or report["execution_status"] != "completed"
        or report["limitations"] != list(FINDING_LIMITATIONS)
        or scope.keys() != FINDING_SCOPE.keys() | _SCOPE_BINDINGS
        or canonical({key: scope[key] for key in FINDING_SCOPE}) != canonical(FINDING_SCOPE)
        or any(
            type(receipt[key]) is not bool or receipt[key] is not (index < 5)
            for index, key in enumerate(VERIFICATION_FIELDS)
        )
    ):
        raise EvidenceValidationError("Unsupported verified finding readout profile")
    protocol = cast("dict[str, object]", report["finding_protocol"])
    subject = cast("dict[str, object]", protocol["subject_protocol"])
    assessment = cast("dict[str, object]", report["assessment"])
    identities: dict[str, object] = {
        key: receipt[key]
        for key in ("bundle_id", "source_pair_bundle_id", "finding_protocol_id", "report_id")
    }
    identities.update(
        {
            key: scope[key]
            for key in (
                "subject_protocol_id",
                "claim_revision_id",
                "dataset_id",
                "normalized_sha256",
                "gross_constraint_id",
                "assessment_id",
                "witness_pair_id",
            )
        }
    )
    identities["title"] = protocol["title"]
    return FindingReadout(
        canonical(
            {
                "identities": identities,
                "claim": subject["claim"],
                "scope": scope,
                "model": {"model": subject["model"], "parameter_basis": subject["parameter_basis"]},
                "strategy": subject["strategy"],
                "witnesses": [
                    {key: run[key] for key in WITNESS_FIELDS}
                    for run in cast("list[dict[str, object]]", assessment["runs"])
                ],
                "findings": [
                    {key: finding[key] for key in ("type", "conclusion_target", "witnesses")}
                    for finding in cast("list[dict[str, object]]", report["findings"])
                ],
                "coverage": report["completeness"],
                "budget": {
                    "declared": subject["budget"],
                    "consumed": "UNKNOWN",
                    "remaining": "UNKNOWN",
                },
                "finalization": {
                    "finalization_status": receipt["finalization_status"],
                    "finalization_basis": receipt["finalization_basis"],
                    "execution_status": report["execution_status"],
                    **cast("dict[str, object]", report["finalization"]),
                },
                "verification": {key: receipt[key] for key in VERIFICATION_FIELDS},
                "limitations": report["limitations"],
            }
        )
    )
