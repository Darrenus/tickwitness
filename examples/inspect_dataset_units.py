"""Run the installed CLI on an original synthetic unit example in a NEW work directory."""

import argparse
import hashlib
import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from tickwitness.cli import main as cli_main

FIXTURES = Path(__file__).resolve().parent / "dataset-units"


def _call(arguments: list[str]) -> str:
    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = cli_main(arguments)
    if code != 0 or stderr.getvalue():
        raise RuntimeError(f"CLI example failed: exit={code}, stderr={stderr.getvalue()}")
    return stdout.getvalue()


def _protected(store: Path, inputs: Path) -> dict[str, str]:
    inventory = {}
    for directory in (store / "objects", store / "manifests", inputs):
        for item in sorted(directory.rglob("*")):
            if item.is_symlink():
                raise ValueError("Example evidence contains an unexpected symlink")
            if item.is_file():
                inventory[str(item)] = hashlib.sha256(item.read_bytes()).hexdigest()
    return inventory


def run_example(work_dir: Path) -> dict[str, object]:
    # Exclusive creation refuses existing stores, repositories and CLOSED evidence roots.
    parent = work_dir.parent.resolve(strict=True)
    workspace = parent / work_dir.name
    workspace.mkdir(exist_ok=False)
    inputs, store = workspace / "inputs", workspace / "store"
    inputs.mkdir()
    for name in ("events.jsonl", "units.json"):
        (inputs / name).write_bytes((FIXTURES / name).read_bytes())
    negative = json.loads((inputs / "units.json").read_text(encoding="utf-8"))
    negative["base_unit"] = "0.001"
    (inputs / "inexact-units.json").write_text(json.dumps(negative), encoding="utf-8")
    dataset = _call(
        [
            "import-events",
            "events.jsonl",
            "--input-root",
            str(inputs),
            "--store",
            str(store),
            "--id-only",
        ]
    ).strip()
    before = _protected(store, inputs)
    receipts = []
    for name in ("units.json", "inexact-units.json"):
        observed = _call(
            [
                "inspect-dataset-units",
                dataset,
                name,
                "--input-root",
                str(inputs),
                "--store",
                str(store),
            ]
        )
        receipts.append(json.loads(observed))
        (workspace / (name + ".receipt.json")).write_text(observed, encoding="utf-8")
    if before != _protected(store, inputs):
        raise RuntimeError("Unit inspection changed protected source or sealed evidence")
    positive, inexact = receipts
    if (
        positive["status"] != "representable"
        or positive["amount_item_count"] != 6
        or positive["scalar_check_count"] != 12
        or positive["finding_count"] != 0
        or inexact["status"] != "not_representable"
        or inexact["finding_count"] != 5
    ):
        raise RuntimeError("Original example did not satisfy its declared arithmetic outcomes")
    return {
        "dataset_id": dataset,
        "positive": positive,
        "inexact": inexact,
        "protected_bytes_unchanged": True,
        "scope": "synthetic_declared_unit_representation_only",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work-dir", required=True, type=Path, help="New directory, existing parent"
    )
    arguments = parser.parse_args()
    try:
        result = run_example(arguments.work_dir)
    except (OSError, ValueError, RuntimeError) as error:
        print(json.dumps({"error": str(error)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
