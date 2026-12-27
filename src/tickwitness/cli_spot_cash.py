"""Safe file adapter for a bounded synthetic cash-account inspection."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from tickwitness.application.spot_cash import inspect_spot_cash
from tickwitness.domain.replay.spot_cash import MAX_REQUEST_BYTES, SpotCashValidationError
from tickwitness.infrastructure.safe_input import InputReadError, read_regular_file

COMMANDS = frozenset({"inspect-spot-cash"})
_SAFE_ERROR = re.compile(r"[A-Z0-9_]+ at /(?:[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)*)?")


def add_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    inspector = commands.add_parser(
        "inspect-spot-cash",
        help="Inspect exact funding, fees and lifecycle of a declared synthetic order",
    )
    inspector.add_argument("fixture", help="Relative synthetic .json fixture under --input-root")
    inspector.add_argument("--input-root", required=True, type=Path)


def execute(arguments: argparse.Namespace) -> bytes:
    try:
        request = read_regular_file(
            arguments.input_root,
            arguments.fixture,
            max_bytes=MAX_REQUEST_BYTES,
            allowed_suffixes=frozenset({".json"}),
        )
    except InputReadError as error:
        raise InputReadError("Synthetic cash input could not be safely read") from error
    return inspect_spot_cash(request).canonical_bytes


def sanitized_validation_error(error: SpotCashValidationError) -> ValueError:
    """Bound diagnostics to codes and known pointers without echoing raw values."""
    text = str(error)
    if len(text) > 512 or _SAFE_ERROR.fullmatch(text) is None:
        text = "Synthetic cash request was refused"
    return ValueError(text)
