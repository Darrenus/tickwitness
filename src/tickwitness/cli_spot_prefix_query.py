"""Safe single-file CLI boundary for synthetic complete-carrier prefix queries."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from tickwitness.application.spot_prefix_query import query_synthetic_spot
from tickwitness.domain.data_evidence.spot_prefix_query import (
    MAX_REQUEST_BYTES,
    SpotPrefixQueryValidationError,
    validate_synthetic_spot_cutoffs,
)
from tickwitness.infrastructure.safe_input import InputReadError, read_regular_file

COMMANDS = frozenset({"query-synthetic-spot"})
_SAFE_ERROR = re.compile(r"[A-Z0-9_]+ at /(?:[A-Za-z0-9_<>]+(?:/[A-Za-z0-9_<>]+)*)?")
_INTEGER = re.compile(r"-?[0-9]{1,80}")


def add_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    query = commands.add_parser(
        "query-synthetic-spot", help="Query a bounded original synthetic carrier prefix model"
    )
    query.add_argument("fixture", help="Relative original synthetic .json under --input-root")
    query.add_argument("--input-root", required=True, type=Path)
    # Parse bounded strings ourselves so invalid numeric values never enter diagnostics.
    query.add_argument("--carrier-prefix", required=True)
    query.add_argument("--utc-ceiling-ns", required=True)


def _integer(value: str, pointer: str) -> int:
    if _INTEGER.fullmatch(value) is None:
        raise SpotPrefixQueryValidationError("INVALID_CUTOFF_TYPE", pointer)
    return int(value)


def execute(arguments: argparse.Namespace) -> bytes:
    prefix = _integer(arguments.carrier_prefix, "/carrier_prefix")
    ceiling = _integer(arguments.utc_ceiling_ns, "/utc_ceiling_ns")
    validate_synthetic_spot_cutoffs(carrier_prefix=prefix, utc_ceiling_ns=ceiling)
    try:
        request = read_regular_file(
            arguments.input_root,
            arguments.fixture,
            max_bytes=MAX_REQUEST_BYTES,
            allowed_suffixes=frozenset({".json"}),
        )
    except InputReadError as error:
        raise InputReadError("Synthetic prefix input could not be safely read") from error
    return query_synthetic_spot(
        request, carrier_prefix=prefix, utc_ceiling_ns=ceiling
    ).canonical_bytes


def sanitized_validation_error(error: SpotPrefixQueryValidationError) -> ValueError:
    """Keep bounded codes/pointers; never expose input values or exception chains."""
    text = str(error)
    if len(text) > 512 or _SAFE_ERROR.fullmatch(text) is None:
        text = "Synthetic prefix query was refused"
    return ValueError(text)
