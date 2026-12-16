"""Run the installed decimal-grid CLI on original synthetic numeric samples."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "decimal-grid"
FIXTURE_NAMES = ("units.json", "positive.json", "negative.json")
SCOPE_FLAGS = (
    "source_metadata_verified",
    "clock_accuracy_verified",
    "order_rules_verified",
    "funding_verified",
    "fees_verified",
    "native_conversion_verified",
    "replay_qualified",
    "normalized_dataset_admitted",
)


def _fixture_hashes(directory: Path) -> dict[str, str]:
    result = {}
    for name in FIXTURE_NAMES:
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Example fixtures must be regular files")
        result[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _call(workspace: Path, inputs: Path, samples: str) -> bytes:
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "tickwitness",
            "inspect-decimal-grid",
            "units.json",
            samples,
            "--input-root",
            str(inputs),
        ],
        cwd=workspace,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0 or completed.stderr:
        stderr = completed.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"CLI example failed: exit={completed.returncode}, stderr={stderr}")
    if not completed.stdout or len(completed.stdout) > 131_073:
        raise RuntimeError("CLI example returned missing or excessive receipt bytes")
    if not completed.stdout.endswith(b"\n"):
        raise RuntimeError("CLI example did not return its complete stdout receipt")
    return completed.stdout


def _check_receipt(document, *, negative: bool) -> None:
    if (
        document["format_id"] != "tickwitness.decimal-grid-inspection.v1"
        or document["status"] != ("not_representable" if negative else "representable")
        or document["sample_count"] != 2
        or document["scalar_check_count"] != 4
        or document["finding_count"] != (3 if negative else 0)
        or document["input_basis"] != "caller_decimal_samples"
        or document["unit_basis"] != "caller_declared"
        or any(document[key] is not False for key in SCOPE_FLAGS)
    ):
        raise RuntimeError("CLI example did not satisfy its declared complete outcomes")
    results = document["results"]
    if len(results) != 2 or [item["sample_index"] for item in results] != [0, 1]:
        raise RuntimeError("CLI example omitted or reordered a sample")
    zero = results[1]["quantity"]
    if (
        zero["status"] != "representable"
        or zero["integer_count"] != "0"
        or zero["ratio_numerator"] != "0"
        or zero["ratio_denominator"] != "1"
    ):
        raise RuntimeError("Zero quantity was changed or promoted to another meaning")
    if negative:
        expected = (
            (results[0]["price"], "non_integral_grid", "99999", "5"),
            (results[0]["quantity"], "non_integral_grid", "7", "2"),
            (results[1]["price"], "grid_count_out_of_range", "1844674407370955161600", "1"),
        )
        for observed, status, numerator, denominator in expected:
            if (
                observed["status"] != status
                or observed["integer_count"] is not None
                or observed["ratio_numerator"] != numerator
                or observed["ratio_denominator"] != denominator
            ):
                raise RuntimeError("A negative example lost its exact unrounded ratio")
    elif (
        results[0]["price"]["integer_count"] != "19999"
        or results[0]["quantity"]["integer_count"] != "3"
        or results[1]["price"]["integer_count"] != "20000"
    ):
        raise RuntimeError("Positive example did not return exact tick and lot counts")


def run_example(work_dir: Path) -> dict[str, object]:
    parent = work_dir.parent.resolve(strict=True)
    workspace = parent / work_dir.name
    # Exclusive creation happens before any fixture copy or CLI invocation.
    workspace.mkdir(exist_ok=False)
    source_before = _fixture_hashes(FIXTURES)
    inputs = workspace / "inputs"
    inputs.mkdir()
    for name in FIXTURE_NAMES:
        (inputs / name).write_bytes((FIXTURES / name).read_bytes())
    copied_before = _fixture_hashes(inputs)
    if copied_before != source_before:
        raise RuntimeError("Original example input copy did not preserve fixture bytes")
    receipts = []
    for name in ("positive.json", "negative.json"):
        stdout = _call(workspace, inputs, name)
        document = json.loads(stdout)
        _check_receipt(document, negative=name == "negative.json")
        if document["samples_input_sha256"] != copied_before[name]:
            raise RuntimeError("Receipt did not bind the actual original samples file")
        (workspace / (name + ".receipt.json")).write_bytes(stdout)
        receipts.append(document)
    if source_before != _fixture_hashes(FIXTURES) or copied_before != _fixture_hashes(inputs):
        raise RuntimeError("CLI inspection changed original or copied fixture bytes")
    if receipts[0]["declaration_id"] != receipts[1]["declaration_id"]:
        raise RuntimeError("The same declaration acquired different identities")
    return {
        "positive": receipts[0],
        "negative": receipts[1],
        "protected_bytes_unchanged": True,
        "scope": "synthetic_caller_declared_grid_only",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work-dir", required=True, type=Path, help="New directory with an existing parent"
    )
    arguments = parser.parse_args()
    try:
        result = run_example(arguments.work_dir)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
