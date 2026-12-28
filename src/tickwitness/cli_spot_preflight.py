"""Read one bounded synthetic fixture and return its canonical inspection."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from tickwitness.application.spot_preflight import inspect_spot_preflight
from tickwitness.domain.data_evidence.spot_preflight import (
    MAX_REQUEST_BYTES,
    SpotPreflightValidationError,
)
from tickwitness.infrastructure.safe_input import InputReadError, read_regular_file

COMMANDS = frozenset({"inspect-spot-preflight"})
_SAFE_ERROR_TEXT = re.compile(r"[A-Za-z0-9_.$\[\]/: ()-]{1,512}")
_SAFE_INPUT_REASONS = frozenset(
    {
        "max_bytes must be a positive integer",
        "Input must be a relative path of an allowed type without traversal",
        "Safe directory-relative import is unsupported on this platform",
        "Input must be a regular file",
        "Input exceeds max_bytes",
        "Input changed while being read",
        "Cannot safely open input: No such file or directory",
        "Cannot safely open input: Too many levels of symbolic links",
        "Cannot safely open input: Not a directory",
        "Cannot safely open input: Permission denied",
        "Cannot safely open input: File name too long",
        "Cannot safely open input: Invalid argument",
    }
)


def add_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    inspector = commands.add_parser(
        "inspect-spot-preflight",
        help="Inspect a bounded synthetic spot fixture and exact units",
    )
    inspector.add_argument("fixture", help="Relative synthetic fixture .json under --input-root")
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
        reason = str(error)
        if reason not in _SAFE_INPUT_REASONS:
            reason = "Synthetic preflight input could not be safely read"
        raise InputReadError(reason) from error
    return inspect_spot_preflight(request).canonical_bytes


def sanitized_validation_error(error: SpotPreflightValidationError) -> ValueError:
    """Keep the legacy JSON error envelope bounded without echoing payloads."""
    text = str(error)
    if _SAFE_ERROR_TEXT.fullmatch(text) is None:
        text = "Synthetic preflight request was refused"
    return ValueError(text)
