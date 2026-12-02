#!/usr/bin/env python3
"""Observe actual synthetic-test JUnit without qualifying or changing a host."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_JUNIT_BYTES = 1_048_576
MAX_REPORT_BYTES = 16_384
_COUNTS = {"tests", "failures", "errors", "skipped"}
_SUITE_ATTRIBUTES = _COUNTS | {"name", "time", "timestamp", "hostname", "id", "package"}
_CASE_ATTRIBUTES = {"classname", "name", "time", "file", "line", "url"}
_METADATA = {"properties", "system-out", "system-err"}
_OUTCOMES = {"failure": "failures", "error": "errors", "skipped": "skipped"}
_IDENTITY_FIELDS = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")


def _same_file(first: os.stat_result, second: os.stat_result) -> bool:
    return all(getattr(first, key) == getattr(second, key) for key in _IDENTITY_FIELDS)


def _read_junit(path: Path) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_JUNIT_BYTES:
            raise ValueError("JUnit input is not a bounded regular file")
        raw = os.read(descriptor, MAX_JUNIT_BYTES + 1)
        after = os.fstat(descriptor)
        named = os.stat(path, follow_symlinks=False)
        if (
            len(raw) > MAX_JUNIT_BYTES
            or len(raw) != before.st_size
            or not _same_file(before, after)
            or not _same_file(after, named)
        ):
            raise ValueError("JUnit input changed or exceeded its bound")
        return raw
    finally:
        os.close(descriptor)


def _whitespace(value: str | None) -> None:
    if value is not None and value.strip():
        raise ValueError("Unexpected XML text outside an ordinary metadata field")


def _counts(element: ET.Element) -> dict[str, int]:
    result = {}
    for key in sorted(_COUNTS):
        value = element.get(key)
        if value is None or re.fullmatch(r"0|[1-9][0-9]*", value) is None:
            raise ValueError("JUnit counts are missing or invalid")
        result[key] = int(value)
    return result


def _metadata(element: ET.Element) -> None:
    if element.attrib:
        raise ValueError("Unexpected metadata attributes")
    if element.tag in {"system-out", "system-err"}:
        if list(element):
            raise ValueError("Nested XML in a captured output field")
        return
    _whitespace(element.text)
    for child in element:
        if (
            child.tag != "property"
            or set(child.attrib) != {"name", "value"}
            or not child.attrib["name"].strip()
            or list(child)
        ):
            raise ValueError("Unsupported property metadata")
        _whitespace(child.text)
        _whitespace(child.tail)


def _case(element: ET.Element) -> tuple[tuple[str, str], str | None]:
    if set(element.attrib) - _CASE_ATTRIBUTES:
        raise ValueError("Unsupported testcase attributes")
    identity = (element.get("classname", ""), element.get("name", ""))
    if not all(value.strip() for value in identity):
        raise ValueError("Testcase classname and name must be nonempty")
    _whitespace(element.text)
    outcome = None
    metadata_seen = set()
    for child in element:
        _whitespace(child.tail)
        if child.tag in _OUTCOMES:
            if outcome is not None or list(child) or set(child.attrib) - {"message", "type"}:
                raise ValueError("Testcase outcomes are ambiguous or unsupported")
            outcome = str(child.tag)
        elif child.tag in _METADATA and child.tag not in metadata_seen:
            _metadata(child)
            metadata_seen.add(child.tag)
        else:
            raise ValueError("Unsupported or duplicate testcase XML child")
    return identity, outcome


def assess_junit(raw: bytes) -> tuple[str, dict[str, int] | None, str | None]:
    """Classify bounded observed cases; no header-only or skipped success exists."""
    try:
        if not isinstance(raw, bytes) or len(raw) > MAX_JUNIT_BYTES:
            raise ValueError("JUnit bytes exceed their bound")
        text = raw.decode("utf-8", errors="strict")
        if "\x00" in text or re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, flags=re.I):
            raise ValueError("Unsafe XML declaration or encoding")
        encoding = re.match(r"\ufeff?<\?xml\s+[^?]*\bencoding\s*=\s*['\"]([^'\"]+)['\"]", text)
        if encoding is not None and encoding[1].lower() not in {"utf-8", "utf8"}:
            raise ValueError("JUnit XML encoding is not UTF-8")
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
        root = ET.fromstring(text, parser=parser)
        wrapper_counts = None
        if root.tag == "testsuites":
            if set(root.attrib) - _SUITE_ATTRIBUTES:
                raise ValueError("Unsupported testsuites attributes")
            _whitespace(root.text)
            children = list(root)
            if len(children) != 1 or children[0].tag != "testsuite":
                raise ValueError("Exactly one testsuite must be observed")
            _whitespace(children[0].tail)
            if _COUNTS.intersection(root.attrib):
                wrapper_counts = _counts(root)
            suite = children[0]
        elif root.tag == "testsuite":
            suite = root
        else:
            raise ValueError("Unsupported JUnit root")
        if set(suite.attrib) - _SUITE_ATTRIBUTES:
            raise ValueError("Unsupported testsuite attributes")
        declared = _counts(suite)
        actual = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        names = set()
        metadata_seen = set()
        _whitespace(suite.text)
        for child in suite:
            _whitespace(child.tail)
            if child.tag == "testcase":
                identity, outcome = _case(child)
                if identity in names:
                    raise ValueError("Duplicate testcase identity")
                names.add(identity)
                actual["tests"] += 1
                if outcome is not None:
                    actual[_OUTCOMES[outcome]] += 1
            elif child.tag in _METADATA and child.tag not in metadata_seen:
                _metadata(child)
                metadata_seen.add(child.tag)
            else:
                raise ValueError("Unsupported or duplicate testsuite XML child")
        if not names or actual != declared or wrapper_counts not in (None, actual):
            raise ValueError("Actual nonempty testcase counts do not match every header")
        if actual["skipped"]:
            return "UNKNOWN", actual, "JUnit contains skipped or xfailed cases"
        if actual["failures"] or actual["errors"]:
            return "FAILURE", actual, None
        return "PASS", actual, None
    except (ET.ParseError, UnicodeError, ValueError, RecursionError):
        return "UNKNOWN", None, "JUnit is malformed, unsafe, incomplete or unsupported"


def _publish(path: Path, raw: bytes) -> None:
    """Publish complete bytes by one exclusive same-directory hard link."""
    descriptor, temporary = tempfile.mkstemp(prefix=".reference-contracts-", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        written = 0
        while written < len(raw):
            count = os.write(descriptor, raw[written:])
            if count <= 0:
                raise OSError("Report write did not complete")
            written += count
        os.fsync(descriptor)
        held = os.fstat(descriptor)
        named = os.stat(temporary_path, follow_symlinks=False)
        if (
            not stat.S_ISREG(held.st_mode)
            or held.st_size != len(raw)
            or held.st_nlink != 1
            or not _same_file(held, named)
        ):
            raise OSError("Report staging identity changed")
        os.link(temporary_path, path, follow_symlinks=False)
    finally:
        try:
            os.close(descriptor)
        finally:
            temporary_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-attempt", required=True)
    args = parser.parse_args(argv)
    if re.fullmatch(r"[0-9a-f]{40}", args.source_revision) is None or any(
        re.fullmatch(r"[1-9][0-9]*", value) is None for value in (args.run_id, args.run_attempt)
    ):
        print("Reference regression metadata is invalid.", file=sys.stderr)
        return 3
    try:
        status, tests, reason = assess_junit(_read_junit(args.junit))
    except (OSError, ValueError):
        status, tests, reason = "UNKNOWN", None, "JUnit input is missing, unreadable or unsafe"
    report = {
        "kind": "reference_contract_regression_observation_v1",
        "schema_version": 1,
        "scope": "SYNTHETIC_CONTRACT_REGRESSION_ONLY",
        "regression_status": status,
        "source_revision": args.source_revision,
        "run_id": args.run_id,
        "run_attempt": args.run_attempt,
        "tests": tests,
        "reason": reason,
        "host_qualification": "NOT_RUN",
        "legacy_GHA_reference": "NOT_QUALIFIED",
        "product_m1": "DISABLED",
        "independent_human_security": "NOT_PERFORMED",
    }
    raw = (
        json.dumps(
            report, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")
        )
        + "\n"
    ).encode("utf-8")
    if len(raw) > MAX_REPORT_BYTES:
        print("Reference regression report exceeds its complete byte bound.", file=sys.stderr)
        return 3
    try:
        _publish(args.output, raw)
    except OSError:
        print("Reference regression report publication refused.", file=sys.stderr)
        return 3
    return {"PASS": 0, "FAILURE": 1, "UNKNOWN": 2}[status]


if __name__ == "__main__":
    raise SystemExit(main())
