"""Synthetic private-offline supervision controls; no real input or authority use."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "offline_v2_admission_controls", ROOT / "scripts/qualify_tardis_offline_v2.py"
)
assert SPEC is not None and SPEC.loader is not None
supervisor = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = supervisor
SPEC.loader.exec_module(supervisor)

PUBLIC = "a" * 40
HARNESS = "b" * 40
CURRENT = 123456
CONTROL = 123450
CIPHER = "c" * 64


def environment(config, *, controls=False):
    branch = config["controls_branch" if controls else "execution_branch"]
    return {
        "GITHUB_REPOSITORY": config["execution_repository"],
        "GITHUB_ACTOR": config["actor"],
        "GITHUB_TRIGGERING_ACTOR": config["actor"],
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/" + branch,
        "GITHUB_WORKFLOW_REF": (
            config["execution_repository"] + "/" + config["workflow"] + "@refs/heads/" + branch
        ),
        "GITHUB_RUN_ATTEMPT": "1",
        "OFFLINE_EXECUTION_PRIVATE": "true",
        "GITHUB_SHA": HARNESS,
        "GITHUB_RUN_ID": str(CURRENT),
        "OFFLINE_EXPECTED_SOURCE": PUBLIC,
        "OFFLINE_EXPECTED_HARNESS": HARNESS,
        "OFFLINE_CONTROL_RUN": str(CONTROL),
        "OFFLINE_CONTROL_CIPHER_SHA256": CIPHER,
    }


def run(config, *, control=False):
    return {
        "id": CONTROL if control else CURRENT,
        "event": "workflow_dispatch",
        "head_branch": config["controls_branch" if control else "execution_branch"],
        "head_sha": HARNESS,
        "run_attempt": 1,
        "actor": {"login": config["actor"]},
        "repository": {"full_name": config["execution_repository"], "private": True},
        "path": config["workflow"],
        "status": "completed" if control else "in_progress",
        "conclusion": "success" if control else None,
        "created_at": "2026-12-20T18:00:00Z" if control else "2026-12-20T18:10:00Z",
        "updated_at": "2026-12-20T18:05:00Z" if control else "2026-12-20T18:10:01Z",
    }


def registry(rows):
    return {"total_count": len(rows), "workflow_runs": rows}


def inspection_report(**overrides):
    result = {
        "schema": "tardis-bitmex-offline-inspection/v2",
        "status": "PASS",
        "failure": None,
        "all_ten_files_parsed": True,
        "source_event_bytes": 12,
        "source_events_sha256": "d" * 64,
        "disposition_bytes": 16,
        "dispositions_sha256": "e" * 64,
        "counts": {"converted_events": 1, "line_dispositions": 2, "row_dispositions": 3},
    }
    result.update(overrides)
    return result


class OfflineV2AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(
            (ROOT / "research/spikes/tardis_offline_v2/config.json").read_bytes()
        )
        self.env = environment(self.config)
        self.executions = registry([run(self.config)])
        self.controls = registry([run(self.config, control=True)])

    def validate(self, *, env=None, executions=None, controls=None):
        return supervisor.validate_admission(
            self.config,
            self.env if env is None else env,
            self.executions if executions is None else executions,
            self.controls if controls is None else controls,
        )

    def refuses(self, **kwargs):
        with self.assertRaises(supervisor.AdmissionError):
            self.validate(**kwargs)

    def test_distinct_public_harness_and_original_failure_are_preserved(self):
        receipt = self.validate()
        self.assertEqual(receipt["source"], PUBLIC)
        self.assertEqual(receipt["harness_source"], HARNESS)
        self.assertEqual(receipt["config_sha256"], supervisor.CONFIG_SHA)
        self.assertEqual(receipt["original_source_run"], 50634248242)
        self.assertEqual(receipt["original_result"], "INSPECTION_FAIL_LINE_BYTES_LIMIT")
        self.assertEqual(receipt["original_spent_requests"], 11)
        self.assertEqual(receipt["new_market_requests"], 0)
        self.assertEqual(receipt["research_executions"], 0)
        self.assertFalse(receipt["old_deadline_reopened"])
        self.assertFalse(receipt["old_admissions_reused"])
        self.assertEqual(receipt["operator_decrypted_control_cipher_sha256"], CIPHER)

    def test_predicate_is_pure_and_has_no_network_process_authority(self):
        before = copy.deepcopy((self.config, self.env, self.executions, self.controls))
        with (
            patch.object(
                supervisor.urllib.request, "build_opener", side_effect=AssertionError("network")
            ),
            patch.object(supervisor.subprocess, "Popen", side_effect=AssertionError("process")),
            patch.object(supervisor.subprocess, "run", side_effect=AssertionError("process")),
        ):
            self.validate()
            self.refuses(env={**self.env, "GITHUB_EVENT_NAME": "push"})
        self.assertEqual((self.config, self.env, self.executions, self.controls), before)

    def test_all_environment_authority_fields_are_closed(self):
        changes = {
            "GITHUB_REPOSITORY": self.config["source_repository"],
            "GITHUB_ACTOR": "other",
            "GITHUB_TRIGGERING_ACTOR": "other",
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_WORKFLOW_REF": "other/workflow@refs/heads/main",
            "GITHUB_RUN_ATTEMPT": "2",
            "OFFLINE_EXECUTION_PRIVATE": "false",
        }
        for field, value in changes.items():
            with self.subTest(field=field):
                self.refuses(env={**self.env, field: value})
                missing = dict(self.env)
                del missing[field]
                self.refuses(env=missing)

    def test_complete_lowercase_source_identities_are_required(self):
        for field in ("GITHUB_SHA", "OFFLINE_EXPECTED_SOURCE", "OFFLINE_EXPECTED_HARNESS"):
            for value in ("", "x" * 40, "A" * 40, "a" * 39, "a" * 41, True, 1, None):
                with self.subTest(field=field, value=value):
                    self.refuses(env={**self.env, field: value})
        self.refuses(env={**self.env, "OFFLINE_EXPECTED_HARNESS": PUBLIC})

    def test_ids_and_custody_receipt_cannot_be_missing_or_ambiguous(self):
        for field in ("GITHUB_RUN_ID", "OFFLINE_CONTROL_RUN"):
            for value in ("", "0", "01", "-1", "1.0", "1 ", "1" * 21, True, None, 1):
                with self.subTest(field=field, value=value):
                    self.refuses(env={**self.env, field: value})
        for value in ("", "C" * 64, "c" * 63, "c" * 65, None, True):
            self.refuses(env={**self.env, "OFFLINE_CONTROL_CIPHER_SHA256": value})

    def test_any_prior_real_dispatch_consumes_even_if_no_worker_ran(self):
        for conclusion in ("success", "failure", "cancelled", None):
            prior = run(self.config)
            prior.update(id=CURRENT - 1, conclusion=conclusion, head_sha="f" * 40)
            self.refuses(executions=registry([prior, run(self.config)]))
        self.refuses(executions=registry([]))
        self.refuses(env={**self.env, "GITHUB_RUN_ID": str(CURRENT + 1)})

    def test_rerun_or_completed_current_and_rerun_selected_control_refuse(self):
        for changes in (
            {"run_attempt": 2},
            {"head_sha": PUBLIC},
            {"status": "queued"},
            {"status": "completed", "conclusion": "failure"},
            {"conclusion": "success"},
        ):
            row = run(self.config)
            row.update(changes)
            self.refuses(executions=registry([row]))
        for changes in (
            {"run_attempt": 2},
            {"head_sha": PUBLIC},
            {"status": "in_progress"},
            {"conclusion": "failure"},
            {"conclusion": "cancelled"},
            {"conclusion": None},
        ):
            row = run(self.config, control=True)
            row.update(changes)
            self.refuses(controls=registry([row]))

    def test_complete_finite_registries_and_unique_ids_required(self):
        for payload in (
            [],
            {},
            {"total_count": True, "workflow_runs": []},
            {"total_count": 101, "workflow_runs": []},
            {"total_count": 2, "workflow_runs": [run(self.config)]},
        ):
            self.refuses(executions=payload)
            self.refuses(controls=payload)
        self.refuses(executions=registry([run(self.config)] * 2))
        self.refuses(controls=registry([run(self.config, control=True)] * 2))

    def test_registry_rows_must_belong_to_private_scope_and_owner(self):
        for control in (False, True):
            for field, value in (
                ("id", True),
                ("run_attempt", True),
                ("head_sha", "g" * 40),
                ("actor", None),
                ("repository", []),
                ("path", "other.yml"),
                ("repository", {"full_name": self.config["source_repository"]}),
                ("actor", {"login": "other"}),
                ("event", "push"),
                ("head_branch", "main"),
                (
                    "repository",
                    {"full_name": self.config["execution_repository"], "private": False},
                ),
            ):
                row = run(self.config, control=control)
                row[field] = value
                self.refuses(**{"controls" if control else "executions": registry([row])})

    def test_control_is_strictly_prior_and_cannot_be_current(self):
        for created, updated in (
            ("2026-12-20T18:00:00Z", "2026-12-20T18:10:00Z"),
            ("2026-12-20T18:11:00Z", "2026-12-20T18:12:00Z"),
            ("2026-12-20T18:06:00Z", "2026-12-20T18:05:00Z"),
        ):
            row = run(self.config, control=True)
            row.update(created_at=created, updated_at=updated)
            self.refuses(controls=registry([row]))
        row = run(self.config, control=True)
        row["id"] = CURRENT
        self.refuses(
            env={**self.env, "OFFLINE_CONTROL_RUN": str(CURRENT)}, controls=registry([row])
        )

    def test_bad_registry_times_and_missing_selected_control_refuse(self):
        for control in (False, True):
            for field in ("created_at", "updated_at"):
                for value in (None, 1, "invalid", "2026-12-20T18:00:00+00:00"):
                    row = run(self.config, control=control)
                    row[field] = value
                    self.refuses(**{"controls" if control else "executions": registry([row])})
        self.refuses(controls=registry([]))
        self.refuses(env={**self.env, "OFFLINE_CONTROL_RUN": str(CONTROL - 1)})

    def test_safe_errors_never_echo_unowned_exception_payload(self):
        self.assertEqual(supervisor._error_code(ValueError("SECRET_PAYLOAD")), "ValueError")
        self.assertEqual(
            supervisor._error_code(supervisor.AdmissionError("CANCELLED")), "CANCELLED"
        )
        self.assertEqual(
            supervisor._error_code(supervisor.AdmissionError("private payload")), "AdmissionError"
        )

    def test_frozen_config_and_all_public_pins_load_without_authority(self):
        with patch.object(
            supervisor.urllib.request, "build_opener", side_effect=AssertionError("network")
        ):
            self.assertEqual(supervisor.load_config(), self.config)
        with tempfile.TemporaryDirectory() as name:
            changed = Path(name) / "config.json"
            changed.write_bytes(
                (ROOT / "research/spikes/tardis_offline_v2/config.json").read_bytes() + b"\n"
            )
            with (
                patch.object(supervisor, "CONFIG", changed),
                self.assertRaisesRegex(supervisor.AdmissionError, "CONFIG_PIN"),
            ):
                supervisor.load_config()

    def _source_tree(self, root):
        names = {
            "scripts/qualify_tardis_offline_v2.py",
            "scripts/tardis_offline_v2.py",
            "scripts/tardis_offline_custody.py",
            "scripts/tardis_sample_inspection.py",
            "scripts/tardis_private_transport.py",
            "research/spikes/tardis_offline_v2/config.json",
            self.config["output_recipient"],
            self.config["transfer_certificate"],
            self.config["synthetic_packet"],
            self.config["workflow"],
            "tests/test_tardis_offline_v2_reader.py",
            "tests/test_tardis_offline_v2_admission.py",
            "tests/test_tardis_offline_custody.py",
        }
        entries = []
        for name in sorted(names):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic public code\n")
            entries.append(
                {
                    "path": name,
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
        workflow = root / self.config["workflow"]
        workflow.parent.mkdir(parents=True, exist_ok=True)
        manifest = {"public_source": PUBLIC, "files": entries}
        (root / self.config["source_manifest"]).write_text(json.dumps(manifest))
        return manifest

    def test_exact_manifest_hashes_and_single_manual_workflow_are_required(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            self._source_tree(root)
            receipt = supervisor.verify_source_manifest(self.config, PUBLIC, root=root)
            self.assertEqual(receipt["files"], 13)
            (root / "scripts/tardis_offline_v2.py").write_bytes(b"changed\n")
            with self.assertRaises(supervisor.AdmissionError):
                supervisor.verify_source_manifest(self.config, PUBLIC, root=root)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            self._source_tree(root)
            (root / ".github/workflows/other.yml").write_text("name: other\n")
            with self.assertRaisesRegex(supervisor.AdmissionError, "HARNESS_WORKFLOWS"):
                supervisor.verify_source_manifest(self.config, PUBLIC, root=root)

    def test_manifest_public_source_omissions_duplicates_and_path_escape_refuse(self):
        for alteration in ("source", "missing", "duplicate", "escape"):
            with tempfile.TemporaryDirectory() as name:
                root = Path(name).resolve()
                manifest = self._source_tree(root)
                if alteration == "source":
                    manifest["public_source"] = HARNESS
                elif alteration == "missing":
                    manifest["files"] = manifest["files"][:-1]
                elif alteration == "duplicate":
                    manifest["files"].append(manifest["files"][0])
                else:
                    manifest["files"][0]["path"] = "../escape"
                (root / self.config["source_manifest"]).write_text(json.dumps(manifest))
                with self.assertRaises(supervisor.AdmissionError):
                    supervisor.verify_source_manifest(self.config, PUBLIC, root=root)

    def _inputs(self, root):
        config = copy.deepcopy(self.config)
        inputs = root / "inputs"
        inputs.mkdir(exist_ok=True)
        files = []
        for name in [f"raw-{offset:02d}.ndjson" for offset in range(10)] + [
            "metadata.original.json"
        ]:
            data = b"{}" if name == "metadata.original.json" else b""
            path = inputs / name
            path.write_bytes(data)
            path.chmod(0o400)
            files.append(
                {"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            )
        config["input"]["files"] = files
        return config

    def test_input_pins_and_read_only_modes_are_required(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            config = self._inputs(root)
            before = supervisor._input_snapshot(root, config, time.monotonic() + 5)
            self.assertEqual(len(before), 11)
            (root / "inputs/raw-00.ndjson").chmod(0o600)
            with self.assertRaisesRegex(supervisor.AdmissionError, "INPUT_NOT_READ_ONLY"):
                supervisor._input_snapshot(root, config, time.monotonic() + 5)
            (root / "inputs/raw-00.ndjson").write_bytes(b"x")
            (root / "inputs/raw-00.ndjson").chmod(0o400)
            with self.assertRaisesRegex(supervisor.AdmissionError, "INPUT_PIN"):
                supervisor._input_snapshot(root, config, time.monotonic() + 5)

    def test_two_interpretations_share_inputs_and_only_second_uses_digest_sink(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            config = self._inputs(root)
            reader = SimpleNamespace(
                inspect_offline_v2=Mock(side_effect=[inspection_report(), inspection_report()]),
                deterministic_projection=lambda report: copy.deepcopy(report),
            )
            self.assertEqual(
                supervisor._interpret_twice(root, config, time.monotonic() + 5, reader), 0
            )
            calls = reader.inspect_offline_v2.call_args_list
            self.assertEqual([call.kwargs["digest_only"] for call in calls], [False, True])
            self.assertEqual(calls[0].args, calls[1].args)
            self.assertTrue((root / "second-inspection.json").is_file())
            result = json.loads((root / "determinism.json").read_bytes())
            self.assertEqual((result["intents"], result["returned"]), (2, 2))
            self.assertTrue(result["input_unchanged"])
            self.assertTrue(result["same_cpu_and_wall_budget"])
            journal = [
                json.loads(line)
                for line in (root / "interpretations.jsonl").read_bytes().splitlines()
            ]
            self.assertEqual(
                [row["kind"] for row in journal], ["intent", "return", "intent", "return"]
            )

    def test_fatal_incomplete_first_pass_does_not_start_second(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            config = self._inputs(root)
            report = inspection_report(
                status="FAIL", failure="line_bytes_limit", all_ten_files_parsed=False
            )
            reader = SimpleNamespace(
                inspect_offline_v2=Mock(return_value=report),
                deterministic_projection=lambda value: value,
            )
            self.assertEqual(
                supervisor._interpret_twice(root, config, time.monotonic() + 5, reader), 2
            )
            reader.inspect_offline_v2.assert_called_once()
            state = json.loads((root / "determinism.json").read_bytes())
            self.assertEqual(state["status"], "INCOMPLETE")
            self.assertFalse((root / "second-inspection.json").exists())

    def test_digest_difference_and_missing_receipt_fields_cannot_pass(self):
        for alteration in ("hash", "counter", "missing"):
            with tempfile.TemporaryDirectory() as name:
                root = Path(name)
                config = self._inputs(root)
                second = inspection_report()
                if alteration == "hash":
                    second["source_events_sha256"] = "f" * 64
                elif alteration == "counter":
                    second["counts"]["row_dispositions"] += 1
                else:
                    del second["source_events_sha256"]
                reader = SimpleNamespace(
                    inspect_offline_v2=Mock(side_effect=[inspection_report(), second]),
                    deterministic_projection=lambda report: copy.deepcopy(report),
                )
                self.assertEqual(
                    supervisor._interpret_twice(root, config, time.monotonic() + 5, reader), 2
                )
                state = json.loads((root / "determinism.json").read_bytes())
                self.assertNotEqual(state["status"], "PASS")

    def test_repeatable_semantic_failure_remains_failure_and_never_becomes_source_pass(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            config = self._inputs(root)
            report = inspection_report(status="FAIL")
            reader = SimpleNamespace(
                inspect_offline_v2=Mock(return_value=report),
                deterministic_projection=lambda value: value,
            )
            self.assertEqual(
                supervisor._interpret_twice(root, config, time.monotonic() + 5, reader), 2
            )
            self.assertEqual(reader.inspect_offline_v2.call_count, 2)
            state = json.loads((root / "determinism.json").read_bytes())
            self.assertEqual(state["status"], "PASS")

    def test_worker_authority_guard_rejects_process_socket_and_product_imports(self):
        for event, arguments in (
            ("socket.__new__", ()),
            ("socket.connect", ()),
            ("subprocess.Popen", ()),
            ("os.fork", ()),
            ("os.posix_spawn", ()),
            ("os.system", ()),
            ("import", ("nautilus_trader",)),
            ("import", ("tickwitness.domain",)),
            ("import", ("openai",)),
        ):
            with self.assertRaisesRegex(supervisor.AdmissionError, "WORKER_AUTHORITY"):
                supervisor._deny_worker_authority(event, arguments)
        supervisor._deny_worker_authority("open", ("synthetic",))
        supervisor._deny_worker_authority("import", ("fractions",))

    def test_worker_launch_has_only_three_environment_fields_and_no_key_or_token(self):
        parent = {}
        with (
            patch.object(
                supervisor.subprocess, "Popen", side_effect=RuntimeError("startup")
            ) as launch,
            self.assertRaises(RuntimeError),
        ):
            supervisor._capture_child(
                Path("/synthetic/private"), time.monotonic() + 5, self.config, parent
            )
        kwargs = launch.call_args.kwargs
        self.assertEqual(kwargs["env"], {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": "UTC"})
        self.assertTrue(kwargs["close_fds"])
        self.assertTrue(kwargs["start_new_session"])
        self.assertEqual(kwargs["stdin"], supervisor.subprocess.DEVNULL)
        self.assertEqual(launch.call_args.args[0][1], "-I")

    def test_rejected_parent_still_seals_bounded_evidence_and_clears_secret(self):
        custody = SimpleNamespace(seal_evidence=Mock(return_value={"completed": True}))
        transfer = SimpleNamespace(
            authenticate_and_materialize=Mock(), synthetic_transfer_probe=Mock()
        )
        with (
            tempfile.TemporaryDirectory() as name,
            patch.dict(
                supervisor.os.environ,
                {"GITHUB_EVENT_NAME": "push", "OFFLINE_TRANSFER_KEY": "synthetic-key"},
                clear=True,
            ),
            patch.object(
                supervisor,
                "_load",
                side_effect=lambda module: (
                    custody if module == "tardis_private_transport" else transfer
                ),
            ),
            patch.object(supervisor.signal, "signal"),
            patch.object(supervisor.signal, "setitimer"),
            patch.object(supervisor, "_registry", side_effect=AssertionError("network")) as network,
            patch.object(
                supervisor, "_capture_child", side_effect=AssertionError("worker")
            ) as worker,
        ):
            output = Path(name) / "owned"
            self.assertEqual(supervisor.execute(output), 2)
            self.assertNotIn("OFFLINE_TRANSFER_KEY", os.environ)
            self.assertFalse((output / "transfer-staging").exists())
            self.assertTrue((output / "private/parent.json").is_file())
            public = (output / "public/summary.json").read_bytes()
            self.assertNotIn(b"synthetic-key", public)
            self.assertEqual(json.loads(public)["new_market_requests"], 0)
            custody.seal_evidence.assert_called_once()
            transfer.authenticate_and_materialize.assert_not_called()
            network.assert_not_called()
            worker.assert_not_called()

    def test_successful_materialization_deletes_key_staging_before_worker(self):
        custody = SimpleNamespace(seal_evidence=Mock(return_value={"completed": True}))
        config = copy.deepcopy(self.config)
        config["transfer_secret_not_after"] = "2099-12-20T21:00:00Z"
        with tempfile.TemporaryDirectory() as name:
            output = Path(name) / "owned"
            synthetic_key = "synthetic-transfer-key-never-archive"

            def materialize(cipher, inputs, staging, profile, key, deadline):
                self.assertEqual(inputs, output / "private/inputs")
                self.assertEqual(list(inputs.iterdir()), [])
                self.assertEqual(key, synthetic_key)
                (staging / "transfer-key.pem").write_text(key)
                profile["input"]["files"] = self._inputs(inputs.parent)["input"]["files"]
                return {
                    "completed": True,
                    "authenticated": True,
                    "openssl_exit": 0,
                    "process_reaped": True,
                    "key_removed": True,
                    "staging_removed": True,
                    "materialized_files": 12,
                }

            transfer = SimpleNamespace(authenticate_and_materialize=Mock(side_effect=materialize))

            def capture(private, deadline, profile, parent):
                self.assertFalse((output / "transfer-staging").exists())
                self.assertNotIn("OFFLINE_TRANSFER_KEY", os.environ)
                self.assertEqual(
                    set(supervisor._json((private / "admission.json").read_bytes()))
                    & {"secret", "key"},
                    set(),
                )
                parent.update(
                    worker_started=True, worker_exit=0, process_reaped=True, group_absent=True
                )
                return 0

            with (
                patch.dict(
                    supervisor.os.environ,
                    {**self.env, "OFFLINE_TRANSFER_KEY": synthetic_key},
                    clear=True,
                ),
                patch.object(supervisor, "load_config", return_value=config),
                patch.object(
                    supervisor, "verify_source_manifest", return_value={"sha256": "f" * 64}
                ),
                patch.object(supervisor, "_checkout"),
                patch.object(supervisor, "_registry", side_effect=[self.executions, self.controls]),
                patch.object(
                    supervisor,
                    "_load",
                    side_effect=lambda module, custody=custody, transfer=transfer: (
                        custody if module == "tardis_private_transport" else transfer
                    ),
                ),
                patch.object(supervisor.signal, "signal"),
                patch.object(supervisor.signal, "setitimer"),
                patch.object(supervisor, "_capture_child", side_effect=capture) as worker,
            ):
                self.assertEqual(
                    supervisor.execute(output, input_path=Path(name) / "synthetic.cms"), 0
                )
            worker.assert_called_once()
            custody.seal_evidence.assert_called_once()
            self.assertFalse((output / "transfer-staging").exists())
            self.assertNotIn(
                synthetic_key.encode(),
                b"".join(
                    path.read_bytes() for path in (output / "private").iterdir() if path.is_file()
                ),
            )

    def test_failed_synthetic_authentication_or_cleanup_never_returns_green(self):
        success = {
            "completed": True,
            "authenticated": True,
            "openssl_exit": 0,
            "process_reaped": True,
            "key_removed": True,
            "staging_removed": True,
            "synthetic_match": True,
            "error": None,
        }
        for field in (
            "completed",
            "authenticated",
            "process_reaped",
            "key_removed",
            "staging_removed",
            "synthetic_match",
            "openssl_exit",
        ):
            receipt = {**success, field: 1 if field == "openssl_exit" else False}
            config = copy.deepcopy(self.config)
            config["transfer_secret_not_after"] = "2099-12-20T21:00:00Z"
            custody = SimpleNamespace(seal_evidence=Mock(return_value={"completed": True}))
            transfer = SimpleNamespace(synthetic_transfer_probe=Mock(return_value=receipt))
            with (
                tempfile.TemporaryDirectory() as name,
                patch.dict(
                    supervisor.os.environ,
                    {**environment(config, controls=True), "OFFLINE_TRANSFER_KEY": "synthetic"},
                    clear=True,
                ),
                patch.object(supervisor, "load_config", return_value=config),
                patch.object(
                    supervisor, "verify_source_manifest", return_value={"sha256": "f" * 64}
                ),
                patch.object(supervisor, "_checkout"),
                patch.object(
                    supervisor,
                    "_load",
                    side_effect=lambda module, custody=custody, transfer=transfer: (
                        custody if module == "tardis_private_transport" else transfer
                    ),
                ),
                patch.object(supervisor.signal, "signal"),
                patch.object(supervisor.signal, "setitimer"),
                patch.object(
                    supervisor, "_capture_child", side_effect=AssertionError("worker")
                ) as worker,
            ):
                output = Path(name) / "owned"
                self.assertEqual(supervisor.execute(output, controls=True), 2)
                self.assertFalse((output / "private/synthetic.txt").exists())
                public = json.loads((output / "public/summary.json").read_bytes())
                self.assertEqual(public["parent"]["status"], "REFUSED_OR_PARTIAL")
                custody.seal_evidence.assert_called_once()
                worker.assert_not_called()

    def test_failed_real_materialization_never_starts_reader_and_returns_receipt(self):
        for field, value in (
            ("completed", False),
            ("key_removed", False),
            ("staging_removed", False),
            ("materialized_files", 11),
        ):
            receipt = {
                "completed": True,
                "authenticated": True,
                "openssl_exit": 0,
                "process_reaped": True,
                "key_removed": True,
                "staging_removed": True,
                "materialized_files": 12,
                "error": None,
                field: value,
            }
            config = copy.deepcopy(self.config)
            config["transfer_secret_not_after"] = "2099-12-20T21:00:00Z"
            custody = SimpleNamespace(seal_evidence=Mock(return_value={"completed": True}))

            def materialize(cipher, inputs, staging, profile, key, deadline, receipt=receipt):
                self.assertEqual(list(inputs.iterdir()), [])
                return receipt

            transfer = SimpleNamespace(authenticate_and_materialize=Mock(side_effect=materialize))
            with (
                tempfile.TemporaryDirectory() as name,
                patch.dict(
                    supervisor.os.environ,
                    {**self.env, "OFFLINE_TRANSFER_KEY": "synthetic"},
                    clear=True,
                ),
                patch.object(supervisor, "load_config", return_value=config),
                patch.object(
                    supervisor, "verify_source_manifest", return_value={"sha256": "f" * 64}
                ),
                patch.object(supervisor, "_checkout"),
                patch.object(supervisor, "_registry", side_effect=[self.executions, self.controls]),
                patch.object(
                    supervisor,
                    "_load",
                    side_effect=lambda module, custody=custody, transfer=transfer: (
                        custody if module == "tardis_private_transport" else transfer
                    ),
                ),
                patch.object(supervisor.signal, "signal"),
                patch.object(supervisor.signal, "setitimer"),
                patch.object(
                    supervisor, "_capture_child", side_effect=AssertionError("worker")
                ) as worker,
            ):
                output = Path(name) / "owned"
                self.assertEqual(
                    supervisor.execute(output, input_path=Path(name) / "synthetic.cms"), 2
                )
                self.assertEqual(
                    json.loads((output / "private/transfer-receipt.json").read_bytes()), receipt
                )
                custody.seal_evidence.assert_called_once()
                worker.assert_not_called()

    def test_parent_cleanup_failure_is_sealed_and_never_returns_green(self):
        receipt = {
            "completed": True,
            "authenticated": True,
            "openssl_exit": 0,
            "process_reaped": True,
            "key_removed": True,
            "staging_removed": True,
            "synthetic_match": True,
            "error": None,
        }
        config = copy.deepcopy(self.config)
        config["transfer_secret_not_after"] = "2099-12-20T21:00:00Z"
        custody = SimpleNamespace(seal_evidence=Mock(return_value={"completed": True}))
        transfer = SimpleNamespace(synthetic_transfer_probe=Mock(return_value=receipt))
        with (
            tempfile.TemporaryDirectory() as name,
            patch.dict(
                supervisor.os.environ,
                {**environment(config, controls=True), "OFFLINE_TRANSFER_KEY": "synthetic"},
                clear=True,
            ),
            patch.object(supervisor, "load_config", return_value=config),
            patch.object(supervisor, "verify_source_manifest", return_value={"sha256": "f" * 64}),
            patch.object(supervisor, "_checkout"),
            patch.object(
                supervisor,
                "_load",
                side_effect=lambda module: (
                    custody if module == "tardis_private_transport" else transfer
                ),
            ),
            patch.object(supervisor.signal, "signal"),
            patch.object(supervisor.signal, "setitimer"),
            patch.object(
                supervisor, "_cleanup_staging", side_effect=OSError("synthetic cleanup failure")
            ),
        ):
            output = Path(name) / "owned"
            self.assertEqual(supervisor.execute(output, controls=True), 2)
            public = json.loads((output / "public/summary.json").read_bytes())
            self.assertFalse(public["parent"]["staging_removed"])
            self.assertEqual(public["parent"]["error"], "STAGING_CLEANUP")
            custody.seal_evidence.assert_called_once()


if __name__ == "__main__":
    unittest.main()
