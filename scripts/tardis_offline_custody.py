"""Authenticated, bounded custody of the preregistered offline v2 inputs.

No operation runs on import. This module has no network or project-runtime imports.
The transfer key is distinct from the owner's original output-custody key.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import os
import re
import selectors
import signal
import stat
import subprocess
import threading
import time
import zlib
from pathlib import Path
from typing import Any, BinaryIO

_CHUNK = 65536
_MANIFEST = "offline-input-manifest.json"
_SOURCE_NAMES = {f"raw-{number:02d}.ndjson" for number in range(10)} | {"metadata.original.json"}


class CustodyError(Exception):
    """A fixed reason enum, with no input, key, path or child error payload."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise CustodyError("DEADLINE")
    return remaining


@contextlib.contextmanager
def _alarm(deadline: float):
    """Bound blocking local IO as well as explicit child-pipe polling."""
    remaining = _remaining(deadline)
    if threading.current_thread() is not threading.main_thread():
        raise CustodyError("MAIN_THREAD_REQUIRED")
    old_handler = signal.getsignal(signal.SIGALRM)
    old_delay, old_interval = signal.getitimer(signal.ITIMER_REAL)
    if old_interval:
        raise CustodyError("INTERVAL_TIMER_UNSUPPORTED")
    started = time.monotonic()

    def expired(_number: int, _frame: object) -> None:
        raise CustodyError("DEADLINE")

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, min(remaining, old_delay) if old_delay else remaining)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
        if old_delay:
            elapsed = time.monotonic() - started
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, old_delay - elapsed))


def _directory(path: Path) -> None:
    if not path.is_absolute() or not path.is_dir():
        raise CustodyError("UNSAFE_DIRECTORY")
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise CustodyError("SYMLINK")
    if path != path.resolve(strict=True):
        raise CustodyError("UNSAFE_DIRECTORY")


def _regular(path: Path) -> os.stat_result:
    _directory(path.parent)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise CustodyError("NONREGULAR_INPUT")
    return info


def _new_file(path: Path) -> BinaryIO:
    _directory(path.parent)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    return os.fdopen(descriptor, "wb", buffering=0)


def _open_read(path: Path) -> BinaryIO:
    info = _regular(path)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    current = os.fstat(descriptor)
    if (
        not stat.S_ISREG(current.st_mode)
        or current.st_nlink != 1
        or (
            info.st_dev,
            info.st_ino,
        )
        != (current.st_dev, current.st_ino)
    ):
        os.close(descriptor)
        raise CustodyError("INPUT_CHANGED")
    return os.fdopen(descriptor, "rb", buffering=0)


def _hash_file(
    path: Path,
    limit: int,
    deadline: float,
    *,
    expected_bytes: int | None = None,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    info = _regular(path)
    if info.st_size > limit:
        raise CustodyError("INPUT_LIMIT")
    digest = hashlib.sha256()
    count = 0
    with _open_read(path) as stream:
        while True:
            _remaining(deadline)
            chunk = stream.read(min(_CHUNK, limit - count + 1))
            if not chunk:
                break
            count += len(chunk)
            if count > limit:
                raise CustodyError("INPUT_LIMIT")
            digest.update(chunk)
        after = os.fstat(stream.fileno())
    if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
    ) or count != info.st_size:
        raise CustodyError("INPUT_CHANGED")
    hashed = digest.hexdigest()
    if expected_bytes is not None and count != expected_bytes:
        raise CustodyError("INPUT_SIZE")
    if expected_sha256 is not None and not hmac.compare_digest(hashed, expected_sha256):
        raise CustodyError("INPUT_HASH")
    return {"bytes": count, "sha256": hashed}


class _Accounting:
    def __init__(self, limits: dict[str, Any]) -> None:
        self.limit = int(limits["managed_bytes"])
        self.file_limit = int(limits["files"])
        self.files: dict[str, int] = {}
        self.peak = 0

    def reserve(self, path: Path, count: int) -> None:
        if count < 0:
            raise CustodyError("INVALID_LIMIT")
        key = str(path)
        prior = self.files.get(key, 0)
        total = sum(self.files.values()) - prior + count
        if total > self.limit or (key not in self.files and len(self.files) >= self.file_limit):
            raise CustodyError("MANAGED_LIMIT")
        self.files[key] = count
        self.peak = max(self.peak, total)

    def remove(self, path: Path) -> None:
        self.files.pop(str(path), None)


def _write(
    target: BinaryIO,
    path: Path,
    chunk: bytes,
    count: int,
    limit: int,
    accounting: _Accounting,
    deadline: float,
) -> int:
    _remaining(deadline)
    updated = count + len(chunk)
    if updated > limit:
        raise CustodyError("OUTPUT_LIMIT")
    accounting.reserve(path, updated)
    if target.write(chunk) != len(chunk):
        raise CustodyError("SHORT_WRITE")
    return updated


def _terminate(process: subprocess.Popen[bytes], seconds: int) -> bool:
    if process.poll() is not None:
        process.wait(timeout=max(0.001, seconds))
        return True
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=max(0.001, seconds / 2))
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        try:
            process.wait(timeout=max(0.001, seconds / 2))
        except subprocess.TimeoutExpired:
            return False
    return True


@contextlib.contextmanager
def _cleanup_timer():
    """Do not let the one-shot IO alarm interrupt bounded child reaping itself."""
    delay, interval = signal.getitimer(signal.ITIMER_REAL)
    started = time.monotonic()
    signal.setitimer(signal.ITIMER_REAL, 0)
    try:
        yield
    finally:
        if delay:
            elapsed = time.monotonic() - started
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, delay - elapsed), interval)


def _decrypt(
    cipher_path: Path,
    staging: Path,
    key_path: Path,
    limits: dict[str, Any],
    plaintext_limit: int,
    accounting: _Accounting,
    deadline: float,
    result: dict[str, Any],
) -> None:
    """Never interpret bytes until this has observed OpenSSL's final success."""
    process: subprocess.Popen[bytes] | None = None
    selector = selectors.DefaultSelector()
    error_digest = hashlib.sha256()
    count = 0
    try:
        with _open_read(cipher_path) as source, _new_file(staging) as target:
            accounting.reserve(staging, 0)
            _remaining(deadline)
            process = subprocess.Popen(
                [
                    "/usr/bin/openssl",
                    "cms",
                    "-decrypt",
                    "-binary",
                    "-inform",
                    "DER",
                    "-inkey",
                    str(key_path),
                    "-passin",
                    "pass:",
                ],
                stdin=source,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"},
                close_fds=True,
                start_new_session=True,
            )
            assert process.stdout is not None and process.stderr is not None
            for stream, label in ((process.stdout, "plain"), (process.stderr, "error")):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, label)
            while selector.get_map():
                for selected, _events in selector.select(min(0.1, _remaining(deadline))):
                    prior = result["openssl_stderr_bytes"] if selected.data == "error" else count
                    cap = (
                        int(limits["stdio_bytes"]) if selected.data == "error" else plaintext_limit
                    )
                    chunk = os.read(selected.fileobj.fileno(), min(_CHUNK, cap - prior + 1))
                    if not chunk:
                        selector.unregister(selected.fileobj)
                        continue
                    if selected.data == "error":
                        if prior + len(chunk) > cap:
                            raise CustodyError("STDERR_LIMIT")
                        result["openssl_stderr_bytes"] += len(chunk)
                        error_digest.update(chunk)
                    else:
                        count = _write(
                            target, staging, chunk, count, plaintext_limit, accounting, deadline
                        )
            result["openssl_exit"] = process.wait(timeout=_remaining(deadline))
            if result["openssl_exit"] != 0:
                raise CustodyError("CMS_AUTHENTICATION")
            os.fsync(target.fileno())
            result["authenticated"] = True
    finally:
        with _cleanup_timer():
            selector.close()
            result["openssl_stderr_sha256"] = error_digest.hexdigest()
            if process is not None:
                result["process_reaped"] = _terminate(process, int(limits["termination_seconds"]))
                result["openssl_exit"] = process.returncode
                for stream in (process.stdout, process.stderr):
                    if stream is not None:
                        with contextlib.suppress(OSError):
                            stream.close()
                if not result["process_reaped"]:
                    raise CustodyError("CHILD_NOT_REAPED")


def _inflate(
    compressed: Path,
    output: Path,
    expected: dict[str, Any],
    limits: dict[str, Any],
    accounting: _Accounting,
    deadline: float,
) -> None:
    decoder = zlib.decompressobj(31)
    count = 0
    cap = int(limits["input_tar_bytes"])
    with _open_read(compressed) as source, _new_file(output) as target:
        accounting.reserve(output, 0)
        while True:
            _remaining(deadline)
            chunk = source.read(_CHUNK)
            if not chunk:
                break
            if decoder.eof:
                raise CustodyError("GZIP_TRAILING")
            while chunk:
                _remaining(deadline)
                decoded = decoder.decompress(chunk, min(_CHUNK, cap - count + 1))
                count = _write(target, output, decoded, count, cap, accounting, deadline)
                if decoder.unused_data:
                    raise CustodyError("GZIP_TRAILING")
                chunk = decoder.unconsumed_tail
        if not decoder.eof:
            raise CustodyError("GZIP_INCOMPLETE")
        os.fsync(target.fileno())
    _hash_file(
        output,
        cap,
        deadline,
        expected_bytes=int(expected["tar_bytes"]),
        expected_sha256=expected["tar_sha256"],
    )


def _exact(stream: BinaryIO, count: int, deadline: float) -> bytes:
    _remaining(deadline)
    data = stream.read(count)
    if len(data) != count:
        raise CustodyError("TAR_TRUNCATED")
    return data


def _octal(field: bytes) -> int:
    stripped = field.strip(b"\0 ")
    if not stripped or re.fullmatch(b"[0-7]+", stripped) is None:
        raise CustodyError("TAR_NUMBER")
    return int(stripped, 8)


def _expected_members(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    expected: dict[str, dict[str, Any]] = {}
    for entry in config["input"]["files"]:
        name = entry["name"]
        if name not in _SOURCE_NAMES or name in expected:
            raise CustodyError("INPUT_CONTRACT")
        if type(entry["bytes"]) is not int or entry["bytes"] < 0:
            raise CustodyError("INPUT_CONTRACT")
        cap = int(
            config["limits"][
                "metadata_bytes" if name == "metadata.original.json" else "decoded_body_bytes"
            ]
        )
        if entry["bytes"] > cap:
            raise CustodyError("INPUT_CONTRACT")
        if re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) is None:
            raise CustodyError("INPUT_CONTRACT")
        expected[name] = entry
    if set(expected) != _SOURCE_NAMES:
        raise CustodyError("INPUT_CONTRACT")
    manifest_bytes = config["input"]["manifest_bytes"]
    if type(manifest_bytes) is not int or not 0 < manifest_bytes <= int(
        config["limits"]["input_manifest_bytes"]
    ):
        raise CustodyError("INPUT_CONTRACT")
    if re.fullmatch(r"[0-9a-f]{64}", config["input"]["manifest_sha256"]) is None:
        raise CustodyError("INPUT_CONTRACT")
    expected[_MANIFEST] = {
        "name": _MANIFEST,
        "bytes": manifest_bytes,
        "sha256": config["input"]["manifest_sha256"],
    }
    if len(expected) != int(config["limits"]["input_members"]):
        raise CustodyError("INPUT_CONTRACT")
    return expected


def _materialize_tar(
    archive: Path,
    root: Path,
    config: dict[str, Any],
    accounting: _Accounting,
    deadline: float,
    created: list[Path],
) -> list[dict[str, Any]]:
    expected = _expected_members(config)
    seen: set[str] = set()
    with _open_read(archive) as stream:
        while True:
            header = _exact(stream, 512, deadline)
            if header == bytes(512):
                if _exact(stream, 512, deadline) != bytes(512):
                    raise CustodyError("TAR_TERMINATOR")
                while tail := stream.read(_CHUNK):
                    _remaining(deadline)
                    if any(tail):
                        raise CustodyError("TAR_TRAILING")
                break
            if _octal(header[148:156]) != sum(header[:148] + b" " * 8 + header[156:]):
                raise CustodyError("TAR_CHECKSUM")
            if header[257:263] != b"ustar\0" or header[263:265] != b"00":
                raise CustodyError("TAR_FORMAT")
            if header[156:157] not in {b"0", b"\0"} or any(header[157:257]):
                raise CustodyError("TAR_TYPE")
            if any(header[345:500]):
                raise CustodyError("TAR_PREFIX")
            name_bytes, separator, padding = header[:100].partition(b"\0")
            if not separator or any(padding):
                raise CustodyError("TAR_NAME")
            try:
                name = name_bytes.decode("ascii")
            except UnicodeDecodeError:
                raise CustodyError("TAR_NAME") from None
            if name not in expected:
                raise CustodyError("TAR_MEMBER")
            if name in seen:
                raise CustodyError("TAR_DUPLICATE")
            seen.add(name)
            entry = expected[name]
            size = _octal(header[124:136])
            if size != entry["bytes"]:
                raise CustodyError("TAR_MEMBER_SIZE")
            output = root / name
            with _new_file(output) as target:
                created.append(output)
                accounting.reserve(output, 0)
                count = 0
                digest = hashlib.sha256()
                while count < size:
                    chunk = _exact(stream, min(_CHUNK, size - count), deadline)
                    count = _write(target, output, chunk, count, size, accounting, deadline)
                    digest.update(chunk)
                if not hmac.compare_digest(digest.hexdigest(), entry["sha256"]):
                    raise CustodyError("TAR_MEMBER_HASH")
                os.fsync(target.fileno())
            padding_length = (-size) % 512
            if any(_exact(stream, padding_length, deadline)):
                raise CustodyError("TAR_PADDING")
            output.chmod(0o400)
    if seen != set(expected):
        raise CustodyError("TAR_MEMBERS_MISSING")
    receipts = []
    for name in sorted(expected):
        entry = expected[name]
        result = _hash_file(
            root / name,
            entry["bytes"],
            deadline,
            expected_bytes=entry["bytes"],
            expected_sha256=entry["sha256"],
        )
        receipts.append({"name": name, **result})
    return receipts


def _receipt(schema: str) -> dict[str, Any]:
    return {
        "schema": schema,
        "completed": False,
        "error": None,
        "authenticated": False,
        "materialized_files": 0,
        "source_bytes": 0,
        "manifest_sha256": None,
        "input_sha256": None,
        "openssl_exit": None,
        "openssl_stderr_bytes": 0,
        "openssl_stderr_sha256": hashlib.sha256(b"").hexdigest(),
        "process_reaped": None,
        "key_removed": False,
        "staging_removed": False,
        "managed_peak_bytes": 0,
        "files": [],
    }


def _prepare(
    cipher: Path,
    key_root: Path,
    config: dict[str, Any],
    key_text: str,
    accounting: _Accounting,
    deadline: float,
    *,
    synthetic: bool,
) -> tuple[Path, Path, Path, dict[str, Any]]:
    _directory(key_root)
    if any(key_root.iterdir()):
        raise CustodyError("KEY_ROOT_NOT_EMPTY")
    if type(key_text) is not str or len(key_text) > int(config["limits"]["transfer_key_bytes"]):
        raise CustodyError("KEY_LIMIT")
    key_bytes = key_text.encode("ascii")
    if not key_bytes or len(key_bytes) > int(config["limits"]["transfer_key_bytes"]):
        raise CustodyError("KEY_LIMIT")
    hashed = _hash_file(
        cipher,
        int(config["limits"]["input_cipher_bytes"]),
        deadline,
        expected_bytes=None if synthetic else int(config["input"]["cipher_bytes"]),
        expected_sha256=(
            config["synthetic_cipher_sha256"] if synthetic else config["input"]["cipher_sha256"]
        ),
    )
    accounting.reserve(cipher, hashed["bytes"])
    key = key_root / "transfer.key.pem"
    compressed = key_root / "authenticated-input.gz.partial"
    archive = key_root / "authenticated-input.tar.partial"
    with _new_file(key) as target:
        _write(
            target,
            key,
            key_bytes,
            0,
            int(config["limits"]["transfer_key_bytes"]),
            accounting,
            deadline,
        )
        os.fsync(target.fileno())
    return key, compressed, archive, hashed


def _remove(paths: list[Path], accounting: _Accounting) -> bool:
    removed = True
    for path in reversed(paths):
        try:
            path.unlink(missing_ok=True)
            accounting.remove(path)
        except OSError:
            removed = False
    return removed


def authenticate_and_materialize(
    cipher_path: Path,
    private_root: Path,
    key_root: Path,
    config: dict[str, Any],
    key_text: str,
    deadline: float,
) -> dict[str, Any]:
    """Authenticate first, then materialize the exact eleven read-only originals.

    Roots must already exist, be disjoint and empty. The caller owns broader scratch
    accounting and rehashes the returned source inventory before/after its worker.
    """
    result = _receipt("tardis-offline-input-custody/v2")
    accounting = _Accounting(config["limits"])
    created: list[Path] = []
    key = key_root / "transfer.key.pem"
    compressed = key_root / "authenticated-input.gz.partial"
    archive = key_root / "authenticated-input.tar.partial"
    owned_key_root = False
    try:
        with _alarm(deadline):
            _directory(private_root)
            _directory(key_root)
            if private_root.is_relative_to(key_root) or key_root.is_relative_to(private_root):
                raise CustodyError("OVERLAPPING_ROOTS")
            if any(private_root.iterdir()):
                raise CustodyError("PRIVATE_ROOT_NOT_EMPTY")
            if any(key_root.iterdir()):
                raise CustodyError("KEY_ROOT_NOT_EMPTY")
            owned_key_root = True
            _expected_members(config)
            key, compressed, archive, hashed = _prepare(
                cipher_path, key_root, config, key_text, accounting, deadline, synthetic=False
            )
            result["input_sha256"] = hashed["sha256"]
            _decrypt(
                cipher_path,
                compressed,
                key,
                config["limits"],
                int(config["limits"]["input_gzip_bytes"]),
                accounting,
                deadline,
                result,
            )
            if not (
                result["authenticated"] and result["openssl_exit"] == 0 and result["process_reaped"]
            ):
                raise CustodyError("CMS_AUTHENTICATION")
            _hash_file(
                compressed,
                int(config["limits"]["input_gzip_bytes"]),
                deadline,
                expected_bytes=int(config["input"]["gzip_bytes"]),
                expected_sha256=config["input"]["gzip_sha256"],
            )
            if not _remove([key], accounting):
                raise CustodyError("KEY_CLEANUP")
            _inflate(compressed, archive, config["input"], config["limits"], accounting, deadline)
            result["files"] = _materialize_tar(
                archive, private_root, config, accounting, deadline, created
            )
            result["materialized_files"] = len(result["files"])
            result["source_bytes"] = sum(
                entry["bytes"] for entry in result["files"] if entry["name"] != _MANIFEST
            )
            result["manifest_sha256"] = config["input"]["manifest_sha256"]
            result["completed"] = True
    except CustodyError as error:
        result["error"] = error.reason
    except subprocess.TimeoutExpired:
        result["error"] = "DEADLINE"
    except zlib.error:
        result["error"] = "GZIP_INVALID"
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        result["error"] = "CUSTODY_IO_OR_CONTRACT"
    finally:
        if owned_key_root:
            result["key_removed"] = _remove([key], accounting)
            result["staging_removed"] = _remove([compressed, archive], accounting)
        if owned_key_root and not (result["key_removed"] and result["staging_removed"]):
            result["completed"] = False
            result["error"] = "CUSTODY_CLEANUP"
        if not result["completed"]:
            if not _remove(created, accounting):
                result["error"] = "MATERIALIZED_CLEANUP"
            result["files"] = []
            result["materialized_files"] = 0
            result["source_bytes"] = 0
        result["managed_peak_bytes"] = accounting.peak
    return result


def synthetic_transfer_probe(
    cipher_path: Path,
    key_root: Path,
    config: dict[str, Any],
    key_text: str,
    deadline: float,
) -> dict[str, Any]:
    """Decrypt only the pinned public synthetic constant; never materialize real inputs."""
    result = _receipt("tardis-offline-synthetic-transfer/v2")
    result["synthetic_match"] = False
    accounting = _Accounting(config["limits"])
    key = key_root / "transfer.key.pem"
    compressed = key_root / "authenticated-input.gz.partial"
    archive = key_root / "authenticated-input.tar.partial"
    owned_key_root = False
    try:
        with _alarm(deadline):
            _directory(key_root)
            if any(key_root.iterdir()):
                raise CustodyError("KEY_ROOT_NOT_EMPTY")
            owned_key_root = True
            expected = config["synthetic_plaintext"].encode("ascii")
            if not expected or len(expected) > int(config["limits"]["input_manifest_bytes"]):
                raise CustodyError("SYNTHETIC_CONTRACT")
            key, compressed, archive, hashed = _prepare(
                cipher_path, key_root, config, key_text, accounting, deadline, synthetic=True
            )
            result["input_sha256"] = hashed["sha256"]
            _decrypt(
                cipher_path,
                compressed,
                key,
                config["limits"],
                len(expected),
                accounting,
                deadline,
                result,
            )
            if not (
                result["authenticated"] and result["openssl_exit"] == 0 and result["process_reaped"]
            ):
                raise CustodyError("CMS_AUTHENTICATION")
            with _open_read(compressed) as source:
                actual = source.read(len(expected) + 1)
            if not hmac.compare_digest(actual, expected):
                raise CustodyError("SYNTHETIC_MISMATCH")
            result["synthetic_match"] = True
            result["completed"] = True
    except CustodyError as error:
        result["error"] = error.reason
    except subprocess.TimeoutExpired:
        result["error"] = "DEADLINE"
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        result["error"] = "CUSTODY_IO_OR_CONTRACT"
    finally:
        if owned_key_root:
            result["key_removed"] = _remove([key], accounting)
            result["staging_removed"] = _remove([compressed, archive], accounting)
            if not (result["key_removed"] and result["staging_removed"]):
                result["completed"] = False
                result["error"] = "CUSTODY_CLEANUP"
        result["managed_peak_bytes"] = accounting.peak
    return result
