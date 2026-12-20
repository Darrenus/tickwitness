"""Synthetic custody failures; no actual sealed inputs, network or model calls."""

import copy
import gzip
import hashlib
import importlib.util
import io
import json
import os
import socket
import stat
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "tardis_offline_custody_controls", ROOT / "scripts/tardis_offline_custody.py"
)
custody = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(custody)
KEY = "TEST_ONLY_DUMMY_TRANSFER_KEY\n"
CIPHER = b"synthetic-only-cms-envelope"


def digest(body):
    return hashlib.sha256(body).hexdigest()


def make_tar(members):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, body, kind in members:
            info = tarfile.TarInfo(name)
            info.type = kind
            info.size = len(body)
            if kind == tarfile.SYMTYPE:
                info.linkname = "../never-follow"
            archive.addfile(info, io.BytesIO(body))
    return output.getvalue()


class FakeProcess:
    def __init__(self, plaintext, *, stderr=b"", code=0):
        self.stdout = self.pipe(plaintext)
        self.stderr = self.pipe(stderr)
        self.returncode = code
        self.pid = 12345

    @staticmethod
    def pipe(content):
        reader, writer = os.pipe()
        try:
            if content:
                os.write(writer, content)
        finally:
            os.close(writer)
        return os.fdopen(reader, "rb", buffering=0)

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


class OfflineCustodyControls(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.private = self.root / "custody"
        self.keys = self.root / "keys"
        self.private.mkdir(mode=0o700)
        self.keys.mkdir(mode=0o700)
        self.cipher = self.root / "input.cms"
        self.cipher.write_bytes(CIPHER)
        self.deadline = time.monotonic() + 20
        self.source = {
            **{
                f"raw-{number:02d}.ndjson": f"synthetic-{number}\n".encode() for number in range(10)
            },
            "metadata.original.json": b'{"synthetic":true}\n',
        }
        self.manifest = b'{"schema":"synthetic-custody-only"}\n'
        self.members = [(name, body, tarfile.REGTYPE) for name, body in self.source.items()] + [
            (custody._MANIFEST, self.manifest, tarfile.REGTYPE)
        ]
        self.tar = make_tar(self.members)
        self.gz = gzip.compress(self.tar, mtime=0)
        self.config = {
            "input": {
                "cipher_bytes": len(CIPHER),
                "cipher_sha256": digest(CIPHER),
                "gzip_bytes": len(self.gz),
                "gzip_sha256": digest(self.gz),
                "tar_bytes": len(self.tar),
                "tar_sha256": digest(self.tar),
                "manifest_bytes": len(self.manifest),
                "manifest_sha256": digest(self.manifest),
                "files": [
                    {"name": name, "bytes": len(body), "sha256": digest(body)}
                    for name, body in self.source.items()
                ],
            },
            "synthetic_cipher_sha256": digest(CIPHER),
            "synthetic_plaintext": "TickWitness offline transfer probe v2\n",
            "limits": {
                "managed_bytes": 192 * 1024 * 1024,
                "files": 64,
                "input_cipher_bytes": 2 * 1024 * 1024,
                "input_gzip_bytes": 2 * 1024 * 1024,
                "input_tar_bytes": 8 * 1024 * 1024,
                "input_manifest_bytes": 32768,
                "input_members": 12,
                "transfer_key_bytes": 32768,
                "stdio_bytes": 65536,
                "termination_seconds": 2,
                "decoded_body_bytes": 8 * 1024 * 1024,
                "metadata_bytes": 65536,
            },
        }

    def run_custody(self, plaintext=None, *, code=0, stderr=b""):
        process = FakeProcess(self.gz if plaintext is None else plaintext, code=code, stderr=stderr)
        with (
            patch.object(custody.subprocess, "Popen", return_value=process) as popen,
            patch.object(
                socket, "create_connection", side_effect=AssertionError("network forbidden")
            ),
        ):
            try:
                result = custody.authenticate_and_materialize(
                    self.cipher, self.private, self.keys, self.config, KEY, self.deadline
                )
                if popen.called:
                    self.assertTrue(process.stdout.closed)
                    self.assertTrue(process.stderr.closed)
            finally:
                process.stdout.close()
                process.stderr.close()
        return result, popen

    def set_archive(self, archive, compressed=None):
        self.tar = archive
        self.gz = gzip.compress(archive, mtime=0) if compressed is None else compressed
        self.config["input"].update(
            tar_bytes=len(self.tar),
            tar_sha256=digest(self.tar),
            gzip_bytes=len(self.gz),
            gzip_sha256=digest(self.gz),
        )

    def assert_clean_failure(self, result, reason):
        self.assertFalse(result["completed"])
        self.assertEqual(result["error"], reason)
        self.assertEqual(list(self.private.iterdir()), [])
        self.assertEqual(list(self.keys.iterdir()), [])
        self.assertTrue(result["key_removed"])
        self.assertTrue(result["staging_removed"])
        self.assertEqual(result["materialized_files"], 0)
        self.assertNotIn(KEY.strip(), json.dumps(result))

    def test_success_exact_sources_readonly_and_key_outside_custody(self):
        result, popen = self.run_custody()
        self.assertTrue(result["completed"], result)
        self.assertTrue(result["authenticated"])
        self.assertTrue(result["process_reaped"])
        self.assertEqual(result["openssl_exit"], 0)
        self.assertEqual(result["materialized_files"], 12)
        self.assertEqual(result["source_bytes"], sum(map(len, self.source.values())))
        self.assertEqual(result["manifest_sha256"], digest(self.manifest))
        for name, body in {**self.source, custody._MANIFEST: self.manifest}.items():
            self.assertEqual((self.private / name).read_bytes(), body)
            self.assertEqual(stat.S_IMODE((self.private / name).stat().st_mode), 0o400)
        command = popen.call_args.args[0]
        self.assertEqual(command[command.index("-inkey") + 1], str(self.keys / "transfer.key.pem"))
        self.assertNotIn(KEY, repr(popen.call_args))
        self.assertEqual(set(popen.call_args.kwargs["env"]), {"PATH", "LANG", "LC_ALL"})
        self.assertTrue(popen.call_args.kwargs["close_fds"])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertEqual(list(self.keys.iterdir()), [])
        self.assertTrue(result["key_removed"])
        self.assertTrue(result["staging_removed"])

    def test_authentication_failure_never_inflates_or_materializes(self):
        with patch.object(custody, "_inflate") as inflate:
            result, _ = self.run_custody(code=1, stderr=b"private authentication message")
        self.assert_clean_failure(result, "CMS_AUTHENTICATION")
        self.assertFalse(result["authenticated"])
        inflate.assert_not_called()
        self.assertNotIn("private authentication", json.dumps(result))

    def test_zero_exit_without_observed_authentication_is_not_accepted(self):
        with patch.object(custody, "_decrypt"):
            result = custody.authenticate_and_materialize(
                self.cipher, self.private, self.keys, self.config, KEY, self.deadline
            )
        self.assert_clean_failure(result, "CMS_AUTHENTICATION")

    def test_authenticated_wrong_gzip_hash_never_parses_archive(self):
        self.config["input"]["gzip_sha256"] = "0" * 64
        with patch.object(custody, "_inflate") as inflate:
            result, _ = self.run_custody()
        self.assert_clean_failure(result, "INPUT_HASH")
        self.assertTrue(result["authenticated"])
        inflate.assert_not_called()

    def test_wrong_cipher_hash_never_starts_child(self):
        self.config["input"]["cipher_sha256"] = "0" * 64
        result, popen = self.run_custody()
        self.assert_clean_failure(result, "INPUT_HASH")
        popen.assert_not_called()

    def test_input_cipher_limit_never_starts_child(self):
        self.config["limits"]["input_cipher_bytes"] = len(CIPHER) - 1
        result, popen = self.run_custody()
        self.assert_clean_failure(result, "INPUT_LIMIT")
        popen.assert_not_called()

    def test_wrong_cipher_size_never_starts_child(self):
        self.config["input"]["cipher_bytes"] += 1
        result, popen = self.run_custody()
        self.assert_clean_failure(result, "INPUT_SIZE")
        popen.assert_not_called()

    def test_symlink_cipher_is_not_followed(self):
        self.cipher.unlink()
        actual = self.root / "actual"
        actual.write_bytes(CIPHER)
        self.cipher.symlink_to(actual)
        result, popen = self.run_custody()
        self.assert_clean_failure(result, "NONREGULAR_INPUT")
        popen.assert_not_called()

    def test_hardlink_cipher_is_refused(self):
        os.link(self.cipher, self.root / "other-link")
        result, popen = self.run_custody()
        self.assert_clean_failure(result, "NONREGULAR_INPUT")
        popen.assert_not_called()

    def test_private_root_existing_file_is_preserved(self):
        prior = self.private / "prior"
        prior.write_bytes(b"keep")
        result, popen = self.run_custody()
        self.assertEqual(result["error"], "PRIVATE_ROOT_NOT_EMPTY")
        self.assertEqual(prior.read_bytes(), b"keep")
        popen.assert_not_called()

    def test_key_root_existing_file_is_preserved(self):
        prior = self.keys / "transfer.key.pem"
        prior.write_bytes(b"existing-owner-material")
        result, popen = self.run_custody()
        self.assertEqual(result["error"], "KEY_ROOT_NOT_EMPTY")
        self.assertEqual(prior.read_bytes(), b"existing-owner-material")
        popen.assert_not_called()

    def test_overlapping_roots_refuse_before_any_key(self):
        result = custody.authenticate_and_materialize(
            self.cipher, self.private, self.private, self.config, KEY, self.deadline
        )
        self.assertEqual(result["error"], "OVERLAPPING_ROOTS")
        self.assertEqual(list(self.private.iterdir()), [])

    def test_key_limit_and_non_ascii_are_safe(self):
        for key, reason in (
            ("k" * 32769, "KEY_LIMIT"),
            ("private-\N{SNOWMAN}", "CUSTODY_IO_OR_CONTRACT"),
        ):
            with self.subTest(reason=reason), patch.object(custody.subprocess, "Popen") as popen:
                result = custody.authenticate_and_materialize(
                    self.cipher, self.private, self.keys, self.config, key, self.deadline
                )
                self.assert_clean_failure(result, reason)
                popen.assert_not_called()

    def test_stdout_limit_cleans_unauthenticated_staging(self):
        self.config["limits"]["input_gzip_bytes"] = len(self.gz) - 1
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "OUTPUT_LIMIT")
        self.assertFalse(result["authenticated"])

    def test_stderr_limit_is_bounded_and_never_returns_payload(self):
        self.config["limits"]["stdio_bytes"] = 4
        result, _ = self.run_custody(stderr=b"private error")
        self.assert_clean_failure(result, "STDERR_LIMIT")
        self.assertNotIn("private error", json.dumps(result))

    def test_tar_decoded_limit_stops_before_materialization(self):
        self.config["limits"]["input_tar_bytes"] = 100
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "OUTPUT_LIMIT")

    def test_gzip_truncation_and_crc_failure_are_safe(self):
        original = self.gz
        for body, allowed in (
            (original[:-4], {"GZIP_INCOMPLETE", "GZIP_INVALID"}),
            (original[:-8] + b"broken!!", {"GZIP_INVALID"}),
        ):
            with self.subTest(allowed=allowed):
                self.set_archive(self.tar, body)
                result, _ = self.run_custody()
                self.assertIn(result["error"], allowed)
                self.assertFalse(result["completed"])
                self.assertEqual(list(self.private.iterdir()), [])
                self.assertEqual(list(self.keys.iterdir()), [])

    def test_gzip_extra_member_is_rejected_even_with_matching_gzip_pin(self):
        self.set_archive(self.tar, self.gz + gzip.compress(b"", mtime=0))
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "GZIP_TRAILING")

    def test_tar_digest_is_checked_before_any_member_is_created(self):
        self.config["input"]["tar_sha256"] = "0" * 64
        with patch.object(custody, "_materialize_tar") as materialize:
            result, _ = self.run_custody()
        self.assert_clean_failure(result, "INPUT_HASH")
        materialize.assert_not_called()

    def test_duplicate_member_removes_prior_materialized_files(self):
        self.set_archive(make_tar([*self.members, self.members[0]]))
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_DUPLICATE")

    def test_missing_member_removes_prior_materialized_files(self):
        self.set_archive(make_tar(self.members[:-1]))
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_MEMBERS_MISSING")

    def test_unlisted_and_traversal_members_are_refused(self):
        for name in ("unexpected", "../escape", "/absolute", "folder/child"):
            with self.subTest(name=name):
                self.set_archive(make_tar([(name, b"private", tarfile.REGTYPE)]))
                result, _ = self.run_custody()
                self.assert_clean_failure(result, "TAR_MEMBER")
        self.assertFalse((self.root / "escape").exists())

    def test_tar_symlink_and_pax_are_not_followed_or_interpreted(self):
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.XHDTYPE, tarfile.DIRTYPE):
            with self.subTest(kind=kind):
                self.set_archive(make_tar([("raw-00.ndjson", b"", kind)]))
                result, _ = self.run_custody()
                self.assert_clean_failure(result, "TAR_TYPE")

    def test_tar_checksum_and_trailing_bytes_are_rejected(self):
        corrupted = bytearray(self.tar)
        corrupted[100] ^= 1
        self.set_archive(bytes(corrupted))
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_CHECKSUM")
        extra = bytearray(make_tar(self.members))
        extra[-1] = 1
        self.set_archive(bytes(extra))
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_TRAILING")

    def test_tar_requires_two_complete_end_blocks(self):
        data_end = sum(512 + ((len(body) + 511) // 512) * 512 for _, body, _ in self.members)
        self.set_archive(self.tar[: data_end + 512])
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_TRUNCATED")

    def test_member_size_hash_and_manifest_hash_are_exact(self):
        self.config["input"]["files"][0]["bytes"] += 1
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_MEMBER_SIZE")
        self.config["input"]["files"][0]["bytes"] -= 1
        self.config["input"]["files"][0]["sha256"] = "0" * 64
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_MEMBER_HASH")
        self.config["input"]["files"][0]["sha256"] = digest(self.source["raw-00.ndjson"])
        self.config["input"]["manifest_sha256"] = "0" * 64
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "TAR_MEMBER_HASH")

    def test_contract_rejects_missing_duplicate_and_oversized_sources(self):
        baseline = copy.deepcopy(self.config)
        cases = []
        missing = copy.deepcopy(baseline)
        missing["input"]["files"].pop()
        cases.append(missing)
        duplicate = copy.deepcopy(baseline)
        duplicate["input"]["files"].append(duplicate["input"]["files"][0])
        cases.append(duplicate)
        oversized = copy.deepcopy(baseline)
        oversized["input"]["files"][0]["bytes"] = 8 * 1024 * 1024 + 1
        cases.append(oversized)
        for config in cases:
            with self.subTest(config=config["input"]["files"][0]["bytes"]):
                self.config = config
                result, popen = self.run_custody()
                self.assert_clean_failure(result, "INPUT_CONTRACT")
                popen.assert_not_called()

    def test_managed_and_file_limits_apply_before_write(self):
        self.config["limits"]["managed_bytes"] = len(CIPHER) + len(KEY) - 1
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "MANAGED_LIMIT")
        self.config["limits"]["managed_bytes"] = 192 * 1024 * 1024
        self.config["limits"]["files"] = 1
        result, _ = self.run_custody()
        self.assert_clean_failure(result, "MANAGED_LIMIT")

    def test_short_write_refuses_instead_of_counting_intended_bytes(self):
        target = Mock()
        target.write.return_value = 1
        accounting = custody._Accounting(self.config["limits"])
        with self.assertRaises(custody.CustodyError) as raised:
            custody._write(target, self.root / "new", b"two", 0, 10, accounting, self.deadline)
        self.assertEqual(raised.exception.reason, "SHORT_WRITE")

    def test_expired_admission_has_no_child_or_key(self):
        with patch.object(custody.subprocess, "Popen") as popen:
            result = custody.authenticate_and_materialize(
                self.cipher, self.private, self.keys, self.config, KEY, time.monotonic() - 1
            )
        self.assertEqual(result["error"], "DEADLINE")
        self.assertEqual(list(self.keys.iterdir()), [])
        popen.assert_not_called()

    def test_cms_deadline_reaps_child_and_removes_key_and_staging(self):
        process = FakeProcess(b"")
        process.returncode = None
        selector = Mock()
        selector.get_map.return_value = {1: True}
        selector.select.side_effect = custody.CustodyError("DEADLINE")
        with (
            patch.object(custody.subprocess, "Popen", return_value=process),
            patch.object(custody.selectors, "DefaultSelector", return_value=selector),
            patch.object(custody.os, "killpg") as kill,
        ):
            result = custody.authenticate_and_materialize(
                self.cipher, self.private, self.keys, self.config, KEY, self.deadline
            )
        self.assert_clean_failure(result, "DEADLINE")
        self.assertTrue(result["process_reaped"])
        kill.assert_called_once()

    def test_key_cleanup_failure_prevents_conversion_and_is_reported(self):
        original_unlink = Path.unlink

        def blocked(path, *args, **kwargs):
            if path == self.keys / "transfer.key.pem":
                raise OSError("private error payload")
            return original_unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", blocked), patch.object(custody, "_inflate") as inflate:
            result, _ = self.run_custody()
        self.assertFalse(result["completed"])
        self.assertEqual(result["error"], "CUSTODY_CLEANUP")
        self.assertFalse(result["key_removed"])
        self.assertEqual(list(self.private.iterdir()), [])
        self.assertNotIn("private error payload", json.dumps(result))
        inflate.assert_not_called()

    def test_probe_compares_only_fixed_constant_and_cleans_files(self):
        expected = self.config["synthetic_plaintext"].encode()
        process = FakeProcess(expected)
        with patch.object(custody.subprocess, "Popen", return_value=process):
            result = custody.synthetic_transfer_probe(
                self.cipher, self.keys, self.config, KEY, self.deadline
            )
        self.assertTrue(result["completed"], result)
        self.assertTrue(result["synthetic_match"])
        self.assertEqual(result["materialized_files"], 0)
        self.assertEqual(list(self.private.iterdir()), [])
        self.assertEqual(list(self.keys.iterdir()), [])

    def test_probe_wrong_constant_and_tag_failure_cannot_pass(self):
        for body, code, reason in (
            (b"wrong", 0, "SYNTHETIC_MISMATCH"),
            (self.config["synthetic_plaintext"].encode(), 1, "CMS_AUTHENTICATION"),
        ):
            with self.subTest(reason=reason):
                process = FakeProcess(body, code=code)
                with patch.object(custody.subprocess, "Popen", return_value=process):
                    result = custody.synthetic_transfer_probe(
                        self.cipher, self.keys, self.config, KEY, self.deadline
                    )
                self.assert_clean_failure(result, reason)
                self.assertFalse(result["synthetic_match"])


if __name__ == "__main__":
    unittest.main()
