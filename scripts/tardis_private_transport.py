"""Bounded, credential-free transport and private evidence for the fixed Tardis slice.

This module performs no work at import. It does not admit research/replay execution.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import io
import json
import os
import re
import selectors
import signal
import ssl
import stat
import subprocess
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

_CHUNK = 65536
_FILTERS = [
    {"channel": channel, "symbols": ["XBT_USDT"]}
    for channel in ("orderBookL2", "trade", "instrument")
]


class TransportError(Exception):
    """An intentionally value-free error suitable for a public reason enum."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def _check_deadline(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TransportError("DEADLINE")
    return remaining


@contextlib.contextmanager
def _alarm(deadline: float):
    """Bound blocking DNS/connect/read/fsync too; only the trusted Linux main thread."""
    remaining = _check_deadline(deadline)
    if threading.current_thread() is not threading.main_thread():
        raise TransportError("MAIN_THREAD_REQUIRED")
    old_handler = signal.getsignal(signal.SIGALRM)
    old_delay, old_interval = signal.getitimer(signal.ITIMER_REAL)
    if old_interval:
        raise TransportError("INTERVAL_TIMER_UNSUPPORTED")
    start = time.monotonic()

    def expired(_number: int, _frame: object) -> None:
        raise TransportError("DEADLINE")

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, min(remaining, old_delay) if old_delay else remaining)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
        if old_delay:
            elapsed = time.monotonic() - start
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, old_delay - elapsed))


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise TransportError("DUPLICATE_FILTER_KEY")
        result[key] = value
    return result


def _validate_url(url: str) -> None:
    if type(url) is not str or any(ord(char) <= 32 or ord(char) == 127 for char in url):
        raise TransportError("URL_NOT_ALLOWED")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "api.tardis.dev" or parts.fragment:
        raise TransportError("URL_NOT_ALLOWED")
    if parts.path == "/v1/instruments/bitmex/XBT_USDT" and not parts.query:
        return
    if parts.path != "/v1/data-feeds/bitmex":
        raise TransportError("URL_NOT_ALLOWED")
    try:
        query = urllib.parse.parse_qs(parts.query, keep_blank_values=True, strict_parsing=True)
        if set(query) != {"from", "offset", "sliceSize", "filters"}:
            raise TransportError("URL_NOT_ALLOWED")
        if any(len(values) != 1 for values in query.values()):
            raise TransportError("URL_NOT_ALLOWED")
        if query["from"] != ["2026-07-01T00:00:00Z"] or query["sliceSize"] != ["1"]:
            raise TransportError("URL_NOT_ALLOWED")
        if query["offset"][0] not in {str(value) for value in range(10)}:
            raise TransportError("URL_NOT_ALLOWED")
        filters = json.loads(query["filters"][0], object_pairs_hook=_pairs)
        if filters != _FILTERS:
            raise TransportError("URL_NOT_ALLOWED")
    except (ValueError, KeyError, TypeError) as error:
        raise TransportError("URL_NOT_ALLOWED") from error


def _directory(path: Path) -> None:
    if not path.is_absolute() or not path.is_dir():
        raise TransportError("UNSAFE_DIRECTORY")
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise TransportError("SYMLINK")


def _new_file(path: Path) -> BinaryIO:
    _directory(path.parent)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    return os.fdopen(descriptor, "wb", buffering=0)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_bounded(
    url: str,
    output: Path,
    limit: int,
    deadline: float,
    request_seconds: int,
    encoding: str = "gzip",
) -> dict[str, Any]:
    """Keep a bounded wire-body prefix; no proxy, redirects, retries or credentials.

    The caller journals request intent before this call and accounts cumulative bytes.
    HTTP error bodies are not read. ``bytes`` and sha256 describe only retained bytes.
    """
    _validate_url(url)
    if type(limit) is not int or limit < 1 or request_seconds <= 0:
        raise TransportError("INVALID_LIMIT")
    if encoding not in {"gzip", "identity"}:
        raise TransportError("INVALID_ENCODING")
    result: dict[str, Any] = {
        "status": None,
        "bytes": 0,
        "observed_bytes": 0,
        "sha256": hashlib.sha256(b"").hexdigest(),
        "content_encoding": None,
        "completed": False,
        "error": None,
    }
    digest = hashlib.sha256()
    request_deadline = min(deadline, time.monotonic() + request_seconds)
    with _new_file(output) as target:
        try:
            with _alarm(request_deadline):
                opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({}),
                    urllib.request.HTTPSHandler(context=ssl.create_default_context()),
                    _NoRedirect(),
                )
                request = urllib.request.Request(
                    url,
                    headers={
                        "Accept-Encoding": encoding,
                        "User-Agent": "TickWitness-bounded-source-inspection/v1",
                        "Connection": "close",
                    },
                    method="GET",
                )
                with opener.open(request, timeout=_check_deadline(request_deadline)) as response:
                    result["status"] = response.status
                    actual_encoding = response.headers.get("Content-Encoding", "identity").lower()
                    result["content_encoding"] = actual_encoding
                    if response.status != 200:
                        raise TransportError("HTTP_STATUS")
                    if actual_encoding != encoding:
                        raise TransportError("CONTENT_ENCODING")
                    declared_length = response.headers.get("Content-Length")
                    if declared_length is not None and not re.fullmatch(r"[0-9]+", declared_length):
                        raise TransportError("HTTP_FRAMING")
                    while True:
                        _check_deadline(request_deadline)
                        chunk = response.read1(min(_CHUNK, limit + 1 - result["bytes"]))
                        if not chunk:
                            if declared_length is not None and result["observed_bytes"] != int(
                                declared_length
                            ):
                                raise TransportError("HTTP_INCOMPLETE")
                            result["completed"] = True
                            break
                        result["observed_bytes"] += len(chunk)
                        kept = chunk[: limit - result["bytes"]]
                        written = target.write(kept)
                        if written is None or written < 0 or written > len(kept):
                            raise TransportError("SHORT_WRITE")
                        digest.update(kept[:written])
                        result["bytes"] += written
                        if written != len(kept):
                            raise TransportError("SHORT_WRITE")
                        if len(chunk) > len(kept):
                            raise TransportError("BODY_LIMIT")
                    os.fsync(target.fileno())
        except urllib.error.HTTPError as error:
            result["status"] = error.code
            result["error"] = "REDIRECT" if 300 <= error.code < 400 else "HTTP_STATUS"
            error.close()
        except TransportError as error:
            result["completed"] = False
            result["error"] = error.reason
        except (TimeoutError, urllib.error.URLError):
            result["completed"] = False
            result["error"] = "NETWORK_OR_TIMEOUT"
        except http.client.HTTPException:
            result["completed"] = False
            result["error"] = "HTTP_FRAMING"
        except OSError:
            result["completed"] = False
            result["error"] = "IO_ERROR"
    result["sha256"] = digest.hexdigest()
    return result


def _write_prefix(target: BinaryIO, chunk: bytes, count: int, limit: int) -> int:
    kept = chunk[: limit - count]
    written = target.write(kept)
    if written != len(kept):
        raise TransportError("SHORT_WRITE")
    if len(chunk) > len(kept):
        raise TransportError("DECODED_LIMIT")
    return count + len(kept)


def decode_gzip(source: Path, target: Path, limit: int, deadline: float) -> int:
    """Decode every member, rejecting incomplete streams and any trailing corruption."""
    if type(limit) is not int or limit < 1 or source.is_symlink():
        raise TransportError("INVALID_GZIP_INPUT")
    _directory(source.parent)
    if not stat.S_ISREG(source.stat().st_mode):
        raise TransportError("INVALID_GZIP_INPUT")
    count = 0
    members = 0
    decoder: Any = None
    with _new_file(target) as output, source.open("rb") as compressed, _alarm(deadline):
        while True:
            _check_deadline(deadline)
            pending = compressed.read(_CHUNK)
            if not pending:
                break
            while pending:
                _check_deadline(deadline)
                if decoder is None:
                    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
                try:
                    chunk = decoder.decompress(pending, max(1, limit + 1 - count))
                except zlib.error as error:
                    raise TransportError("GZIP_CORRUPT") from error
                count = _write_prefix(output, chunk, count, limit)
                if decoder.eof:
                    members += 1
                    pending = decoder.unused_data
                    decoder = None
                else:
                    pending = decoder.unconsumed_tail
        if decoder is not None or members == 0:
            raise TransportError("GZIP_TRUNCATED")
        os.fsync(output.fileno())
    return count


def _safe_member(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,239}", name))
        and not path.is_absolute()
        and all(part not in {".", ".."} for part in name.split("/"))
        and path.as_posix() == name
    )


def _inventory(
    root: Path, deadline: float, file_limit: int, byte_limit: int
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    total = 0
    directory_count = 0
    for directory, directories, filenames in os.walk(root, followlinks=False):
        _check_deadline(deadline)
        directories.sort()
        filenames.sort()
        directory_count += len(directories)
        if len(entries) + len(filenames) > file_limit or directory_count > file_limit:
            raise TransportError("FILE_LIMIT")
        for child in directories:
            if (Path(directory) / child).is_symlink():
                raise TransportError("SYMLINK")
        for filename in filenames:
            file = Path(directory) / filename
            name = file.relative_to(root).as_posix()
            info = file.lstat()
            if not _safe_member(name) or name == "inventory.json":
                raise TransportError("UNSAFE_MEMBER")
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise TransportError("NONREGULAR_MEMBER")
            total += info.st_size
            if total > byte_limit:
                raise TransportError("PLAINTEXT_LIMIT")
            digest = hashlib.sha256()
            size = 0
            with file.open("rb") as stream:
                while chunk := stream.read(_CHUNK):
                    _check_deadline(deadline)
                    size += len(chunk)
                    digest.update(chunk)
            after = file.stat()
            if size != info.st_size or (info.st_ino, info.st_mtime_ns) != (
                after.st_ino,
                after.st_mtime_ns,
            ):
                raise TransportError("SOURCE_CHANGED")
            entries.append({"path": name, "bytes": size, "sha256": digest.hexdigest()})
    return entries


class _CheckedReader:
    def __init__(self, stream: BinaryIO, expected: dict[str, Any], deadline: float) -> None:
        self.stream = stream
        self.expected = expected
        self.deadline = deadline
        self.digest = hashlib.sha256()
        self.count = 0

    def read(self, count: int = -1) -> bytes:
        _check_deadline(self.deadline)
        chunk = self.stream.read(min(count, _CHUNK) if count >= 0 else _CHUNK)
        self.digest.update(chunk)
        self.count += len(chunk)
        return chunk

    def verify(self) -> None:
        if self.count != self.expected["bytes"]:
            raise TransportError("SOURCE_CHANGED")
        if self.digest.hexdigest() != self.expected["sha256"]:
            raise TransportError("SOURCE_CHANGED")


def _terminate(process: subprocess.Popen[bytes]) -> bool:
    if process.poll() is not None:
        return True
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            return False
    return True


def seal_evidence(
    private_root: Path,
    public_root: Path,
    certificate: Path,
    limits: dict[str, Any],
    deadline: float,
    *,
    name: str = "evidence",
) -> dict[str, Any]:
    """Stream a quiescent private tree to CMS; public output never contains plaintext.

    Caller pins certificate bytes and accounts other owned scratch outside these roots.
    A unique ``name`` permits eager sealing of individual committed segment trees.
    """
    _directory(private_root)
    _directory(public_root)
    if private_root.is_relative_to(public_root) or public_root.is_relative_to(private_root):
        raise TransportError("OVERLAPPING_ROOTS")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise TransportError("UNSAFE_SEAL_NAME")
    if certificate.is_symlink() or not certificate.is_file():
        raise TransportError("UNSAFE_CERTIFICATE")
    seal_deadline = min(deadline, time.monotonic() + int(limits["seal_seconds"]))
    entries = _inventory(
        private_root, seal_deadline, int(limits["files"]), int(limits["plaintext_bytes"])
    )
    prior_public = _inventory(
        public_root, seal_deadline, int(limits["files"]), int(limits["managed_bytes"])
    )
    plaintext_bytes = sum(entry["bytes"] for entry in entries)
    public_bytes = sum(entry["bytes"] for entry in prior_public)
    inventory = json.dumps(
        {"schema": "tardis-private-inventory/v1", "files": entries},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    if len(entries) + len(prior_public) + 2 > int(limits["files"]):
        raise TransportError("FILE_LIMIT")
    if plaintext_bytes + len(inventory) > int(limits["plaintext_bytes"]):
        raise TransportError("PLAINTEXT_LIMIT")
    if len(inventory) > int(limits["report_bytes"]):
        raise TransportError("INVENTORY_LIMIT")
    if plaintext_bytes + public_bytes + len(inventory) >= int(limits["managed_bytes"]):
        raise TransportError("MANAGED_LIMIT")
    output = public_root / f"{name}.cms"
    receipt_path = public_root / ("seal.json" if name == "evidence" else f"{name}-seal.json")
    partial = public_root / f"{name}.cms.partial"
    if any(file.exists() or file.is_symlink() for file in (output, receipt_path, partial)):
        raise TransportError("OUTPUT_EXISTS")
    result: dict[str, Any] = {
        "completed": False,
        "error": None,
        "ciphertext_file": output.name,
        "ciphertext_bytes": 0,
        "ciphertext_sha256": None,
        "inventory_sha256": hashlib.sha256(inventory).hexdigest(),
        "private_files": len(entries),
        "plaintext_bytes": plaintext_bytes,
        "recipient_sha256": hashlib.sha256(certificate.read_bytes()).hexdigest(),
        "openssl_exit": None,
        "openssl_stderr_bytes": 0,
        "openssl_stderr_observed_bytes": 0,
        "openssl_stderr_sha256": None,
        "process_reaped": None,
    }
    command = [
        "/usr/bin/openssl",
        "cms",
        "-encrypt",
        "-binary",
        "-stream",
        "-outform",
        "DER",
        "-aes-256-gcm",
        "-recip",
        str(certificate),
        "-keyopt",
        "rsa_padding_mode:oaep",
        "-keyopt",
        "rsa_oaep_md:sha256",
        "-keyopt",
        "rsa_mgf1_md:sha256",
    ]
    process: subprocess.Popen[bytes] | None = None
    producer: threading.Thread | None = None
    producer_errors: list[str] = []
    ciphertext_digest = hashlib.sha256()
    stderr_digest = hashlib.sha256()
    selector = selectors.DefaultSelector()

    def produce() -> None:
        assert process is not None and process.stdin is not None
        try:
            with tarfile.open(fileobj=process.stdin, mode="w|", format=tarfile.USTAR_FORMAT) as tar:
                for entry in entries:
                    _check_deadline(seal_deadline)
                    file = private_root / entry["path"]
                    _directory(file.parent)
                    descriptor = os.open(file, os.O_RDONLY | os.O_NOFOLLOW)
                    with os.fdopen(descriptor, "rb") as stream:
                        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                            raise TransportError("NONREGULAR_MEMBER")
                        reader = _CheckedReader(stream, entry, seal_deadline)
                        info = tarfile.TarInfo(entry["path"])
                        info.size = entry["bytes"]
                        info.mode = 0o600
                        tar.addfile(info, reader)
                        reader.verify()
                info = tarfile.TarInfo("inventory.json")
                info.size = len(inventory)
                info.mode = 0o600
                tar.addfile(info, io.BytesIO(inventory))
        except TransportError as error:
            producer_errors.append(error.reason)
        except (OSError, ValueError, tarfile.TarError):
            producer_errors.append("TAR_ERROR")
        except Exception:
            producer_errors.append("TAR_THREAD_ERROR")
        finally:
            with contextlib.suppress(OSError):
                process.stdin.close()

    try:
        _check_deadline(seal_deadline)
        with _new_file(partial) as target:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"},
                close_fds=True,
                start_new_session=True,
            )
            assert process.stdout is not None and process.stderr is not None
            for stream, label in ((process.stdout, "cipher"), (process.stderr, "stderr")):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, label)
            producer = threading.Thread(target=produce, daemon=True)
            producer.start()
            while selector.get_map():
                remaining = _check_deadline(seal_deadline)
                for key, _events in selector.select(min(0.1, remaining)):
                    read_size = _CHUNK
                    if key.data == "stderr":
                        read_size = min(
                            _CHUNK, int(limits["stdio_bytes"]) - result["openssl_stderr_bytes"] + 1
                        )
                    chunk = os.read(key.fileobj.fileno(), read_size)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    if key.data == "stderr":
                        result["openssl_stderr_observed_bytes"] += len(chunk)
                        kept = chunk[: int(limits["stdio_bytes"]) - result["openssl_stderr_bytes"]]
                        result["openssl_stderr_bytes"] += len(kept)
                        stderr_digest.update(kept)
                        if len(chunk) != len(kept):
                            raise TransportError("STDERR_LIMIT")
                        continue
                    new_size = result["ciphertext_bytes"] + len(chunk)
                    if new_size > int(limits["ciphertext_bytes"]):
                        raise TransportError("CIPHERTEXT_LIMIT")
                    if plaintext_bytes + public_bytes + new_size + len(inventory) > int(
                        limits["managed_bytes"]
                    ):
                        raise TransportError("MANAGED_LIMIT")
                    if target.write(chunk) != len(chunk):
                        raise TransportError("SHORT_WRITE")
                    ciphertext_digest.update(chunk)
                    result["ciphertext_bytes"] = new_size
            result["openssl_exit"] = process.wait(timeout=_check_deadline(seal_deadline))
            producer.join(timeout=_check_deadline(seal_deadline))
            if producer.is_alive():
                raise TransportError("TAR_THREAD_INCOMPLETE")
            if producer_errors:
                raise TransportError(producer_errors[0])
            if result["openssl_exit"] != 0 or result["ciphertext_bytes"] == 0:
                raise TransportError("OPENSSL_FAILED")
            os.fsync(target.fileno())
        _check_deadline(seal_deadline)
        physical_digest = hashlib.sha256()
        physical_bytes = 0
        with partial.open("rb") as check:
            while chunk := check.read(_CHUNK):
                _check_deadline(seal_deadline)
                physical_bytes += len(chunk)
                physical_digest.update(chunk)
        if physical_bytes != result["ciphertext_bytes"] or physical_digest.hexdigest() != (
            ciphertext_digest.hexdigest()
        ):
            raise TransportError("CIPHERTEXT_READBACK")
        os.rename(partial, output)
        result["completed"] = True
        result["ciphertext_sha256"] = ciphertext_digest.hexdigest()
    except TransportError as error:
        result["error"] = error.reason
    except subprocess.TimeoutExpired:
        result["error"] = "DEADLINE"
    except (OSError, ValueError):
        result["error"] = "SEAL_IO_ERROR"
    finally:
        selector.close()
        if process is not None:
            result["process_reaped"] = _terminate(process)
            result["openssl_exit"] = process.returncode
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    with contextlib.suppress(OSError):
                        stream.close()
        if producer is not None:
            producer.join(timeout=0.4)
        if not result["completed"] and partial.exists():
            partial.unlink()
    result["openssl_stderr_sha256"] = stderr_digest.hexdigest()
    receipt = json.dumps(result, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    if len(receipt) > int(limits["report_bytes"]):
        raise TransportError("REPORT_LIMIT")
    if plaintext_bytes + public_bytes + result["ciphertext_bytes"] + len(receipt) > int(
        limits["managed_bytes"]
    ):
        raise TransportError("MANAGED_LIMIT")
    with _new_file(receipt_path) as stream:
        if stream.write(receipt) != len(receipt):
            raise TransportError("SHORT_WRITE")
        os.fsync(stream.fileno())
    return result
