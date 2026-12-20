"""Synthetic-only transport controls: no network, native engine or model calls."""

import gzip
import hashlib
import importlib.util
import io
import json
import os
import signal
import tarfile
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "tardis_transport_controls", ROOT / "scripts/tardis_private_transport.py"
)
transport = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(transport)
METADATA = "https://api.tardis.dev/v1/instruments/bitmex/XBT_USDT"


def raw_url(offset=0, **changes):
    query = {
        "from": "2026-07-01T00:00:00Z",
        "offset": str(offset),
        "sliceSize": "1",
        "filters": json.dumps(transport._FILTERS),
    }
    query.update(changes)
    return "https://api.tardis.dev/v1/data-feeds/bitmex?" + urllib.parse.urlencode(query)


class Response(io.BytesIO):
    def __init__(self, data, encoding="gzip", length=None):
        super().__init__(data)
        self.status = 200
        self.headers = Message()
        if encoding is not None:
            self.headers["Content-Encoding"] = encoding
        if length is not None:
            self.headers["Content-Length"] = str(length)


class RetainedBytes(io.BytesIO):
    def close(self):
        self.was_closed = True


class FakeProcess:
    def __init__(self, cipher=b"synthetic-cipher", stderr=b"", code=0):
        self.stdin = RetainedBytes()
        self.stdout = self.pipe(cipher)
        self.stderr = self.pipe(stderr)
        self.returncode = code
        self.pid = 12345

    @staticmethod
    def pipe(content):
        reader, writer = os.pipe()
        os.write(writer, content)
        os.close(writer)
        return os.fdopen(reader, "rb")

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode


class TransportControls(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.deadline = time.monotonic() + 20

    def fetch(self, response, *, url=None, limit=100, encoding="gzip"):
        opener = Mock()
        opener.open.return_value = response
        with patch.object(transport.urllib.request, "build_opener", return_value=opener) as build:
            result = transport.fetch_bounded(
                url or raw_url(), self.root / "body.bin", limit, self.deadline, 10, encoding
            )
        return result, opener, build

    def test_complete_body_hash_exact_cap_and_credential_free_request(self):
        result, opener, build = self.fetch(Response(b"12345"), limit=5)
        self.assertTrue(result["completed"])
        self.assertEqual(result["bytes"], 5)
        self.assertEqual(result["observed_bytes"], 5)
        self.assertEqual(result["sha256"], hashlib.sha256(b"12345").hexdigest())
        self.assertEqual((self.root / "body.bin").read_bytes(), b"12345")
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.get_header("Accept-encoding"), "gzip")
        self.assertFalse(request.has_header("Authorization"))
        self.assertEqual(build.call_args.args[0].proxies, {})
        self.assertIsInstance(build.call_args.args[2], transport._NoRedirect)
        self.assertEqual(opener.open.call_count, 1)

    def test_limit_plus_one_preserves_prefix_and_never_completes(self):
        result, _, _ = self.fetch(Response(b"123456"), limit=5)
        self.assertFalse(result["completed"])
        self.assertEqual(result["error"], "BODY_LIMIT")
        self.assertEqual(result["observed_bytes"], 6)
        self.assertEqual(result["bytes"], 5)
        self.assertEqual((self.root / "body.bin").read_bytes(), b"12345")
        self.assertEqual(result["sha256"], hashlib.sha256(b"12345").hexdigest())

    def test_metadata_without_encoding_header_is_identity(self):
        result, _, _ = self.fetch(Response(b"{}", encoding=None), url=METADATA, encoding="identity")
        self.assertTrue(result["completed"])
        self.assertEqual(result["content_encoding"], "identity")

    def test_raw_identity_is_refused_without_reading_body(self):
        result, _, _ = self.fetch(Response(b"licensed-private", encoding=None))
        self.assertEqual(result["error"], "CONTENT_ENCODING")
        self.assertEqual(result["bytes"], 0)

    def test_advertised_length_eof_is_not_complete(self):
        result, _, _ = self.fetch(Response(b"abc", length=4))
        self.assertEqual(result["error"], "HTTP_INCOMPLETE")
        self.assertFalse(result["completed"])
        self.assertEqual((self.root / "body.bin").read_bytes(), b"abc")

    def test_timeout_after_prefix_has_no_retry_or_body_leak(self):
        response = Response(b"")
        response.read1 = Mock(side_effect=[b"abc", TimeoutError("private-text")])
        result, opener, _ = self.fetch(response)
        self.assertEqual(result["error"], "NETWORK_OR_TIMEOUT")
        self.assertFalse(result["completed"])
        self.assertEqual((self.root / "body.bin").read_bytes(), b"abc")
        self.assertNotIn("private-text", json.dumps(result))
        self.assertEqual(opener.open.call_count, 1)

    def test_http_redirect_and_error_never_read_error_body(self):
        for index, code in enumerate((301, 302, 307, 403, 500)):
            body = Mock()
            error = urllib.error.HTTPError(raw_url(), code, "private-value", Message(), body)
            opener = Mock()
            opener.open.side_effect = error
            with patch.object(transport.urllib.request, "build_opener", return_value=opener):
                result = transport.fetch_bounded(
                    raw_url(), self.root / f"error-{index}", 100, self.deadline, 10
                )
            self.assertEqual(result["status"], code)
            self.assertEqual(result["bytes"], 0)
            self.assertFalse(result["completed"])
            self.assertEqual(result["error"], "REDIRECT" if code < 400 else "HTTP_STATUS")
            body.read.assert_not_called()
            self.assertEqual(opener.open.call_count, 1)
            self.assertNotIn("private-value", json.dumps(result))

    def test_url_allowlist_all_offsets_and_forbidden_variants(self):
        for offset in range(10):
            transport._validate_url(raw_url(offset))
        forbidden = [
            " " + raw_url(),
            "\t" + raw_url(),
            "\n" + raw_url(),
            "\x00" + raw_url(),
            raw_url().replace("api.tardis.dev", "api.tar\ndis.dev"),
            METADATA + "\x7f",
            raw_url().replace("https:", "http:"),
            raw_url().replace("api.tardis.dev", "api.tardis.dev.evil"),
            raw_url().replace("api.tardis.dev", "user:password@api.tardis.dev"),
            raw_url().replace("api.tardis.dev", "api.tardis.dev:443"),
            raw_url(10),
            raw_url(-1),
            raw_url("00"),
            raw_url(sliceSize="10"),
            raw_url(**{"from": "2026-07-02T00:00:00Z"}),
            raw_url(filters='[{"channel":"orderBookL2_25","symbols":["XBT_USDT"]}]'),
            raw_url(filters=json.dumps([{"channel": "trade", "symbols": ["XBTUSDT"]}])),
            raw_url() + "&offset=0",
            raw_url() + "&key=no",
            raw_url() + "#fragment",
            METADATA + "?key=no",
            METADATA.replace("XBT_USDT", "XBTUSDT"),
        ]
        with patch.object(transport.urllib.request, "build_opener") as opener:
            for index, url in enumerate(forbidden):
                with self.subTest(url=url), self.assertRaises(transport.TransportError):
                    transport.fetch_bounded(
                        url, self.root / f"forbidden-{index}", 100, self.deadline, 10
                    )
            opener.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_expired_deadline_does_not_open_network(self):
        with patch.object(transport.urllib.request, "build_opener") as opener:
            result = transport.fetch_bounded(
                raw_url(), self.root / "expired", 10, time.monotonic() - 1, 10
            )
        self.assertEqual(result["error"], "DEADLINE")
        opener.assert_not_called()

    def test_alarm_restores_remaining_shared_timer_not_original_duration(self):
        sentinel = Mock()
        with (
            patch.object(transport.signal, "getsignal", return_value=sentinel),
            patch.object(transport.signal, "getitimer", return_value=(100, 0)),
            patch.object(transport.signal, "signal") as handler,
            patch.object(transport.signal, "setitimer") as timer,
            patch.object(transport.time, "monotonic", side_effect=[100, 100, 103]),
            transport._alarm(110),
        ):
            pass
        self.assertEqual(timer.call_args_list[0].args, (signal.ITIMER_REAL, 10))
        self.assertEqual(timer.call_args_list[-1].args, (signal.ITIMER_REAL, 97))
        self.assertEqual(handler.call_args_list[-1].args, (signal.SIGALRM, sentinel))

    def decode(self, compressed, limit=100):
        source = self.root / "input.gz"
        source.write_bytes(compressed)
        target = self.root / "decoded"
        count = transport.decode_gzip(source, target, limit, self.deadline)
        return count, target.read_bytes()

    def test_gzip_concatenated_members_including_empty_member(self):
        compressed = gzip.compress(b"one") + gzip.compress(b"") + gzip.compress(b"two")
        with patch.object(transport, "_CHUNK", 7):
            count, body = self.decode(compressed)
        self.assertEqual((count, body), (6, b"onetwo"))

    def test_gzip_empty_valid_member_is_distinct_from_empty_response(self):
        self.assertEqual(self.decode(gzip.compress(b"")), (0, b""))

    def test_gzip_truncated_bad_crc_trailing_bytes_and_empty_are_rejected(self):
        good = gzip.compress(b"abc")
        cases = [good[:-1], good[:-8], good + b"trailing", b"", good[:-8] + b"12345678"]
        for index, data in enumerate(cases):
            source = self.root / f"bad-{index}.gz"
            target = self.root / f"bad-{index}.decoded"
            source.write_bytes(data)
            with self.subTest(index=index), self.assertRaises(transport.TransportError):
                transport.decode_gzip(source, target, 100, self.deadline)
            self.assertLessEqual(target.stat().st_size, 100)

    def test_gzip_limit_preserves_prefix_across_members(self):
        source = self.root / "input.gz"
        source.write_bytes(gzip.compress(b"abc") + gzip.compress(b"def"))
        target = self.root / "decoded"
        with self.assertRaises(transport.TransportError) as error:
            transport.decode_gzip(source, target, 5, self.deadline)
        self.assertEqual(error.exception.reason, "DECODED_LIMIT")
        self.assertEqual(target.read_bytes(), b"abcde")

    def test_symlink_and_fifo_sources_are_rejected_before_open(self):
        real = self.root / "real.gz"
        real.write_bytes(gzip.compress(b"abc"))
        link = self.root / "link.gz"
        link.symlink_to(real)
        fifo = self.root / "fifo.gz"
        os.mkfifo(fifo)
        for index, source in enumerate((link, fifo)):
            with self.assertRaises(transport.TransportError):
                transport.decode_gzip(source, self.root / f"out-{index}", 100, self.deadline)

    def seal_roots(self):
        private = self.root / "private"
        public = self.root / "public"
        private.mkdir()
        public.mkdir()
        (private / "original.bin").write_bytes(b"synthetic-private-original")
        certificate = self.root / "recipient.cert.pem"
        certificate.write_bytes(b"synthetic-certificate-for-mocked-openssl")
        limits = {
            "seal_seconds": 5,
            "files": 20,
            "plaintext_bytes": 4096,
            "managed_bytes": 16384,
            "report_bytes": 4096,
            "stdio_bytes": 100,
            "ciphertext_bytes": 4096,
        }
        return private, public, certificate, limits

    def test_mocked_seal_stream_contains_inventory_and_only_ciphertext_is_public(self):
        private, public, certificate, limits = self.seal_roots()
        process = FakeProcess(stderr=b"private-openssl-diagnostic")
        with patch.object(transport.subprocess, "Popen", return_value=process) as start:
            result = transport.seal_evidence(private, public, certificate, limits, self.deadline)
        self.assertTrue(result["completed"])
        self.assertTrue(result["process_reaped"])
        self.assertEqual({file.name for file in public.iterdir()}, {"evidence.cms", "seal.json"})
        self.assertNotIn("private-openssl-diagnostic", (public / "seal.json").read_text())
        self.assertEqual(result["ciphertext_bytes"], len(b"synthetic-cipher"))
        self.assertEqual(
            result["ciphertext_sha256"], hashlib.sha256(b"synthetic-cipher").hexdigest()
        )
        command = start.call_args.args[0]
        self.assertIn("-aes-256-gcm", command)
        self.assertIn("rsa_padding_mode:oaep", command)
        self.assertIn("rsa_oaep_md:sha256", command)
        self.assertIn("rsa_mgf1_md:sha256", command)
        self.assertNotIn("-inkey", command)
        self.assertEqual(
            start.call_args.kwargs["env"], {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"}
        )
        with tarfile.open(fileobj=io.BytesIO(process.stdin.getvalue()), mode="r:") as archive:
            self.assertEqual(archive.getnames(), ["original.bin", "inventory.json"])
            inventory = json.load(archive.extractfile("inventory.json"))
            self.assertEqual(
                inventory["files"][0]["sha256"],
                hashlib.sha256(b"synthetic-private-original").hexdigest(),
            )

    def test_failed_openssl_never_commits_ciphertext_or_leaks_stderr(self):
        private, public, certificate, limits = self.seal_roots()
        process = FakeProcess(stderr=b"secret-diagnostic", code=1)
        with patch.object(transport.subprocess, "Popen", return_value=process):
            result = transport.seal_evidence(private, public, certificate, limits, self.deadline)
        self.assertFalse(result["completed"])
        self.assertEqual(result["error"], "OPENSSL_FAILED")
        self.assertEqual({file.name for file in public.iterdir()}, {"seal.json"})
        self.assertNotIn("secret-diagnostic", (public / "seal.json").read_text())

    def test_ciphertext_over_cap_is_not_committed(self):
        private, public, certificate, limits = self.seal_roots()
        limits["ciphertext_bytes"] = 3
        with patch.object(transport.subprocess, "Popen", return_value=FakeProcess()):
            result = transport.seal_evidence(private, public, certificate, limits, self.deadline)
        self.assertEqual(result["error"], "CIPHERTEXT_LIMIT")
        self.assertFalse((public / "evidence.cms").exists())
        self.assertFalse((public / "evidence.cms.partial").exists())

    def test_seal_rejects_limits_links_unsafe_names_and_existing_outputs_before_process(self):
        private, public, certificate, limits = self.seal_roots()
        with patch.object(transport.subprocess, "Popen") as start:
            for key, value in (("files", 2), ("plaintext_bytes", 1), ("managed_bytes", 1)):
                limited = {**limits, key: value}
                with self.subTest(limit=key), self.assertRaises(transport.TransportError):
                    transport.seal_evidence(private, public, certificate, limited, self.deadline)
            link = private / "symlink"
            link.symlink_to(certificate)
            with self.assertRaises(transport.TransportError):
                transport.seal_evidence(private, public, certificate, limits, self.deadline)
            link.unlink()
            (public / "evidence.cms").write_bytes(b"already-committed")
            with self.assertRaises(transport.TransportError) as error:
                transport.seal_evidence(private, public, certificate, limits, self.deadline)
            self.assertEqual(error.exception.reason, "OUTPUT_EXISTS")
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
