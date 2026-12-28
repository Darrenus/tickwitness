"""Safe single-file adapter for bounded synthetic source derivation."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from tickwitness.application.spot_source_mapping import derive_synthetic_spot
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    MAX_REQUEST_BYTES,
    SpotSourceMappingValidationError,
)
from tickwitness.infrastructure.safe_input import InputReadError, read_regular_file

COMMANDS = frozenset({"map-synthetic-spot"})
_SAFE_ERROR = re.compile(r"[A-Z0-9_]+ at /(?:[A-Za-z0-9_<>]+(?:/[A-Za-z0-9_<>]+)*)?")


def add_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    mapper = commands.add_parser(
        "map-synthetic-spot", help="Derive original synthetic observations and source crosswalk"
    )
    mapper.add_argument("fixture", help="Relative original synthetic .json under --input-root")
    mapper.add_argument("--input-root", required=True, type=Path)


def execute(arguments: argparse.Namespace) -> bytes:
    try:
        request = read_regular_file(
            arguments.input_root,
            arguments.fixture,
            max_bytes=MAX_REQUEST_BYTES,
            allowed_suffixes=frozenset({".json"}),
        )
    except InputReadError as error:
        raise InputReadError("Synthetic mapping input could not be safely read") from error
    return derive_synthetic_spot(request).canonical_bytes


def sanitized_validation_error(error: SpotSourceMappingValidationError) -> ValueError:
    """Only expose bounded validation codes and whitelisted field pointers."""
    text = str(error)
    if len(text) > 512 or _SAFE_ERROR.fullmatch(text) is None:
        text = "Synthetic mapping request was refused"
    return ValueError(text)
