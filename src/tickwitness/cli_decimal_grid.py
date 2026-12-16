"""Inspect caller decimal samples under declared increments without dataset admission."""

from __future__ import annotations

import argparse
from pathlib import Path

from tickwitness.application.decimal_grid_inspection import inspect_decimal_grid
from tickwitness.domain.data_evidence.decimal_grid import MAX_SAMPLES_BYTES
from tickwitness.domain.data_evidence.units import MAX_DECLARATION_BYTES
from tickwitness.infrastructure.safe_input import read_regular_file

COMMANDS = frozenset({"inspect-decimal-grid"})


def add_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    inspector = commands.add_parser(
        "inspect-decimal-grid",
        help="Check exact decimal tick/lot representation under caller declarations",
    )
    inspector.add_argument("declaration", help="Relative unit declaration .json under --input-root")
    inspector.add_argument("samples", help="Relative decimal sample .json under --input-root")
    inspector.add_argument("--input-root", required=True, type=Path)


def execute(arguments: argparse.Namespace) -> dict[str, object]:
    declaration = read_regular_file(
        arguments.input_root,
        arguments.declaration,
        max_bytes=MAX_DECLARATION_BYTES,
        allowed_suffixes=frozenset({".json"}),
    )
    samples = read_regular_file(
        arguments.input_root,
        arguments.samples,
        max_bytes=MAX_SAMPLES_BYTES,
        allowed_suffixes=frozenset({".json"}),
    )
    return inspect_decimal_grid(declaration, samples).document
