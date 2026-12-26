"""Bounded private DTO custody. Importing this module performs no operation.

This is a trusted M0 harness, not an operating-system sandbox. Ciphertext and
metadata are the only return channels; old converters are never imported.
"""

from __future__ import annotations

import base64
import contextlib
import errno
import hashlib
import hmac
import json
import os
import re
import selectors
import signal
import stat
import subprocess
import time
import zlib
from pathlib import Path

CHUNK = 65536
MIB = 1024 * 1024
SCRATCH_BYTES = 96 * MIB
OUTPUT_BYTES = 4 * MIB
METADATA_BYTES = MIB


class AuditHarnessError(ValueError):
    """Only a fixed safe enum is exposed, never an underlying exception body."""

    def __init__(self, code):
        if not isinstance(code, str) or re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", code) is None:
            code = "INTERNAL_FAILURE"
        self.code = code
        super().__init__(code)


def require(value, code):
    if not value:
        raise AuditHarnessError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    def no_number(_value):
        raise AuditHarnessError("INVALID_JSON_NUMBER")

    try:
        return json.loads(
            raw, object_pairs_hook=pairs, parse_float=no_number, parse_constant=no_number
        )
    except (ValueError, UnicodeError, RecursionError):
        raise AuditHarnessError("INVALID_JSON") from None


def remaining(deadline):
    value = deadline - time.monotonic()
    require(value > 0, "DEADLINE")
    return value


@contextlib.contextmanager
def bounded_timer(deadline):
    """Interrupt blocking IO without extending an already active parent timer."""
    prior_handler = signal.getsignal(signal.SIGALRM)
    prior_delay, interval = signal.getitimer(signal.ITIMER_REAL)
    require(not interval, "INTERVAL_TIMER_UNSUPPORTED")
    started = time.monotonic()

    def expired(_number, _frame):
        raise AuditHarnessError("DEADLINE")

    signal.signal(signal.SIGALRM, expired)
    delay = remaining(deadline)
    signal.setitimer(signal.ITIMER_REAL, min(delay, prior_delay) if prior_delay else delay)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, prior_handler)
        if prior_delay:
            signal.setitimer(
                signal.ITIMER_REAL, max(0.000001, prior_delay - (time.monotonic() - started))
            )


def directory(path):
    require(path.is_absolute() and path.is_dir(), "UNSAFE_DIRECTORY")
    require(not any(item.is_symlink() for item in (path, *path.parents)), "SYMLINK")
    require(path.resolve(strict=True) == path, "UNSAFE_DIRECTORY")


def open_read(path):
    directory(path.parent)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "NOT_REGULAR")
    require(before.st_uid == os.getuid(), "INPUT_OWNER")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    after = os.fstat(descriptor)
    if not stat.S_ISREG(after.st_mode) or (before.st_dev, before.st_ino) != (
        after.st_dev,
        after.st_ino,
    ):
        os.close(descriptor)
        raise AuditHarnessError("INPUT_CHANGED")
    return os.fdopen(descriptor, "rb", buffering=0)


def snapshot(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def hash_file(path, cap, deadline, expected=None):
    digest = hashlib.sha256()
    count = 0
    with open_read(path) as stream:
        before = os.fstat(stream.fileno())
        require(before.st_size <= cap, "FILE_LIMIT")
        while True:
            remaining(deadline)
            chunk = stream.read(min(CHUNK, cap - count + 1))
            if not chunk:
                break
            count += len(chunk)
            require(count <= cap, "FILE_LIMIT")
            digest.update(chunk)
        require(snapshot(before) == snapshot(os.fstat(stream.fileno())), "INPUT_CHANGED")
        require(count == before.st_size, "INPUT_CHANGED")
    result = {"bytes": count, "sha256": digest.hexdigest()}
    if expected is not None:
        require(result["bytes"] == expected["bytes"], "INPUT_SIZE")
        require(hmac.compare_digest(result["sha256"], expected["sha256"]), "INPUT_HASH")
    return result


def read_file(path, cap, deadline):
    with open_read(path) as stream:
        before = os.fstat(stream.fileno())
        require(before.st_size <= cap, "FILE_LIMIT")
        remaining(deadline)
        raw = stream.read(cap + 1)
        require(len(raw) <= cap and len(raw) == before.st_size, "FILE_LIMIT")
        require(snapshot(before) == snapshot(os.fstat(stream.fileno())), "INPUT_CHANGED")
        return raw


class Scratch:
    """Reserve before writing; retain charged partial files until verified deletion."""

    def __init__(self):
        self.files = {}
        self.peak = 0
        self.observed_peak = 0
        self.write_failures = []
        self.stdio_output_bytes = 0
        self.diagnostic_bytes = {"stdout": 0, "stderr": 0}

    def reserve(self, path, count, category="metadata"):
        require(type(count) is int and count >= 0, "INVALID_RESERVATION")
        require(category in {"staging", "metadata", "output", "return"}, "INVALID_CATEGORY")
        key = str(path)
        candidates = dict(self.files)
        candidates[key] = (count, category)
        total = sum(size for size, _kind in candidates.values())
        require(len(candidates) <= 32 and total <= SCRATCH_BYTES, "SCRATCH_LIMIT")
        for kind, limit in (("metadata", METADATA_BYTES), ("output", OUTPUT_BYTES)):
            subtotal = sum(n for n, group in candidates.values() if group == kind)
            if kind == "output":
                subtotal += self.stdio_output_bytes
            require(subtotal <= limit, "CATEGORY_LIMIT")
        self.files = candidates
        self.peak = max(self.peak, total)

    def consume_stdio(self, count, channel):
        require(channel in self.diagnostic_bytes, "INVALID_STDIO_CHANNEL")
        self.stdio_output_bytes += count
        self.diagnostic_bytes[channel] += count
        require(self.diagnostic_bytes[channel] <= 65536, "OPERATION_STDIO_LIMIT")
        require(self.stdio_output_bytes <= 131072, "OPERATION_STDIO_LIMIT")
        outputs = sum(n for n, kind in self.files.values() if kind == "output")
        require(outputs + self.stdio_output_bytes <= OUTPUT_BYTES, "CATEGORY_LIMIT")

    def remove(self, path):
        path.unlink(missing_ok=True)
        require(not path.exists() and not path.is_symlink(), "CLEANUP_FAILED")
        self.files.pop(str(path), None)

    def stock(self):
        actual = 0
        for name, (charged, _kind) in self.files.items():
            path = Path(name)
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "SCRATCH_TYPE")
            require(info.st_size <= charged, "UNCHARGED_BYTES")
            actual += info.st_size
        self.observed_peak = max(self.observed_peak, actual)
        return {
            "files": len(self.files),
            "reserved_bytes": sum(n for n, _ in self.files.values()),
            "observed_bytes": actual,
        }

    def observe_write(self, path, requested, returned, error, category):
        actual = 0
        current = None
        for name, (reserved, _kind) in self.files.items():
            candidate = Path(name)
            if not candidate.exists():
                continue
            info = candidate.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "SCRATCH_TYPE")
            require(info.st_size <= reserved, "UNCHARGED_BYTES")
            actual += info.st_size
            if candidate == path:
                current = info.st_size
        self.observed_peak = max(self.observed_peak, actual)
        if error and len(self.write_failures) < 8:
            self.write_failures.append(
                {
                    "category": category,
                    "requested_bytes": requested,
                    "returned_bytes": returned,
                    "observed_size_bytes": current,
                    "error": error,
                }
            )


def new_file(path, account, category):
    directory(path.parent)
    prior = account.files.get(str(path))
    account.reserve(path, 0, category)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except BaseException:
        if prior is None:
            account.files.pop(str(path), None)
        else:
            account.files[str(path)] = prior
        raise
    return os.fdopen(descriptor, "wb", buffering=0)


def write_chunk(stream, path, chunk, count, cap, account, deadline, category):
    remaining(deadline)
    updated = count + len(chunk)
    require(updated <= cap, "OUTPUT_LIMIT")
    account.reserve(path, updated, category)
    returned = None
    error = None
    try:
        returned = stream.write(chunk)
        error = "SHORT_WRITE" if returned != len(chunk) else None
        require(error is None, "SHORT_WRITE")
    except OSError as exc:
        error = "WRITE_NO_SPACE" if exc.errno == errno.ENOSPC else "WRITE_IO_ERROR"
        raise AuditHarnessError(error) from None
    finally:
        account.observe_write(path, len(chunk), returned, error, category)
    return updated


def write_json(path, value, cap, account, deadline, category="metadata"):
    raw = canonical(value)
    require(len(raw) <= cap, "REPORT_LIMIT")
    with new_file(path, account, category) as stream:
        write_chunk(stream, path, raw, 0, cap, account, deadline, category)
        os.fsync(stream.fileno())
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def kill_group(process, deadline):
    """Kill only this start_new_session child group, and evidence actual absence."""
    for number in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, number)
        if process.poll() is None:
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=max(0.001, min(0.5, deadline - time.monotonic())))
    require(process.poll() is not None, "CHILD_NOT_REAPED")
    process.wait(timeout=max(0.001, deadline - time.monotonic()))
    try:
        os.killpg(process.pid, 0)
    except ProcessLookupError:
        return True
    raise AuditHarnessError("PROCESS_GROUP_REMAINS")


class Children:
    """The sole four data-operation processes; no shell and no retry."""

    def __init__(self):
        self.used = []
        self.receipts = []
        self.journal = []
        self.journal_path = None
        self.account = None
        self.operation_deadline = None

    def attach_journal(self, path, account, deadline):
        require(self.journal_path is None and not self.used, "JOURNAL_ALREADY_STARTED")
        with new_file(path, account, "output") as stream:
            os.fsync(stream.fileno())
        self.journal_path, self.account, self.operation_deadline = path, account, deadline

    def record(self, value):
        require(len(self.journal) < 8, "JOURNAL_LIMIT")
        if self.journal_path is not None:
            raw = canonical(value) + b"\n"
            before = self.journal_path.lstat()
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "JOURNAL_TYPE")
            descriptor = os.open(self.journal_path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "wb", buffering=0) as stream:
                require(snapshot(before) == snapshot(os.fstat(stream.fileno())), "JOURNAL_CHANGED")
                write_chunk(
                    stream,
                    self.journal_path,
                    raw,
                    before.st_size,
                    65536,
                    self.account,
                    self.operation_deadline,
                    "output",
                )
                os.fsync(stream.fileno())
        self.journal.append(dict(value))

    def run(
        self,
        role,
        argv,
        deadline,
        *,
        source=None,
        target=None,
        cap=65536,
        account=None,
        cleanup_deadline=None,
    ):
        require(role in {"git", "decrypt", "worker", "encrypt"}, "CHILD_ROLE")
        require(role not in self.used and len(self.used) < 4, "CHILD_BUDGET")
        self.used.append(role)
        remaining(deadline)
        stdout = bytearray()
        errors = hashlib.sha256()
        counts = {"stdout": 0, "stderr": 0}
        process = None
        selector = selectors.DefaultSelector()
        receipt = {"role": role, "exit": None, "reaped": False, "group_absent": False}
        self.receipts.append(receipt)
        self.record({"kind": "intent", "role": role, "ordinal": len(self.used)})
        try:
            process = subprocess.Popen(
                argv,
                stdin=source if source is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": "UTC"},
                close_fds=True,
                start_new_session=True,
            )
            assert process.stdout is not None and process.stderr is not None
            for stream, label in ((process.stdout, "stdout"), (process.stderr, "stderr")):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, label)
            while selector.get_map():
                for key, _event in selector.select(min(0.05, remaining(deadline))):
                    label = key.data
                    limit = cap if label == "stdout" else 65536
                    read_limit = min(CHUNK, limit - counts[label] + 1)
                    diagnostic = label == "stderr" or target is None
                    if self.account is not None and diagnostic:
                        read_limit = min(
                            read_limit, 65536 - self.account.diagnostic_bytes[label] + 1
                        )
                    chunk = os.read(key.fileobj.fileno(), read_limit)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    counts[label] += len(chunk)
                    if label == "stderr":
                        errors.update(chunk)
                    if self.account is not None and diagnostic:
                        self.account.consume_stdio(len(chunk), label)
                    require(counts[label] <= limit, "CHILD_STDIO_LIMIT")
                    if label != "stderr":
                        if target is None:
                            stdout.extend(chunk)
                        else:
                            stream, path, category = target
                            write_chunk(
                                stream,
                                path,
                                chunk,
                                counts[label] - len(chunk),
                                cap,
                                account,
                                deadline,
                                category,
                            )
                    if role in {"git", "worker"}:
                        require(sum(counts.values()) <= 131072, "CHILD_STDIO_LIMIT")
            receipt["exit"] = process.wait(timeout=remaining(deadline))
            require(receipt["exit"] == 0, "CHILD_FAILED")
            return bytes(stdout)
        except BaseException as exc:
            receipt["error"] = exc.code if isinstance(exc, AuditHarnessError) else "CHILD_FAILURE"
            raise
        finally:
            selector.close()
            receipt.update(counts)
            receipt["stderr_sha256"] = errors.hexdigest()
            try:
                if process is not None:
                    stop = min(
                        cleanup_deadline if cleanup_deadline is not None else deadline,
                        time.monotonic() + 2,
                    )
                    receipt["group_absent"] = kill_group(process, stop)
                    receipt["reaped"] = process.poll() is not None
                    receipt["exit"] = process.returncode
                    for stream in (process.stdout, process.stderr):
                        if stream is not None:
                            stream.close()
            finally:
                self.record({"kind": "return", "ordinal": len(self.used), **receipt})


def inflate(source, target, expected, account, deadline):
    decoder = zlib.decompressobj(31)
    count = 0
    with open_read(source) as stream, new_file(target, account, "staging") as output:
        while True:
            remaining(deadline)
            chunk = stream.read(CHUNK)
            if not chunk:
                break
            require(not decoder.eof, "GZIP_TRAILING")
            while chunk:
                decoded = decoder.decompress(chunk, min(CHUNK, 24 * MIB - count + 1))
                count = write_chunk(
                    output, target, decoded, count, 24 * MIB, account, deadline, "staging"
                )
                require(not decoder.unused_data, "GZIP_TRAILING")
                chunk = decoder.unconsumed_tail
        require(decoder.eof, "GZIP_TRUNCATED")
        os.fsync(output.fileno())
    hash_file(target, 24 * MIB, deadline, expected)


def require_authenticated_cms(path, deadline):
    """Inspect only DER algorithm headers, before any plaintext interpretation."""
    with open_read(path) as stream:
        total = os.fstat(stream.fileno()).st_size
        remaining(deadline)
        raw = stream.read(CHUNK)

    def item(offset):
        require(offset + 2 <= len(raw), "CMS_DER_HEADER")
        tag, length = raw[offset], raw[offset + 1]
        start = offset + 2
        if length & 128:
            width = length & 127
            require(1 <= width <= 4 and start + width <= len(raw), "CMS_DER_LENGTH")
            require(raw[start] != 0, "CMS_DER_LENGTH")
            length = int.from_bytes(raw[start : start + width])
            require(length >= 128, "CMS_DER_LENGTH")
            start += width
        require(start + length <= total, "CMS_DER_LENGTH")
        return tag, start, start + length

    def oid(offset, expected):
        tag, start, end = item(offset)
        require(tag == 6 and end <= len(raw) and raw[start:end] == expected, "CMS_ALGORITHM")
        return end

    tag, begin, end = item(0)
    require(tag == 48 and end == total, "CMS_DER_HEADER")
    offset = oid(begin, bytes.fromhex("2a864886f70d0109100117"))
    tag, begin, _end = item(offset)
    require(tag == 160, "CMS_DER_HEADER")
    tag, begin, _end = item(begin)
    require(tag == 48, "CMS_DER_HEADER")
    tag, _begin, offset = item(begin)
    require(tag == 2, "CMS_DER_HEADER")
    tag, _begin, end = item(offset)
    if tag == 160:
        offset = end
        tag, _begin, end = item(offset)
    require(tag == 49, "CMS_DER_HEADER")
    tag, begin, _end = item(end)
    require(tag == 48, "CMS_DER_HEADER")
    offset = oid(begin, bytes.fromhex("2a864886f70d010701"))
    tag, begin, _end = item(offset)
    require(tag == 48, "CMS_DER_HEADER")
    oid(begin, bytes.fromhex("60864801650304012e"))


def _octal(value):
    value = value.strip(b"\x00 ")
    require(bool(value) and re.fullmatch(b"[0-7]+", value) is not None, "TAR_NUMBER")
    return int(value, 8)


def extract_exact(archive, destination, members, account, deadline):
    """Strict USTAR reader: exactly three regular flat members, never extractall."""
    require(
        set(members) == {"source-events.jsonl", "dispositions.jsonl", "input-manifest.json"},
        "PACKET_MEMBERS",
    )
    seen = set()

    def exact(stream, count):
        remaining(deadline)
        value = stream.read(count)
        require(len(value) == count, "TAR_TRUNCATED")
        return value

    with open_read(archive) as stream:
        while True:
            block = exact(stream, 512)
            if not any(block):
                require(not any(exact(stream, 512)), "TAR_TERMINATOR")
                while tail := stream.read(CHUNK):
                    remaining(deadline)
                    require(not any(tail), "TAR_TRAILING")
                break
            require(
                _octal(block[148:156]) == sum(block[:148] + b" " * 8 + block[156:]), "TAR_CHECKSUM"
            )
            require(block[257:265] == b"ustar\x0000", "TAR_FORMAT")
            require(block[156:157] in {b"0", b"\x00"} and not any(block[157:257]), "TAR_TYPE")
            require(not any(block[345:500]), "TAR_PREFIX")
            raw_name, separator, padding = block[:100].partition(b"\x00")
            require(bool(separator) and not any(padding), "TAR_NAME")
            try:
                name = raw_name.decode("ascii")
            except UnicodeError:
                raise AuditHarnessError("TAR_NAME") from None
            require(name in members and name not in seen, "TAR_MEMBER")
            seen.add(name)
            size = _octal(block[124:136])
            require(size == members[name]["bytes"], "TAR_MEMBER_SIZE")
            digest = hashlib.sha256()
            count = 0
            path = destination / name
            category = "metadata" if name == "input-manifest.json" else "staging"
            with new_file(path, account, category) as output:
                while count < size:
                    chunk = exact(stream, min(CHUNK, size - count))
                    count = write_chunk(
                        output, path, chunk, count, size, account, deadline, category
                    )
                    digest.update(chunk)
                os.fsync(output.fileno())
            require(digest.hexdigest() == members[name]["sha256"], "TAR_MEMBER_HASH")
            require(not any(exact(stream, (-size) % 512)), "TAR_PADDING")
            path.chmod(0o400)
    require(seen == set(members), "TAR_MEMBERS_MISSING")


def pack_reports(files, target, account, deadline):
    """Small closed JSON inventory, not a second DTO serialization or interpretation."""
    inventory = []
    for path in files:
        raw = read_file(path, MIB, deadline)
        # Preserve exact safe report bytes across Python/Node number spellings.
        strict_json(raw)
        inventory.append(
            {
                "name": path.name,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "data_base64": base64.b64encode(raw).decode("ascii"),
            }
        )
    return write_json(
        target,
        {"schema": "tickwitness.sealed-dto-audit-return/v1", "files": inventory},
        OUTPUT_BYTES,
        account,
        deadline,
        "output",
    )
