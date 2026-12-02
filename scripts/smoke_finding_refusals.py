"""Bounded installed refusal guidance using existing sealed finding evidence."""

import json
import shutil
import subprocess
import time
from pathlib import Path

from smoke_tagged_pair_diagnostics import (
    _GUARD,
    _difference,
    _inventory,
    _sha,
    _stream,
)


def _expected_text(context: dict, exit_code: int, guidance: str) -> bytes:
    """Independent parent oracle; never imports the installed product renderer."""
    details = json.dumps(context, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2)
    return (
        "Finding verification refused\n"
        f"Exit: {exit_code}\n"
        f"Code: {context['code']}\n\n"
        "Verification did not complete; this is not evidence of no counterexample.\n"
        "Live consumed and remaining budget are UNKNOWN; no retry or refund is authorized.\n\n"
        "Guidance\n"
        + guidance
        + "\n\nDetails (escaped JSON data)\n```json\n"
        + details
        + "\n```\n"
    ).encode("utf-8")


def finding_refusal_readout(
    interpreter: str, root: Path, cases: list[dict], readout: dict, directory: Path
) -> dict:
    """Add only seven guarded reads; all original research and smoke budgets stay intact."""
    deadline = time.monotonic() + 90
    assert cases and cases[0]["mark_ticks"] == 100 and cases[0]["comparator"] == "gt"
    receipt = cases[0]["verification"]
    source = root / "standard-gt" / "relocated-finding"
    attack = root / "standard-gt" / "rehashed-report"
    sources = {"standard-gt": source, "existing-semantic-attack": attack}
    originals = {name: _inventory(path) for name, path in sources.items()}
    if any(value["errors"] for value in originals.values()):
        raise RuntimeError(
            "Cannot inventory refusal sources: " + json.dumps(originals, sort_keys=True)
        )
    assert _sha((source / "manifest.json").read_bytes()) == receipt["bundle_id"]
    attack_pin = _sha((attack / "manifest.json").read_bytes())
    prior_markdown = next(
        row["markdown_stdout"]
        for row in readout["observations"]
        if row["case"] == "markdown-standard-gt"
    ).encode("utf-8")
    directory.mkdir()
    observations = []

    def snapshot_sources():
        return {name: _inventory(path) for name, path in sources.items()}

    def source_differences(snapshot):
        return {name: _difference(originals[name], value) for name, value in snapshot.items()}

    def copied(name, original):
        case = directory / name
        case.mkdir()
        target = case / "bundle"
        shutil.copytree(original, target)
        return case, target

    def run(label, case, target, *, expected, context=None, guidance=None, options=()):
        assert len(observations) < 7
        before, source_before = _inventory(case), snapshot_sources()
        initial_diffs = source_differences(source_before)
        remaining = deadline - time.monotonic()
        child = {"state": "not_started", "returncode": None, "expected_returncode": expected}
        stdout, stderr = b"", b""
        command = ["verify-tagged-findings", str(target), *options]
        try:
            if (
                remaining > 0
                and not before["errors"]
                and all(diff["unchanged"] for diff in initial_diffs.values())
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
        unchanged = all(
            diff["unchanged"] for diffs in (initial_diffs, final_diffs) for diff in diffs.values()
        )
        wanted = (
            prior_markdown
            if expected == 0
            else _expected_text(context, expected, guidance)
            if guidance is not None
            else (json.dumps({"error": context}, sort_keys=True) + "\n").encode("utf-8")
        )
        failures = []
        if child["state"] != "completed" or child["returncode"] != expected:
            failures.append("child_did_not_complete_with_expected_exit")
        if not unchanged or not copy_diff["unchanged"]:
            failures.append("source_or_copy_inventory_changed_or_unreadable")
        actual, other = (stdout, stderr) if expected == 0 else (stderr, stdout)
        if actual != wanted or other:
            failures.append("complete_bytes_or_empty_other_stream_differed")
        limit = 65_536 if expected == 0 else 16_384
        if not 0 < len(actual) <= limit:
            failures.append("complete_output_limit_exceeded_or_empty")
        if failures:
            raise RuntimeError(
                "Installed finding refusal failure: "
                + json.dumps(
                    {
                        "case": label,
                        "child": child,
                        "failures": failures,
                        "expected_output_sha256": _sha(wanted),
                        "copy": copy_diff,
                        "source_before": initial_diffs,
                        "source_after": final_diffs,
                        "stdout": _stream(stdout),
                        "stderr": _stream(stderr),
                        "stdout_text": stdout[:65_536].decode("utf-8", errors="replace"),
                        "stderr_text": stderr[:16_384].decode("utf-8", errors="replace"),
                        "streams_complete": len(stdout) <= 65_536 and len(stderr) <= 16_384,
                    },
                    sort_keys=True,
                )
            )
        observation = {
            "kind": "installed_finding_refusal_readout_observation_v1",
            "case": label,
            "call_index": len(observations) + 1,
            "error_format": "text" if "text" in options else "json",
            "child": child,
            "guard_verified": True,
            "source_unchanged": unchanged,
            "copy_unchanged": copy_diff["unchanged"],
            "complete_bytes_verified": True,
            "expected_output_sha256": _sha(wanted),
            "stdout_bytes": len(stdout),
            "stdout_sha256": _sha(stdout),
            "stdout_text": stdout.decode("utf-8", errors="strict"),
            "stderr_bytes": len(stderr),
            "stderr_sha256": _sha(stderr),
            "stderr_text": stderr.decode("utf-8", errors="strict"),
            "error": context,
        }
        observations.append(observation)
        print(json.dumps(observation, sort_keys=True))

    missing_case, missing = copied("missing-object", source)
    manifest = json.loads((missing / "manifest.json").read_bytes())
    digest = manifest["roles"]["finding_report"]["sha256"]
    aliases = sorted(role for role, ref in manifest["roles"].items() if ref["sha256"] == digest)
    (missing / "objects" / "sha256" / digest).unlink()
    context = {
        "code": "research_store_integrity_or_io_failure",
        "message": (
            "Missing tagged-finding object for role(s) " + ", ".join(aliases) + ": " + digest
        ),
        "reason": "tagged_finding_object_missing",
        "role": aliases[0],
        "roles": aliases,
        "sha256": digest,
    }
    run("default-json-missing-object", missing_case, missing, expected=3, context=context)
    run(
        "text-missing-object",
        missing_case,
        missing,
        expected=3,
        context=context,
        guidance=(
            "Request the complete sealed package matching the independently obtained pin. "
            "Do not patch individual objects."
        ),
        options=("--error-format", "text"),
    )
    absent_case = directory / "absent-root"
    absent_case.mkdir()
    absent = absent_case / "missing"
    run(
        "text-missing-root",
        absent_case,
        absent,
        expected=4,
        context={"code": "research_evidence_not_found", "message": "Bundle root does not exist"},
        guidance="Locate the complete original directory. Do not create an empty replacement.",
        options=("--error-format", "text"),
    )
    attack_case, attack_copy = copied("existing-rehashed-report", attack)
    invalid_guidance = (
        "Evidence or pin/profile is invalid. Retain originals and independently check "
        "the complete package and pin."
    )
    run(
        "text-existing-rehashed-report",
        attack_case,
        attack_copy,
        expected=2,
        context={
            "code": "invalid_research_evidence",
            "message": (
                "Sealed finding report does not reproduce from its authority and source evidence"
            ),
        },
        guidance=invalid_guidance,
        options=("--error-format", "text", "--expected-bundle-id", attack_pin),
    )
    good_case, good_copy = copied("complete-bundle", source)
    assert receipt["bundle_id"] != "0" * 64
    run(
        "text-wrong-pin",
        good_case,
        good_copy,
        expected=2,
        context={
            "code": "invalid_research_evidence",
            "message": "Finding bundle differs from the expected pinned identity",
        },
        guidance=invalid_guidance,
        options=("--error-format", "text", "--expected-bundle-id", "0" * 64),
    )
    run(
        "text-confirmation-denied",
        absent_case,
        absent,
        expected=5,
        context={
            "code": "confirmation_access_denied",
            "message": "Tagged findings permit development evidence only",
        },
        guidance="Confirmation is unavailable here. Do not bypass split controls.",
        options=("--error-format", "text", "--split", "confirmation"),
    )
    run(
        "text-mode-markdown-success",
        good_case,
        good_copy,
        expected=0,
        options=(
            "--error-format",
            "text",
            "--format",
            "markdown",
            "--expected-bundle-id",
            receipt["bundle_id"],
        ),
    )
    final_diffs = source_differences(snapshot_sources())
    if not all(diff["unchanged"] for diff in final_diffs.values()):
        raise RuntimeError("Refusal sources changed: " + json.dumps(final_diffs, sort_keys=True))
    assert len(observations) == 7 and time.monotonic() <= deadline
    print("Installed finding refusal readout: 7 bounded CLI calls passed.")
    return {
        "kind": "installed_finding_refusal_readout_matrix_v1",
        "call_count": len(observations),
        "max_calls": 7,
        "shared_seconds": 90,
        "per_child_seconds": 15,
        "source_bundle_id": receipt["bundle_id"],
        "actual_semantic_attack_pin": attack_pin,
        "prior_markdown_sha256": _sha(prior_markdown),
        "fresh_native_runs": False,
        "new_research_execution": False,
        "guard_scope": "instrumentation_not_hostile_isolation_or_independent_remote_fs_audit",
        "observations": observations,
    }
