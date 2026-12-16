"""Read-only inspection of amounts under explicit caller-declared units."""

from __future__ import annotations

import argparse
from pathlib import Path

from tickwitness.application.unit_inspection import inspect_dataset_units
from tickwitness.domain.data_evidence.units import MAX_DECLARATION_BYTES
from tickwitness.infrastructure.local_dataset_store import LocalDatasetStore
from tickwitness.infrastructure.safe_input import read_regular_file

COMMANDS = frozenset({"inspect-dataset-units"})


def add_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    inspector = commands.add_parser(
        "inspect-dataset-units",
        help="Check exact amounts under declared units; does not qualify replay",
    )
    inspector.add_argument("dataset_id")
    inspector.add_argument("declaration", help="Relative unit declaration .json under --input-root")
    inspector.add_argument("--input-root", required=True, type=Path)
    inspector.add_argument("--store", required=True, type=Path)


def execute(arguments: argparse.Namespace) -> dict[str, object]:
    request = read_regular_file(
        arguments.input_root,
        arguments.declaration,
        max_bytes=MAX_DECLARATION_BYTES,
        allowed_suffixes=frozenset({".json"}),
    )
    return inspect_dataset_units(
        arguments.dataset_id,
        request,
        datasets_factory=lambda: LocalDatasetStore(arguments.store, create=False),
    ).document
