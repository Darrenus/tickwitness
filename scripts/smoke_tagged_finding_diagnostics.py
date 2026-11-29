"""Bounded installed reads of copies of an already verified tagged finding."""

import json
import os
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

_ROLES = {
    "protocol",
    "dataset_manifest",
    "raw",
    "normalized",
    "report",
    "front_result",
    "front_evaluation",
    "front_receipt",
    "back_result",
    "back_evaluation",
    "back_receipt",
    "assessment",
    "finding_protocol",
    "finding_report",
}


def tagged_finding_diagnostics(
    interpreter: str, source: Path, expected_receipt: dict, directory: Path
) -> dict:
    """Reuse the loop's semantic receipt; diagnostic cases only copy and verify."""
    deadline = time.monotonic() + 90
    original = _inventory(source)
    if original["errors"]:
        raise RuntimeError(
            "Cannot inventory finding source: " + json.dumps(original, sort_keys=True)
        )
    manifest_bytes = (source / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    roles = manifest["roles"]
    assert manifest["kind"] == "tagged_finding_evidence_bundle_v1"
    assert manifest["scope"] == "development_conditional_tagged_findings_v1"
    assert set(roles) == _ROLES and expected_receipt["bundle_id"] == _sha(manifest_bytes)
    aliases = {}
    for role, reference in roles.items():
        digest = reference["sha256"]
        assert len(digest) == 64 and all(character in "0123456789abcdef" for character in digest)
        assert reference["ref"] == f"objects/sha256/{digest}"
        aliases.setdefault(digest, []).append(role)
    assert 1 <= len(aliases) <= 14
    expected_stdout = _canonical(expected_receipt) + b"\n"
    directory.mkdir()
    observations = []

    def copied(name):
        case = directory / name
        case.mkdir()
        shutil.copytree(source, case / "bundle")
        return case

    def verify(case, *, missing=None, valid=False):
        assert len(observations) < 16
        expected = 0 if valid else 3
        before, source_before = _inventory(case), _inventory(source)
        remaining = deadline - time.monotonic()
        stdout, stderr = b"", b""
        child = {"state": "not_started", "returncode": None, "expected_returncode": expected}
        command = ["verify-tagged-findings", str(case / "bundle")]
        if valid:
            command.extend(("--expected-bundle-id", expected_receipt["bundle_id"]))
        try:
            if (
                remaining > 0
                and not before["errors"]
                and _difference(original, source_before)["unchanged"]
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
            after, source_after = _inventory(case), _inventory(source)
        copy_diff = _difference(before, after)
        source_before_diff, source_after_diff = (
            _difference(original, source_before),
            _difference(original, source_after),
        )
        source_unchanged = source_before_diff["unchanged"] and source_after_diff["unchanged"]
        failures, payload = [], None
        if child["state"] != "completed" or child["returncode"] != expected:
            failures.append("child_did_not_complete_with_expected_exit")
        if not copy_diff["unchanged"] or not source_unchanged:
            failures.append("source_or_copy_inventory_changed_or_unreadable")
        unexpected_stream = stderr if valid else stdout
        if unexpected_stream:
            failures.append("unexpected_output_stream")
        if child["state"] == "completed":
            try:
                payload = json.loads(stdout if valid else stderr)
            except ValueError as error:
                failures.append({"json_error": type(error).__name__, "message": str(error)[:512]})
        if valid:
            if stdout != expected_stdout or payload != expected_receipt:
                failures.append("semantic_success_receipt_bytes_differed")
        else:
            error = payload.get("error") if isinstance(payload, dict) else None
            keys = (
                {"code", "message", "reason", "role", "roles", "sha256"}
                if missing
                else {"code", "message"}
            )
            if not (
                isinstance(payload, dict)
                and set(payload) == {"error"}
                and isinstance(error, dict)
                and set(error) == keys
                and error["code"] == "research_store_integrity_or_io_failure"
                and isinstance(error["message"], str)
                and error["message"]
            ):
                failures.append("refusal_envelope_differed")
            elif missing is not None:
                digest, names = missing
                if not (
                    error["reason"] == "tagged_finding_object_missing"
                    and error["roles"] == sorted(names)
                    and error["role"] == sorted(names)[0]
                    and error["sha256"] == digest
                    and str(source) not in error["message"]
                    and str(case) not in error["message"]
                ):
                    failures.append("declared_leaf_identity_or_aliases_differed")
        if failures:
            raise RuntimeError(
                "Installed tagged-finding diagnostic failure: "
                + json.dumps(
                    {
                        "case": case.name,
                        "call_index": len(observations) + 1,
                        "child": child,
                        "failures": failures,
                        "copy": copy_diff,
                        "source_before": source_before_diff,
                        "source_after": source_after_diff,
                        "stdout": _stream(stdout),
                        "stderr": _stream(stderr),
                    },
                    sort_keys=True,
                )
            )
        observation = {
            "kind": "installed_tagged_finding_diagnostic_observation_v1",
            "case": case.name,
            "call_index": len(observations) + 1,
            "child": child,
            "source_unchanged": source_unchanged,
            "copy_unchanged": copy_diff["unchanged"],
            "stdout_bytes": len(stdout),
            "stdout_sha256": _sha(stdout),
            "stderr_bytes": len(stderr),
            "stderr_sha256": _sha(stderr),
            "error": None if valid else payload["error"],
        }
        observations.append(observation)
        print(json.dumps(observation, sort_keys=True))

    verify(copied("valid-golden"), valid=True)
    for index, (digest, names) in enumerate(sorted(aliases.items())):
        case = copied(f"missing-unique-{index:02d}")
        (case / "bundle" / "objects" / "sha256" / digest).unlink()
        verify(case, missing=(digest, names))
    structural = copied("missing-object-and-unsafe-extra")
    first = min(aliases)
    (structural / "bundle" / "objects" / "sha256" / first).unlink()
    os.mkfifo(structural / "bundle" / "objects" / "sha256" / ".unsafe-extra")
    verify(structural)

    assert len(observations) == len(aliases) + 2 <= 16 and time.monotonic() <= deadline
    assert _difference(original, _inventory(source))["unchanged"]
    print(f"Installed tagged finding diagnostics: {len(observations)} bounded verify calls passed.")
    return {
        "kind": "installed_tagged_finding_diagnostic_matrix_v1",
        "call_count": len(observations),
        "unique_source_objects": len(aliases),
        "source_role_hashes": {role: roles[role]["sha256"] for role in sorted(roles)},
        "max_calls": 16,
        "shared_seconds": 90,
        "per_child_seconds": 15,
        "source_bundle_id": expected_receipt["bundle_id"],
        "semantic_receipt_stdout_sha256": _sha(expected_stdout),
        "fresh_native_runs": False,
        "new_research_execution": False,
        "observations": observations,
    }
