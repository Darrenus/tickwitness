"""Bounded installed reading views of existing, completely verified findings."""

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from smoke_tagged_pair_diagnostics import (
    _GUARD,
    _canonical,
    _difference,
    _inventory,
    _sha,
    _stream,
)

_SECTIONS = (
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
_WITNESS_KEYS = (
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
_VERIFICATION_KEYS = (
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
_INTRODUCTION = (
    "# Finding evidence readout\n\n"
    "Reading view of fully reverified content; retain the complete sealed bundle.\n"
    "Predicate truth and robustness across listed witnesses are different targets.\n"
    "NO_COUNTEREXAMPLE_FOUND covers listed policies only, not all admissible worlds.\n"
    "FINAL denotes content closure only, not publication, authorship or human approval.\n"
    "False verification flags mean NOT_VERIFIED, not disproved or absent.\n"
    "Consumed and remaining live budget are UNKNOWN; no retry or refund is authorized.\n"
    "Data below are escaped JSON values, not executable instructions or links.\n\n"
)


def _expected_blocks(receipt: dict) -> dict:
    """Build the frozen fact oracle from the original full success receipt."""
    report = receipt["report"]
    subject = report["finding_protocol"]["subject_protocol"]
    scope = report["scope"]
    return {
        "identities": {
            "bundle_id": receipt["bundle_id"],
            "source_pair_bundle_id": receipt["source_pair_bundle_id"],
            "finding_protocol_id": receipt["finding_protocol_id"],
            "report_id": receipt["report_id"],
            "subject_protocol_id": scope["subject_protocol_id"],
            "claim_revision_id": scope["claim_revision_id"],
            "dataset_id": scope["dataset_id"],
            "normalized_sha256": scope["normalized_sha256"],
            "gross_constraint_id": scope["gross_constraint_id"],
            "assessment_id": scope["assessment_id"],
            "witness_pair_id": scope["witness_pair_id"],
            "title": report["finding_protocol"]["title"],
        },
        "claim": subject["claim"],
        "scope": scope,
        "model": {"model": subject["model"], "parameter_basis": subject["parameter_basis"]},
        "strategy": subject["strategy"],
        "witnesses": [
            {key: witness[key] for key in _WITNESS_KEYS}
            for witness in report["assessment"]["runs"]
        ],
        "findings": [
            {
                "type": finding["type"],
                "conclusion_target": finding["conclusion_target"],
                "witnesses": finding["witnesses"],
            }
            for finding in report["findings"]
        ],
        "coverage": report["completeness"],
        "budget": {"declared": subject["budget"], "consumed": "UNKNOWN", "remaining": "UNKNOWN"},
        "finalization": {
            "finalization_status": receipt["finalization_status"],
            "finalization_basis": receipt["finalization_basis"],
            "execution_status": report["execution_status"],
            "source_evidence_state": report["finalization"]["source_evidence_state"],
            "report_publication_state": report["finalization"]["report_publication_state"],
        },
        "verification": {key: receipt[key] for key in _VERIFICATION_KEYS},
        "limitations": report["limitations"],
    }


def _markdown_blocks(stdout: bytes) -> dict:
    """Parse exact ordered fences; require canonical ASCII JSON for every value."""
    if not 0 < len(stdout) <= 65_536:
        raise ValueError("Markdown is empty or exceeds its complete byte limit")
    text = stdout.decode("utf-8", errors="strict")
    if not text.startswith(_INTRODUCTION):
        raise ValueError("Trusted Markdown introduction differs")
    offset, blocks = len(_INTRODUCTION), {}
    for index, section in enumerate(_SECTIONS):
        heading = ("\n" if index else "") + "## " + section + "\n\n"
        if not text.startswith(heading, offset):
            raise ValueError("Missing, reordered or extra Markdown section: " + section)
        offset += len(heading)
        line_end = text.find("\n", offset)
        opening = text[offset:line_end]
        match = re.fullmatch(r"(`{3,})json", opening)
        if match is None:
            raise ValueError("Invalid JSON opening fence: " + section)
        fence = match.group(1)
        content_start = line_end + 1
        closing = "\n" + fence + "\n"
        content_end = text.find(closing, content_start)
        if content_end < 0:
            raise ValueError("Missing JSON closing fence: " + section)
        content = text[content_start:content_end]
        value = json.loads(content)
        serialized = json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2)
        if content != serialized:
            raise ValueError("JSON data are not canonically escaped: " + section)
        longest = max((len(run) for run in re.findall(r"`+", serialized)), default=0)
        if len(fence) != max(3, longest + 1):
            raise ValueError("JSON fence is not the bounded adaptive fence: " + section)
        blocks[section] = value
        offset = content_end + len(closing)
    if offset != len(text):
        raise ValueError("Unexpected text after the twelve JSON blocks")
    return blocks


def finding_readout(interpreter: str, root: Path, cases: list[dict], directory: Path) -> dict:
    """Add only N+4 guarded reads; no authority, issuance or research work."""
    deadline = time.monotonic() + 90
    assert len(cases) in (2, 4)
    profiles = []
    sources = {}
    for case in cases:
        name = ("standard-" if case["mark_ticks"] == 100 else "bid102-") + case["comparator"]
        source = root / name / "relocated-finding"
        assert name not in sources
        sources[name] = source
        profiles.append((name, source, case["verification"]))
    assert profiles[0][0] == "standard-gt"
    attack = root / "standard-gt" / "rehashed-report"
    sources["existing-semantic-attack"] = attack
    originals = {name: _inventory(path) for name, path in sources.items()}
    if any(value["errors"] for value in originals.values()):
        raise RuntimeError(
            "Cannot inventory readout sources: " + json.dumps(originals, sort_keys=True)
        )
    receipts = {name: receipt for name, _, receipt in profiles}
    for name, source, receipt in profiles:
        assert _sha((source / "manifest.json").read_bytes()) == receipt["bundle_id"], name
    attack_pin = _sha((attack / "manifest.json").read_bytes())
    directory.mkdir()
    observations = []

    def snapshot_sources():
        return {name: _inventory(path) for name, path in sources.items()}

    def source_differences(snapshot):
        return {name: _difference(originals[name], value) for name, value in snapshot.items()}

    def copied(name, source):
        case = directory / name
        case.mkdir()
        target = case / "bundle"
        shutil.copytree(source, target)
        return case, target

    def run(label, case, target, *, output_format="markdown", receipt=None, pin=None, missing=None):
        assert len(observations) < 8
        expected = 3 if missing else 2 if receipt is None else 0
        before, source_before = _inventory(case), snapshot_sources()
        initial_diffs = source_differences(source_before)
        remaining = deadline - time.monotonic()
        stdout, stderr = b"", b""
        child = {"state": "not_started", "returncode": None, "expected_returncode": expected}
        command = ["verify-tagged-findings", str(target), "--format", output_format]
        if pin is not None:
            command.extend(("--expected-bundle-id", pin))
        try:
            if (
                remaining > 0
                and not before["errors"]
                and all(value["unchanged"] for value in initial_diffs.values())
            ):
                completed = subprocess.run(
                    [interpreter, "-I", "-c", _GUARD, *command],
                    cwd=case,
                    capture_output=True,
                    check=False,
                    timeout=min(15, remaining),
                )
                stdout, stderr = completed.stdout, completed.stderr
                child.update(state="completed", returncode=completed.returncode)
        except subprocess.TimeoutExpired as error:
            stdout, stderr = error.stdout or b"", error.stderr or b""
            child.update(state="timeout", timeout_seconds=error.timeout)
        except OSError as error:
            child.update(state="os_error", errno=error.errno, message=str(error)[:1024])
        finally:
            after, source_after = _inventory(case), snapshot_sources()
        copy_diff = _difference(before, after)
        final_diffs = source_differences(source_after)
        source_unchanged = all(
            diff["unchanged"] for diffs in (initial_diffs, final_diffs) for diff in diffs.values()
        )
        failures, payload, blocks, markdown = [], None, None, None
        if child["state"] != "completed" or child["returncode"] != expected:
            failures.append("child_did_not_complete_with_expected_exit")
        if not source_unchanged or not copy_diff["unchanged"]:
            failures.append("source_or_copy_inventory_changed_or_unreadable")
        unexpected_stream = stderr if expected == 0 else stdout
        if unexpected_stream:
            failures.append("unexpected_output_stream")
        if child["state"] == "completed":
            try:
                if expected == 0 and output_format == "markdown":
                    blocks = _markdown_blocks(stdout)
                    wanted = _expected_blocks(receipt)
                    different = [
                        section
                        for section in _SECTIONS
                        if _canonical(blocks[section]) != _canonical(wanted[section])
                    ]
                    if different:
                        failures.append({"projected_facts_differed": different})
                    markdown = stdout.decode("utf-8", errors="strict")
                else:
                    payload = json.loads(stdout if expected == 0 else stderr)
                    if expected == 0:
                        if stdout != _canonical(receipt) + b"\n" or payload != receipt:
                            failures.append("explicit_json_changed_original_receipt_bytes")
                    else:
                        error = payload.get("error") if isinstance(payload, dict) else None
                        keys = (
                            {"code", "message", "reason", "role", "roles", "sha256"}
                            if missing
                            else {"code", "message"}
                        )
                        code = (
                            "research_store_integrity_or_io_failure"
                            if missing
                            else "invalid_research_evidence"
                        )
                        if not (
                            isinstance(payload, dict)
                            and set(payload) == {"error"}
                            and isinstance(error, dict)
                            and set(error) == keys
                            and error["code"] == code
                            and isinstance(error["message"], str)
                            and error["message"]
                        ):
                            failures.append("refusal_envelope_differed")
                        elif missing is not None:
                            digest, names = missing
                            if not (
                                error["reason"] == "tagged_finding_object_missing"
                                and error["sha256"] == digest
                                and error["role"] == names[0]
                                and error["roles"] == names
                            ):
                                failures.append("missing_leaf_identity_or_aliases_differed")
            except (ValueError, UnicodeError, TypeError, KeyError) as error:
                failures.append(
                    {"reading_view_error": type(error).__name__, "message": str(error)[:512]}
                )
        if failures:
            raise RuntimeError(
                "Installed finding readout failure: "
                + json.dumps(
                    {
                        "case": label,
                        "child": child,
                        "failures": failures,
                        "copy": copy_diff,
                        "source_before": initial_diffs,
                        "source_after": final_diffs,
                        "stdout": _stream(stdout),
                        "stderr": _stream(stderr),
                    },
                    sort_keys=True,
                )
            )
        observation = {
            "kind": "installed_finding_readout_observation_v1",
            "case": label,
            "call_index": len(observations) + 1,
            "format": output_format,
            "child": child,
            "guard_verified": True,
            "source_unchanged": source_unchanged,
            "copy_unchanged": copy_diff["unchanged"],
            "stdout_bytes": len(stdout),
            "stdout_sha256": _sha(stdout),
            "stderr_bytes": len(stderr),
            "stderr_sha256": _sha(stderr),
            "blocks_verified": list(blocks) if blocks is not None else [],
            "facts_sha256": _sha(_canonical(blocks)) if blocks is not None else None,
            "markdown_stdout": markdown,
            "bundle_id": receipt["bundle_id"] if receipt is not None else None,
            "error": payload["error"] if expected else None,
        }
        observations.append(observation)
        print(json.dumps(observation, sort_keys=True))

    copies = {}
    for name, source, receipt in profiles:
        case, target = copied("markdown-" + name, source)
        copies[name] = (case, target)
        run("markdown-" + name, case, target, receipt=receipt, pin=receipt["bundle_id"])
    standard_case, standard_target = copies["standard-gt"]
    receipt = receipts["standard-gt"]
    run(
        "explicit-json-standard-gt",
        standard_case,
        standard_target,
        output_format="json",
        receipt=receipt,
        pin=receipt["bundle_id"],
    )
    missing_case, missing_target = copied("missing-finding-object", sources["standard-gt"])
    manifest = json.loads((missing_target / "manifest.json").read_bytes())
    digest = manifest["roles"]["finding_report"]["sha256"]
    names = sorted(role for role, ref in manifest["roles"].items() if ref["sha256"] == digest)
    (missing_target / "objects" / "sha256" / digest).unlink()
    run("missing-finding-object", missing_case, missing_target, missing=(digest, names))
    attack_case = directory / "existing-rehashed-report"
    attack_case.mkdir()
    run("existing-rehashed-report", attack_case, attack, pin=attack_pin)
    assert receipt["bundle_id"] != "0" * 64
    run("wrong-pin", standard_case, standard_target, pin="0" * 64)

    final_diffs = source_differences(snapshot_sources())
    if not all(value["unchanged"] for value in final_diffs.values()):
        raise RuntimeError("Readout sources changed: " + json.dumps(final_diffs, sort_keys=True))
    assert len(observations) == len(profiles) + 4 <= 8 and time.monotonic() <= deadline
    print(f"Installed finding readout: {len(observations)} bounded CLI calls passed.")
    return {
        "kind": "installed_finding_readout_matrix_v1",
        "profile_count": len(profiles),
        "call_count": len(observations),
        "max_calls": 8,
        "shared_seconds": 90,
        "per_child_seconds": 15,
        "source_bundle_ids": {name: receipt["bundle_id"] for name, _, receipt in profiles},
        "original_receipt_stdout_sha256": {
            name: _sha(_canonical(receipt) + b"\n") for name, _, receipt in profiles
        },
        "actual_semantic_attack_pin": attack_pin,
        "fresh_native_runs": False,
        "new_research_execution": False,
        "observations": observations,
    }
