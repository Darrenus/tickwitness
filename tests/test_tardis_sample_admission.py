"""Pure one-shot admission controls; no market, native, model or ledger execution."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "tardis_admission_controls", ROOT / "scripts/qualify_tardis_sample.py"
)
assert SPEC is not None and SPEC.loader is not None
supervisor = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = supervisor
SPEC.loader.exec_module(supervisor)

SOURCE = "a" * 40
CURRENT_ID = 123456
CONTROL_ID = 123450
CIPHER_SHA = "c" * 64
MISSING = object()


def environment(config):
    return {
        "GITHUB_REPOSITORY": config["repository"],
        "GITHUB_ACTOR": config["actor"],
        "GITHUB_TRIGGERING_ACTOR": config["actor"],
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/" + config["execution_branch"],
        "GITHUB_WORKFLOW_REF": (
            config["repository"]
            + "/"
            + config["workflow"]
            + "@refs/heads/"
            + config["execution_branch"]
        ),
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_SHA": SOURCE,
        "GITHUB_RUN_ID": str(CURRENT_ID),
        "TARDIS_EXPECTED_SOURCE": SOURCE,
        "TARDIS_CONTROL_RUN": str(CONTROL_ID),
        "TARDIS_CONTROL_CIPHER_SHA256": CIPHER_SHA,
    }


def run_row(config, *, control=False):
    return {
        "id": CONTROL_ID if control else CURRENT_ID,
        "event": "workflow_dispatch",
        "head_branch": config["controls_branch"] if control else config["execution_branch"],
        "head_sha": SOURCE,
        "run_attempt": 1,
        "actor": {"login": config["actor"]},
        "repository": {"full_name": config["repository"]},
        "path": config["workflow"],
        "status": "completed" if control else "in_progress",
        "conclusion": "success" if control else None,
        "created_at": "2026-12-20T12:00:00Z" if control else "2026-12-20T12:10:00Z",
        "updated_at": "2026-12-20T12:05:00Z" if control else "2026-12-20T12:10:01Z",
    }


def registry(rows):
    return {"total_count": len(rows), "workflow_runs": rows}


class TardisSampleAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / "research/spikes/tardis_sample/config.json").read_bytes())
        self.env = environment(self.config)
        self.executions = registry([run_row(self.config)])
        self.controls = registry([run_row(self.config, control=True)])

    def validate(self, *, env=MISSING, executions=MISSING, controls=MISSING):
        return supervisor.validate_admission(
            self.config,
            self.env if env is MISSING else env,
            self.executions if executions is MISSING else executions,
            self.controls if controls is MISSING else controls,
        )

    def refuses(self, **changes):
        with self.assertRaises(supervisor.AdmissionError):
            self.validate(**changes)

    def test_one_current_execution_and_prior_exact_source_control_admit_no_research(self):
        result = self.validate()
        self.assertEqual(result["admission_id"], self.config["admission_id"])
        self.assertEqual(result["source"], SOURCE)
        self.assertEqual(result["freeze"], supervisor.FREEZE)
        self.assertEqual(result["run_id"], CURRENT_ID)
        self.assertEqual(result["run_attempt"], 1)
        self.assertEqual(result["control_run_id"], CONTROL_ID)
        self.assertEqual(result["operator_decrypted_control_cipher_sha256"], CIPHER_SHA)
        self.assertEqual(
            result["decryption_attestation_basis"],
            "trusted_operator_local_receipt_not_GitHub_conclusion",
        )
        self.assertEqual(result["research_executions"], 0)
        self.assertIs(result["old_admissions_reused"], False)

    def test_pure_predicate_neither_mutates_inputs_nor_acquires_execution_authority(self):
        before = copy.deepcopy((self.config, self.env, self.executions, self.controls))
        with (
            patch.object(
                supervisor.urllib.request, "build_opener", side_effect=AssertionError("network")
            ),
            patch.object(supervisor.subprocess, "Popen", side_effect=AssertionError("process")),
            patch.object(supervisor.subprocess, "run", side_effect=AssertionError("process")),
        ):
            self.validate()
            self.refuses(env={**self.env, "GITHUB_EVENT_NAME": "pull_request"})
        self.assertEqual((self.config, self.env, self.executions, self.controls), before)

    def test_each_authority_environment_field_must_match(self):
        invalid = {
            "GITHUB_REPOSITORY": "another/tickwitness",
            "GITHUB_ACTOR": "someone-else",
            "GITHUB_TRIGGERING_ACTOR": "someone-else",
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_REF": "refs/heads/" + self.config["controls_branch"],
            "GITHUB_WORKFLOW_REF": "Darrenus/tickwitness/.github/workflows/x.yml@refs/heads/main",
            "GITHUB_RUN_ATTEMPT": "2",
        }
        for field, value in invalid.items():
            with self.subTest(field=field):
                self.refuses(env={**self.env, field: value})
                env = dict(self.env)
                del env[field]
                self.refuses(env=env)

    def test_source_and_operator_source_input_must_match_complete_lowercase_sha(self):
        for value in ("", "a" * 39, "A" * 40, "g" * 40, "a" * 41, None, True, 123):
            with self.subTest(value=value):
                self.refuses(env={**self.env, "GITHUB_SHA": value})
        for value in ("b" * 40, "", None, SOURCE + "\n"):
            with self.subTest(expected=value):
                self.refuses(env={**self.env, "TARDIS_EXPECTED_SOURCE": value})

    def test_run_identifiers_reject_ambiguous_or_non_string_forms(self):
        for field in ("GITHUB_RUN_ID", "TARDIS_CONTROL_RUN"):
            for value in ("", "0", "-1", "01", "1.0", "1 ", "+1", "1" * 21, True, None, 1):
                with self.subTest(field=field, value=value):
                    self.refuses(env={**self.env, field: value})

    def test_cipher_decryption_receipt_is_required_and_not_merely_a_control_success(self):
        for value in ("", "c" * 63, "c" * 65, "C" * 64, "g" * 64, None, True, 123):
            with self.subTest(value=value):
                self.refuses(env={**self.env, "TARDIS_CONTROL_CIPHER_SHA256": value})

    def test_only_owned_refusal_codes_may_be_exposed_as_public_error_text(self):
        self.assertEqual(supervisor._error_code(supervisor.AdmissionError("DEADLINE")), "DEADLINE")
        self.assertEqual(supervisor._error_code(ValueError("PROVIDER_PAYLOAD")), "ValueError")
        self.assertEqual(supervisor._error_code(ValueError("private provider row")), "ValueError")

    def test_payloads_must_be_complete_bounded_registry_objects(self):
        bad = (
            [],
            None,
            {},
            {"total_count": True, "workflow_runs": []},
            {"total_count": 1.0, "workflow_runs": self.executions["workflow_runs"]},
            {"total_count": -1, "workflow_runs": []},
            {"total_count": 101, "workflow_runs": []},
            {"total_count": 2, "workflow_runs": self.executions["workflow_runs"]},
            {"total_count": 0, "workflow_runs": self.executions["workflow_runs"]},
            {"total_count": 1, "workflow_runs": {}},
        )
        for payload in bad:
            with self.subTest(payload=payload):
                self.refuses(executions=payload)
                self.refuses(controls=payload)

    def test_no_execution_or_other_current_id_refuses(self):
        self.refuses(executions=registry([]))
        self.refuses(env={**self.env, "GITHUB_RUN_ID": str(CURRENT_ID + 1)})

    def test_any_prior_execution_consumes_admission_even_if_failed_or_cancelled(self):
        for conclusion in ("success", "failure", "cancelled", None):
            prior = run_row(self.config)
            prior.update({"id": CURRENT_ID - 10, "conclusion": conclusion, "head_sha": "b" * 40})
            with self.subTest(conclusion=conclusion):
                self.refuses(executions=registry([prior, run_row(self.config)]))

    def test_duplicate_run_ids_refuse_in_either_registry(self):
        self.refuses(executions=registry([run_row(self.config), run_row(self.config)]))
        self.refuses(controls=registry([run_row(self.config, control=True)] * 2))

    def test_wrong_source_or_rerun_of_current_execution_refuses(self):
        for field, value in (("head_sha", "b" * 40), ("run_attempt", 2)):
            row = run_row(self.config)
            row[field] = value
            with self.subTest(field=field):
                self.refuses(executions=registry([row]))

    def test_malformed_rows_and_scalar_types_refuse(self):
        for control in (False, True):
            for value in (None, [], "row"):
                with self.subTest(control=control, row=value):
                    change = {"controls" if control else "executions": registry([value])}
                    self.refuses(**change)
            for field, value in (
                ("id", True),
                ("id", 0),
                ("id", "123450"),
                ("run_attempt", True),
                ("run_attempt", 0),
                ("run_attempt", "1"),
                ("head_sha", None),
                ("head_sha", 1),
                ("head_sha", "z" * 40),
                ("actor", None),
                ("repository", []),
            ):
                row = run_row(self.config, control=control)
                row[field] = value
                with self.subTest(control=control, field=field, value=value):
                    self.refuses(**{"controls" if control else "executions": registry([row])})

    def test_registry_rows_cannot_escape_scope_or_owner(self):
        for control in (False, True):
            for field, value in (
                ("event", "push"),
                ("head_branch", "main"),
                ("path", "other.yml"),
                ("actor", {"login": "someone-else"}),
                ("repository", {"full_name": "another/tickwitness"}),
            ):
                row = run_row(self.config, control=control)
                row[field] = value
                with self.subTest(control=control, field=field):
                    self.refuses(**{"controls" if control else "executions": registry([row])})

    def test_missing_selected_control_refuses_even_if_another_control_succeeded(self):
        self.refuses(controls=registry([]))
        self.refuses(env={**self.env, "TARDIS_CONTROL_RUN": str(CONTROL_ID - 1)})

    def test_selected_controls_need_exact_source_completed_success(self):
        for field, value in (
            ("head_sha", "b" * 40),
            ("status", "in_progress"),
            ("status", "queued"),
            ("conclusion", "failure"),
            ("conclusion", "cancelled"),
            ("conclusion", "skipped"),
            ("conclusion", None),
        ):
            row = run_row(self.config, control=True)
            row[field] = value
            with self.subTest(field=field, value=value):
                self.refuses(controls=registry([row]))

    def test_old_failed_controls_do_not_erase_later_exact_source_success(self):
        earlier = run_row(self.config, control=True)
        earlier.update({"id": CONTROL_ID - 1, "head_sha": "b" * 40, "conclusion": "failure"})
        result = self.validate(controls=registry([earlier, run_row(self.config, control=True)]))
        self.assertEqual(result["control_run_id"], CONTROL_ID)

    def test_control_success_must_have_completed_before_execution_creation(self):
        for created, updated in (
            ("2026-12-20T12:11:00Z", "2026-12-20T12:12:00Z"),
            ("2026-12-20T12:00:00Z", "2026-12-20T12:10:01Z"),
            ("2026-12-20T12:06:00Z", "2026-12-20T12:05:00Z"),
        ):
            row = run_row(self.config, control=True)
            row.update({"created_at": created, "updated_at": updated})
            with self.subTest(created=created, updated=updated):
                self.refuses(controls=registry([row]))

    def test_execution_and_control_cannot_be_same_global_run(self):
        row = run_row(self.config, control=True)
        row["id"] = CURRENT_ID
        self.refuses(
            env={**self.env, "TARDIS_CONTROL_RUN": str(CURRENT_ID)},
            controls=registry([row]),
        )

    def test_registry_timestamps_are_required_and_parseable(self):
        for control in (False, True):
            for field in ("created_at", "updated_at"):
                for value in (None, 1, "invalid", "2026-12-20T12:00:00+08:00"):
                    row = run_row(self.config, control=control)
                    row[field] = value
                    with self.subTest(control=control, field=field, value=value):
                        self.refuses(**{"controls" if control else "executions": registry([row])})

    def test_completed_or_backward_current_run_cannot_be_admitted(self):
        for changes in (
            {"status": "completed", "conclusion": "failure"},
            {"status": "queued"},
            {"conclusion": "success"},
            {"updated_at": "2026-12-20T12:09:59Z"},
        ):
            row = run_row(self.config)
            row.update(changes)
            with self.subTest(changes=changes):
                self.refuses(executions=registry([row]))

    def test_frozen_config_and_public_recipient_are_readable_without_market_access(self):
        with patch.object(
            supervisor.urllib.request, "build_opener", side_effect=AssertionError("network")
        ):
            config = supervisor.load_config()
        self.assertEqual(config, self.config)

    def test_config_byte_change_refuses_instead_of_updating_pin(self):
        original = (ROOT / "research/spikes/tardis_sample/config.json").read_bytes()
        with tempfile.TemporaryDirectory() as name:
            config_path = Path(name) / "config.json"
            config_path.write_bytes(original + b"\n")
            with (
                patch.object(supervisor, "CONFIG", config_path),
                self.assertRaisesRegex(supervisor.AdmissionError, "CONFIG_PIN"),
            ):
                supervisor.load_config()

    def test_recipient_byte_change_refuses_before_any_private_data_exists(self):
        original = (ROOT / "research/spikes/tardis_sample/config.json").read_bytes()
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            config_path = root / "config.json"
            config_path.write_bytes(original)
            recipient = root / self.config["private_recipient"]
            recipient.parent.mkdir(parents=True)
            recipient.write_bytes(b"not-the-pinned-certificate\n")
            with (
                patch.object(supervisor, "CONFIG", config_path),
                patch.object(supervisor, "ROOT", root),
                self.assertRaisesRegex(supervisor.AdmissionError, "RECIPIENT_PIN"),
            ):
                supervisor.load_config()

    def test_rejected_wrapper_still_seals_evidence_without_network_or_worker(self):
        transport = SimpleNamespace(seal_evidence=Mock(return_value={"completed": True}))
        with (
            tempfile.TemporaryDirectory() as name,
            patch.dict(supervisor.os.environ, {"GITHUB_EVENT_NAME": "pull_request"}, clear=True),
            patch.object(supervisor.signal, "signal"),
            patch.object(supervisor.signal, "setitimer"),
            patch.object(supervisor, "_load", return_value=transport),
            patch.object(
                supervisor, "_registry", side_effect=AssertionError("network")
            ) as registry_get,
            patch.object(
                supervisor.subprocess, "Popen", side_effect=AssertionError("worker")
            ) as child,
            patch.object(
                supervisor.subprocess, "run", side_effect=AssertionError("process")
            ) as process,
        ):
            output = Path(name) / "owned"
            self.assertEqual(supervisor.execute(output), 2)
            summary = json.loads((output / "public/summary.json").read_bytes())
            self.assertFalse(summary["parent"]["worker_started"])
            self.assertEqual(summary["parent"]["status"], "REFUSED_OR_PARTIAL")
            transport.seal_evidence.assert_called_once()
            self.assertEqual(transport.seal_evidence.call_args.args[0], output / "private")
            self.assertTrue((output / "private/parent.json").is_file())
            registry_get.assert_not_called()
            child.assert_not_called()
            process.assert_not_called()

    def test_malformed_inspection_summary_cannot_bypass_partial_custody(self):
        malformed = b'{"synthetic_private_marker": invalid-json}\n'
        seal = Mock(return_value={"completed": True})
        with (
            tempfile.TemporaryDirectory() as name,
            patch.dict(supervisor.os.environ, {}, clear=True),
            patch.object(supervisor.signal, "signal"),
            patch.object(supervisor.signal, "setitimer"),
            patch.object(
                supervisor, "_registry", side_effect=AssertionError("network")
            ) as registry_get,
            patch.object(
                supervisor.subprocess, "Popen", side_effect=AssertionError("worker")
            ) as child,
        ):
            output = Path(name) / "owned"

            def load_transport(_name):
                (output / "private/inspection.json").write_bytes(malformed)
                return SimpleNamespace(seal_evidence=seal)

            with patch.object(supervisor, "_load", side_effect=load_transport):
                self.assertEqual(supervisor.execute(output, controls=True), 2)
            seal.assert_called_once()
            self.assertEqual(seal.call_args.args[0], output / "private")
            self.assertEqual((output / "private/inspection.json").read_bytes(), malformed)
            self.assertTrue((output / "private/synthetic.txt").is_file())
            public = (output / "public/summary.json").read_bytes()
            summary = json.loads(public)
            self.assertEqual(summary["status"], "PARTIAL")
            self.assertIs(summary["data_ready"], False)
            self.assertEqual(summary["parent"]["error"], "JSONDecodeError")
            self.assertNotIn(b"synthetic_private_marker", public)
            registry_get.assert_not_called()
            child.assert_not_called()

    def test_worker_launch_never_inherits_owner_credentials_or_private_key(self):
        transport = SimpleNamespace(seal_evidence=Mock(return_value={"completed": True}))
        env = {
            **self.env,
            "PATH": "/synthetic/bin",
            "GITHUB_TOKEN": "synthetic-github-secret",
            "BLIND_AGENT_API_KEY": "synthetic-model-secret",
            "AWS_SECRET_ACCESS_KEY": "synthetic-aws-secret",
            "TARDIS_API_KEY": "synthetic-provider-secret",
            "PRIVATE_KEY_PATH": "/synthetic/private-key.pem",
        }
        with (
            tempfile.TemporaryDirectory() as name,
            patch.dict(supervisor.os.environ, env, clear=True),
            patch.object(supervisor.signal, "signal"),
            patch.object(supervisor.signal, "setitimer"),
            patch.object(supervisor, "_load", return_value=transport),
            patch.object(supervisor, "_registry", side_effect=[self.executions, self.controls]),
            patch.object(
                supervisor.subprocess,
                "run",
                return_value=SimpleNamespace(stdout=(SOURCE + "\n").encode()),
            ),
            patch.object(
                supervisor.subprocess,
                "Popen",
                side_effect=RuntimeError("synthetic-startup-failure"),
            ) as launch,
        ):
            output = Path(name) / "owned"
            self.assertEqual(supervisor.execute(output), 2)
            launch.assert_called_once()
            self.assertEqual(
                launch.call_args.kwargs["env"],
                {"PATH": "/synthetic/bin", "LANG": "C.UTF-8", "TZ": "UTC"},
            )
            self.assertEqual(launch.call_args.args[0][1], "-I")
            self.assertIs(launch.call_args.kwargs["start_new_session"], True)
            self.assertEqual(launch.call_args.kwargs["stdin"], supervisor.subprocess.DEVNULL)
            transport.seal_evidence.assert_called_once()
            self.assertTrue((output / "private/admission.json").is_file())


if __name__ == "__main__":
    unittest.main()
