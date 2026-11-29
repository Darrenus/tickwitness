"""Reading views consume fully reverified recorded findings, never cached claims."""

import builtins
import json
import os
from dataclasses import FrozenInstanceError

import pytest

from tickwitness.application import finding_readout as application
from tickwitness.application.research import ConfirmationAccessDenied
from tickwitness.application.tagged_findings import verify_finding_package
from tickwitness.domain.evidence.run_records import EvidenceValidationError, canonical, digest
from tickwitness.domain.evidence.tagged_finding_report import build_tagged_finding_report
from tickwitness.infrastructure.tagged_finding_bundles import TaggedFindingArtifactBundle

SECTIONS = (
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
WITNESS_KEYS = {
    "role",
    "policy_id",
    "run_id",
    "attempt_id",
    "attempt_index",
    "intent_id",
    "result_sha256",
    "evaluation_sha256",
    "truth",
}
TRUE_FLAGS = {
    "integrity_verified",
    "bindings_verified",
    "source_revalidated",
    "queue_execution_audited",
    "findings_recomputed",
}
FALSE_FLAGS = {
    "native_replayed",
    "author_signature_verified",
    "human_domain_approval_verified",
    "original_publication_verified",
    "confirmation_reference_checked",
    "full_attempt_ledger_checked",
    "ledger_commitment_checked",
}


def guard(monkeypatch):
    from test_tagged_finding_diagnostics_cli import guard as guard_reads

    return guard_reads(monkeypatch)


def artifact_package(artifacts):
    """Close a fixture's immutable IO envelope without filesystem publication."""
    roles = {
        role: {
            "sha256": digest(body),
            "size_bytes": len(body),
            "ref": "objects/sha256/" + digest(body),
        }
        for role, body in artifacts.items()
    }
    return TaggedFindingArtifactBundle(
        canonical(
            {
                "kind": "tagged_finding_evidence_bundle_v1",
                "schema_version": 1,
                "scope": "development_conditional_tagged_findings_v1",
                "roles": roles,
            }
        ),
        tuple(sorted(artifacts.items())),
    )


def finding_package(case="false_false"):
    """Reuse original recorded callbacks; building metadata is not a new run."""
    from test_tagged_finding_report import authority, finding_pair

    pair = finding_pair(case)
    protocol = authority(pair)
    report = build_tagged_finding_report(protocol, pair)
    return artifact_package(
        {
            **pair,
            "finding_protocol": protocol.canonical_bytes,
            "finding_report": report.canonical_bytes,
        }
    )


@pytest.mark.parametrize(
    ("case", "types", "truths"),
    [
        ("false_false", ["COUNTEREXAMPLE_FOUND"], [False, False]),
        ("true_false", ["NOT_IDENTIFIABLE_WITHIN_MODEL", "COUNTEREXAMPLE_FOUND"], [True, False]),
        ("true_true", ["NO_COUNTEREXAMPLE_FOUND"], [True, True]),
    ],
)
def test_recorded_findings_project_exact_facts_after_one_complete_verification(
    monkeypatch, case, types, truths
):
    package = finding_package(case)
    receipt = verify_finding_package(package, expected_bundle_id=package.bundle_id)
    report = receipt["report"]
    subject = report["finding_protocol"]["subject_protocol"]
    before = package.manifest_bytes, package.artifacts
    real_verify = application.verify_finding_package
    calls = []

    def verify_once(value, **options):
        calls.append((value, options))
        return real_verify(value, **options)

    attempts = guard(monkeypatch)
    monkeypatch.setattr(application, "verify_finding_package", verify_once)

    def forbidden_io(*args, **kwargs):
        attempts.append("application_filesystem_io")
        raise AssertionError("The application receives an already loaded immutable package")

    with monkeypatch.context() as no_io:
        no_io.setattr(builtins, "open", forbidden_io)
        no_io.setattr(os, "open", forbidden_io)
        no_io.setattr(os, "scandir", forbidden_io)
        readout = application.read_finding_readout(package, expected_bundle_id=package.bundle_id)
    assert calls == [(package, {"expected_bundle_id": package.bundle_id, "split": "development"})]
    document = readout.document
    assert set(document) == set(SECTIONS) and application.READOUT_SECTIONS == SECTIONS
    assert document["claim"] == subject["claim"]
    assert document["scope"] == report["scope"]
    assert document["model"] == {
        "model": subject["model"],
        "parameter_basis": subject["parameter_basis"],
    }
    assert document["strategy"] == subject["strategy"]
    assert document["coverage"] == report["completeness"]
    assert document["coverage"]["coverage_complete_for_listed_policies"] is True
    assert document["coverage"]["admissible_world_space_exhausted"] is False
    assert document["coverage"]["full_attempt_history_available"] is False
    assert document["budget"] == {
        "declared": subject["budget"],
        "consumed": "UNKNOWN",
        "remaining": "UNKNOWN",
    }
    if case == "false_false":
        assert subject["budget"] != subject["source_protocol"]["budget"]
    assert document["finalization"] == {
        "finalization_status": "FINAL",
        "finalization_basis": "sealed_finding_evidence_content_v1",
        "execution_status": "completed",
        "source_evidence_state": "CONTENT_CLOSED",
        "report_publication_state": "UNASSERTED",
    }
    assert document["verification"] == {
        **dict.fromkeys(TRUE_FLAGS, True),
        **dict.fromkeys(FALSE_FLAGS, False),
    }
    assert document["limitations"] == report["limitations"]
    assert len(document["limitations"]) == 10
    assert [row["truth"] for row in document["witnesses"]] == truths
    for row, original in zip(document["witnesses"], report["assessment"]["runs"], strict=True):
        assert set(row) == WITNESS_KEYS
        assert row == {key: original[key] for key in WITNESS_KEYS}
    assert [finding["type"] for finding in document["findings"]] == types
    for finding, original in zip(document["findings"], report["findings"], strict=True):
        assert finding == {
            "type": original["type"],
            "conclusion_target": original["conclusion_target"],
            "witnesses": original["witnesses"],
        }
        assert original["scope"] == document["scope"]
        assert original["limitations"] == document["limitations"]
    expected_identities = {
        key: receipt[key]
        for key in ("bundle_id", "source_pair_bundle_id", "finding_protocol_id", "report_id")
    }
    expected_identities.update(
        {
            key: report["scope"][key]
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
    expected_identities["title"] = report["finding_protocol"]["title"]
    assert document["identities"] == expected_identities
    assert all(len(value) == 64 for key, value in expected_identities.items() if key != "title")
    assert readout.canonical_bytes == canonical(document)
    assert (package.manifest_bytes, package.artifacts) == before and attempts == []


def test_readout_is_immutable_and_each_document_is_an_independent_copy(monkeypatch):
    package = finding_package()
    attempts = guard(monkeypatch)
    readout = application.read_finding_readout(package)
    raw = readout.canonical_bytes
    document = readout.document
    document["claim"]["threshold"] = "999999999999999999999999.00000000000001"
    document["witnesses"].clear()
    document["limitations"].clear()
    assert readout.canonical_bytes == raw
    assert readout.document["claim"]["threshold"] == "0"
    assert len(readout.document["witnesses"]) == 2
    assert len(readout.document["limitations"]) == 10
    with pytest.raises(FrozenInstanceError):
        readout.canonical_bytes = b"{}"
    assert attempts == []


@pytest.mark.parametrize("fault", ["wrong-pin", "confirmation", "rehashed-publication"])
def test_original_verification_refuses_before_a_readout_can_be_returned(monkeypatch, fault):
    package = finding_package()
    if fault == "rehashed-publication":
        payload = package.artifacts
        report = json.loads(payload["finding_report"])
        report["finalization"]["report_publication_state"] = "PUBLISHED"
        payload["finding_report"] = canonical(report)
        package = artifact_package(payload)
    before = package.manifest_bytes, package.artifacts
    real_verify = application.verify_finding_package
    calls = []

    def verify_once(value, **options):
        calls.append(value)
        return real_verify(value, **options)

    attempts = guard(monkeypatch)
    monkeypatch.setattr(application, "verify_finding_package", verify_once)
    expected = "0" * 64 if fault == "wrong-pin" else package.bundle_id
    split = "confirmation" if fault == "confirmation" else "development"
    failure = ConfirmationAccessDenied if fault == "confirmation" else EvidenceValidationError
    with pytest.raises(failure):
        application.read_finding_readout(package, expected_bundle_id=expected, split=split)
    assert calls == [package]
    assert (package.manifest_bytes, package.artifacts) == before and attempts == []


@pytest.mark.parametrize(
    "future",
    [
        "receipt-field",
        "report-field",
        "kind",
        "schema-bool",
        "policy",
        "phase",
        "scope-human",
        "verification-human",
        "verification-int",
        "publication",
    ],
)
def test_unsupported_future_verifier_profiles_cannot_be_silently_projected(monkeypatch, future):
    package = finding_package()
    real_verify = application.verify_finding_package
    calls = []

    def future_receipt(value, **options):
        calls.append(value)
        receipt = real_verify(value, **options)
        report = receipt["report"]
        if future == "receipt-field":
            receipt["future_evidence"] = True
        elif future == "report-field":
            report["future_evidence"] = True
        elif future == "kind":
            report["kind"] = "future_finding_report_v2"
        elif future == "schema-bool":
            report["schema_version"] = True
        elif future == "policy":
            report["report_policy"] = "future_policy_v2"
        elif future == "phase":
            report["scope"]["phase"] = "confirmation"
        elif future == "scope-human":
            report["scope"]["human_domain_approval_verified"] = True
        elif future == "verification-human":
            receipt["human_domain_approval_verified"] = True
        elif future == "verification-int":
            receipt["integrity_verified"] = 1
        else:
            report["finalization"]["report_publication_state"] = "PUBLISHED"
        return receipt

    attempts = guard(monkeypatch)
    monkeypatch.setattr(application, "verify_finding_package", future_receipt)
    with pytest.raises(EvidenceValidationError):
        application.read_finding_readout(package, expected_bundle_id=package.bundle_id)
    assert calls == [package] and attempts == []


@pytest.mark.parametrize("change", ["extra", "missing"])
def test_internal_dto_rejects_unrecognized_projection_sections(change):
    document = application.read_finding_readout(finding_package()).document
    if change == "extra":
        document["future_section"] = {"approved": True}
    else:
        del document["limitations"]
    with pytest.raises(EvidenceValidationError):
        application.FindingReadout(canonical(document))
