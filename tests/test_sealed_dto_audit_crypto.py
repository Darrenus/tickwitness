"""Remote synthetic CMS format/authentication negatives; no real transfer key."""

import hashlib
import importlib.util
import json
import shutil
import signal
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


c = load("sealed_dto_audit_custody")
q = load("qualify_sealed_dto_audit")


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"\x30\x80",
        b"\x30\x81\x00",
        b"\x30\x03\x06\x01\x2a",
        b"\x30\x82\xff\xff",
    ],
)
def test_malformed_or_non_auth_enveloped_der_never_reaches_plaintext(body, tmp_path):
    path = tmp_path / "synthetic.cms"
    path.write_bytes(body)
    with pytest.raises(c.AuditHarnessError, match="CMS_"):
        c.require_authenticated_cms(path, time.monotonic() + 1)


@pytest.mark.skipif(
    sys.platform != "linux", reason="Linux/OpenSSL synthetic authentication control"
)
def test_real_wrong_key_refuses_before_parse_and_returns_safe_cleanup(
    tmp_path, monkeypatch, capsys
):
    # Six real child processes only: two temporary key/certificate pairs, GCM
    # encryption, CBC-format negative, wrong-key decrypt and safe return encrypt.
    # Repository/registry/Git attestations are mocked: this is not private M0
    # qualification or an admission to the actual DTOs.
    started = time.monotonic()
    shared_stop = started + 20
    commands = []
    real_popen = c.subprocess.Popen
    real_setitimer = signal.setitimer

    def tracked(argv, **kwargs):
        assert len(commands) < 6
        commands.append(argv[1:3])
        return real_popen(argv, **kwargs)

    def clipped_timer(which, seconds, interval=0):
        if seconds > 0:
            seconds = min(seconds, max(0.000001, shared_stop - time.monotonic()))
        return real_setitimer(which, seconds, interval)

    monkeypatch.setattr(c.subprocess, "Popen", tracked)
    monkeypatch.setattr(signal, "setitimer", clipped_timer)
    key_a, key_b = tmp_path / "synthetic-a.key", tmp_path / "synthetic-b.key"
    cert_a, cert_b = tmp_path / "synthetic-a.crt", tmp_path / "synthetic-b.crt"
    payload = tmp_path / "original-synthetic.txt"
    payload.write_bytes(b"Original public synthetic authentication probe.\n")
    packet = tmp_path / "packet"
    packet.mkdir()
    (packet / ".git").mkdir()
    (packet / ".git/HEAD").write_text("f" * 40 + "\n")
    cipher, cbc, tampered = packet / "input.cms", tmp_path / "cbc.cms", tmp_path / "tampered.cms"
    output = tmp_path / "result"

    def run(argv):
        stop = min(shared_stop, time.monotonic() + 3)
        c.Children().run("worker", argv, stop - 0.5, cleanup_deadline=stop)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 26, 20, 0, tzinfo=UTC)

    base_children = c.Children

    class AuthenticationChildren(base_children):
        def run(self, role, argv, deadline, **kwargs):
            if role == "git":
                self.used.append(role)
                self.record({"kind": "intent", "role": role, "ordinal": len(self.used)})
                receipt = {"role": role, "exit": 0, "reaped": True, "group_absent": True}
                self.receipts.append(receipt)
                self.record({"kind": "return", "ordinal": len(self.used), **receipt})
                return b"b" * 40 + b"\n"
            assert role in {"decrypt", "encrypt"}, "wrong key must not reach worker"
            stop = min(deadline, shared_stop, time.monotonic() + 3)
            kwargs["cleanup_deadline"] = stop
            return super().run(role, argv, stop - 0.5, **kwargs)

    try:
        with c.bounded_timer(shared_stop):
            for key, cert in ((key_a, cert_a), (key_b, cert_b)):
                run(
                    [
                        "/usr/bin/openssl",
                        "req",
                        "-x509",
                        "-newkey",
                        "rsa:2048",
                        "-nodes",
                        "-subj",
                        "/CN=tw-synthetic-only",
                        "-days",
                        "1",
                        "-keyout",
                        str(key),
                        "-out",
                        str(cert),
                    ]
                )
            assert (
                hashlib.sha256(key_a.read_bytes()).digest()
                != hashlib.sha256(key_b.read_bytes()).digest()
            )
            for algorithm, target in (("-aes-256-gcm", cipher), ("-aes-256-cbc", cbc)):
                run(
                    [
                        "/usr/bin/openssl",
                        "cms",
                        "-encrypt",
                        "-binary",
                        "-in",
                        str(payload),
                        "-out",
                        str(target),
                        "-outform",
                        "DER",
                        algorithm,
                        str(cert_a),
                    ]
                )
            c.require_authenticated_cms(cipher, shared_stop)
            with pytest.raises(c.AuditHarnessError, match="CMS_ALGORITHM"):
                c.require_authenticated_cms(cbc, shared_stop)
            raw = cipher.read_bytes()
            oid = bytes.fromhex("60864801650304012e")
            assert raw.count(oid) == 1
            tampered.write_bytes(raw.replace(oid, oid[:-1] + b"\x2f"))
            with pytest.raises(c.AuditHarnessError, match="CMS_ALGORITHM"):
                c.require_authenticated_cms(tampered, shared_stop)

            value = {
                "mode": "controls",
                "input_profile": q.SYNTHETIC_PROFILE,
                "inputs": q.SYNTHETIC_INPUTS,
                "harness_source": "b" * 40,
                "packet": {
                    "commit": "f" * 40,
                    "path": "input.cms",
                    "blob": hashlib.sha1(
                        b"blob " + str(len(raw)).encode() + b"\x00" + raw, usedforsecurity=False
                    ).hexdigest(),
                    "cipher_bytes": len(raw),
                    "cipher_sha256": hashlib.sha256(raw).hexdigest(),
                    "gzip_bytes": payload.stat().st_size,
                    "gzip_sha256": hashlib.sha256(payload.read_bytes()).hexdigest(),
                    "tar_bytes": 1,
                    "tar_sha256": "0" * 64,
                    "manifest_bytes": 1,
                    "manifest_sha256": "0" * 64,
                },
            }
            monkeypatch.setattr(q, "Children", AuthenticationChildren)
            monkeypatch.setattr(q, "datetime", Frozen)
            monkeypatch.setattr(q, "reference_environment", lambda: True)
            monkeypatch.setattr(q, "environment", lambda *_: 2)
            monkeypatch.setattr(q, "verify_source_manifest", lambda *_: {"files": 1, "bytes": 1})
            monkeypatch.setattr(q, "registry", lambda *_: ({}, {"bytes": 2, "sha256": "0" * 64}))
            monkeypatch.setattr(q, "validate_registries", lambda *_: {"run_id": 2})
            monkeypatch.setattr(
                q, "inflate", lambda *_: pytest.fail("unauthenticated input inflated")
            )
            monkeypatch.setattr(
                q, "extract_exact", lambda *_: pytest.fail("unauthenticated input parsed")
            )
            origin = time.monotonic()
            result = q.supervise(
                output,
                cipher,
                value,
                "a" * 64,
                {"TW_AUDIT_TRANSFER_KEY": key_b.read_text()},
                started=origin,
                window=(origin + 240, origin + 360, {}),
            )
        assert result == 2 and len(commands) == 6
        summary = json.loads((output / "public/summary.json").read_bytes())
        assert summary["error"] == "CHILD_FAILED"
        assert summary["semantic_attempts"] == 0
        finalizer = json.loads((output / "public/finalizer.json").read_bytes())
        decrypt = next(row for row in finalizer["children"] if row["role"] == "decrypt")
        assert decrypt["exit"] != 0 and decrypt["stderr"] > 0
        assert finalizer["transfer_key_absent"] and finalizer["plaintext_inputs_absent"]
        assert finalizer["all_children_reaped_and_groups_absent"]
        assert finalizer["input_unchanged"] == "UNKNOWN" and finalizer["ACK"] == "PENDING"
        assert time.monotonic() - started <= 20
        assert sum(path.stat().st_size for path in tmp_path.rglob("*") if path.is_file()) <= 65536
        captured = capsys.readouterr()
        assert "PRIVATE KEY" not in captured.out + captured.err
    finally:
        for path in (key_a, key_b, cert_a, cert_b, payload, cbc, tampered):
            path.unlink(missing_ok=True)
        shutil.rmtree(output, ignore_errors=True)
