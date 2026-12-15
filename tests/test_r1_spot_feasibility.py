"""Pure stdlib mocked controls: no native imports, engine calls, network or research."""

import builtins
import copy
import importlib.util
import signal
import subprocess
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40


def load_script(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


supervisor = load_script("r1_spot_supervisor_controls", "scripts/qualify_spot_feasibility.py")


def environment(temporary=None):
    return {
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REPOSITORY": "Darrenus/tickwitness",
        "GITHUB_ACTOR": "Darrenus",
        "GITHUB_REF": "refs/heads/codex/r1-feasibility",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_SHA": SHA,
        "GITHUB_RUN_ID": "100",
        "RUNNER_TEMP": str(temporary) if temporary is not None else "/unused-context-temp",
        "GITHUB_TOKEN": "synthetic-control-placeholder",
        "AWS_SECRET_ACCESS_KEY": "not-in-child",
    }


def run_row(native=True):
    return {
        "id": 100 if native else 98,
        "run_number": 17 if native else 16,
        "run_attempt": 1,
        "workflow_id": 7,
        "path": ".github/workflows/docs.yml",
        "head_sha": SHA,
        "head_branch": supervisor.BRANCH if native else supervisor.CONTROL_BRANCH,
        "event": "workflow_dispatch",
        "actor": {"login": "Darrenus"},
        "status": "in_progress" if native else "completed",
        "conclusion": None if native else "success",
        "created_at": "2026-12-15T00:00:01Z" if native else "2026-12-15T00:00:00Z",
        "updated_at": "2026-12-15T00:00:01Z" if native else "2026-12-15T00:00:00Z",
    }


def registry(rows):
    return supervisor.canonical({"total_count": len(rows), "workflow_runs": rows})


def balance(btc, usdt):
    return {
        "BTC": {"total": btc, "free": btc, "locked": "0"},
        "USDT": {"total": usdt, "free": usdt, "locked": "0"},
    }


def result_document(hypothesis="Q"):
    cases = []
    for name, usdt in (("C01", "10"), ("C02", "0.50")):
        cases.append(
            {
                "id": name,
                "counters": {k: 1 for k in supervisor.COUNTERS},
                "before": balance("1", usdt),
                "after": balance("1", usdt),
                "quotes": [1_000_000_000, 2_000_000_000, 3_000_000_000],
                "submitted": True,
                "order_id": name + "-actual-id",
                "events": [],
                "fills": [],
                "hypotheses": None,
                "status": "PASS",
            }
        )
    first, second = cases
    first["after"] = balance("1.01", "8.99") if hypothesis == "Q" else balance("1.0099", "9")
    first["hypotheses"] = {"Q": hypothesis == "Q", "B": hypothesis == "B"}
    first["fills"] = [
        {
            "order_id": first["order_id"],
            "trade_id": "actual-fill-id",
            "price": "100",
            "quantity": "0.01",
            "commission": "0.01" if hypothesis == "Q" else "0.0001",
            "commission_currency": "USDT" if hypothesis == "Q" else "BTC",
            "liquidity": "TAKER",
            "ts_event": 1_000_000_000,
            "ts_init": 1_000_000_000,
        }
    ]
    first["events"] = [
        {
            "kind": "OrderFilled",
            "event_id": "actual-filled-event-id",
            "order_id": first["order_id"],
            "ts_event": 1_000_000_000,
            "ts_init": 1_000_000_000,
            "reason": None,
        }
    ]
    second["events"] = [
        {
            "kind": "OrderDenied",
            "event_id": "actual-denial-id",
            "order_id": second["order_id"],
            "ts_event": 1_000_000_000,
            "ts_init": 1_000_000_000,
            "reason": "NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, balance_impact=-1.01 USDT",
        }
    ]
    return {
        "kind": "spot_cash_probe_result_v1",
        "schema_version": 1,
        "admission_id": supervisor.ADMISSION_ID,
        "source_sha": SHA,
        "config_sha256": supervisor.digest(supervisor.canonical(supervisor.CONFIG)),
        "native_version": "1.231.0",
        "process": {
            "pid": 4321,
            "parent_pid": supervisor.os.getpid(),
            "process_group": 4321,
            "session_id": 4321,
        },
        "environment": {"python": "3.12", "platform": "linux", "machine": "test"},
        "resources": {
            "cpu": [30, 30],
            "address_space": [8 * 1024**3] * 2,
            "file": [4 * 1024**2] * 2,
            "core": [0, 0],
            "threads": supervisor.THREADS,
        },
        "precision": {"BTC": 8, "USDT": 8},
        "money": [
            {"input": value, "value": "0", "error": None}
            for value in ("0.0000000049", "0.0000000050", "0.0000000051", "0.0000000150")
        ],
        "counters": {k: 2 for k in supervisor.COUNTERS},
        "cases": cases,
        "error": None,
        "synthetic_probe": "PASS",
    }


def progress_document(document):
    rows = []
    counters = {key: 0 for key in supervisor.COUNTERS}
    for phase, observation in (
        ("worker_initialized", None),
        ("native_import_returned", None),
        ("money_observed", document["money"]),
    ):
        rows.append(
            {"phase": phase, "case": None, "counters": dict(counters), "observation": observation}
        )
    for case in document["cases"]:
        for phase, key in (
            ("engine_construction_intent", "construct_intents"),
            ("engine_construction_returned", "construct_returns"),
            ("engine_run_intent", "run_intents"),
            ("submit_intent", "submit_intents"),
            ("submit_returned", "submit_returns"),
            ("engine_run_returned", "run_returns"),
        ):
            counters[key] += 1
            rows.append(
                {
                    "phase": phase,
                    "case": case["id"],
                    "counters": dict(counters),
                    "observation": None,
                }
            )
        rows.append(
            {
                "phase": "case_observed",
                "case": case["id"],
                "counters": dict(counters),
                "observation": case,
            }
        )
    return rows


class Controls(unittest.TestCase):
    def ctx(self):
        return supervisor.context(environment())

    def admit(self, root):
        with patch.object(
            supervisor,
            "fetch_registry",
            side_effect=lambda branch, _token: registry([run_row(branch == supervisor.BRANCH)]),
        ) as fetch:
            value = supervisor.admit(root, environment(root.parent))
        self.assertEqual(fetch.call_count, 2)
        return value

    def validate(self, document):
        return supervisor.validate_result(
            document, SHA, supervisor.digest(supervisor.canonical(supervisor.CONFIG))
        )

    def test_controls_imports_do_not_initiate_native_imports(self):
        actual = builtins.__import__

        def guard(name, *args, **kwargs):
            if name.startswith("nautilus_trader"):
                raise AssertionError("Controls attempted a native import")
            return actual(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=guard):
            pure = load_script("r1_spot_pure_import_control", "scripts/qualify_spot_feasibility.py")
            worker = load_script(
                "r1_spot_worker_import_control", "research/spikes/spot_cash/probe.py"
            )
            self.assertEqual(pure.CONFIG, worker.CONFIG)
            self.assertEqual(pure.context(environment())["source_sha"], SHA)

    def test_wrong_context_refuses_before_network_output_or_child(self):
        mutations = {
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_REPOSITORY": "other/repo",
            "GITHUB_ACTOR": "other",
            "GITHUB_REF": "refs/heads/codex/r1-feasibility-controls",
            "GITHUB_RUN_ATTEMPT": "2",
            "GITHUB_SHA": "bad",
            "GITHUB_RUN_ID": "0",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for key, value in mutations.items():
                with self.subTest(key=key):
                    changed = environment()
                    changed[key] = value
                    out = Path(tmp).resolve() / key
                    with (
                        patch.object(supervisor, "fetch_registry") as fetch,
                        patch.object(supervisor.subprocess, "Popen") as child,
                        self.assertRaises(supervisor.Refusal),
                    ):
                        supervisor.admit(out, changed)
                    self.assertFalse(out.exists())
                    fetch.assert_not_called()
                    child.assert_not_called()

    def test_complete_earliest_same_source_control_and_later_dispatch(self):
        proof = supervisor.select_admission(
            registry([run_row()]), registry([run_row(False)]), self.ctx()
        )
        self.assertEqual(proof["native"]["id"], 100)
        control = run_row(False)
        control["run_attempt"] = 3
        later = run_row()
        later.update(id=101, run_number=18, created_at="2026-12-15T00:00:02Z")
        self.assertEqual(
            supervisor.select_admission(
                registry([later, run_row()]), registry([control]), self.ctx()
            )["controls"]["run_attempt"],
            3,
        )

    def test_prior_cancelled_failed_or_other_source_dispatch_consumes_admission(self):
        for conclusion in ("failure", "cancelled", None):
            with self.subTest(conclusion=conclusion):
                prior = run_row()
                prior.update(
                    id=99,
                    run_number=15,
                    head_sha="b" * 40,
                    conclusion=conclusion,
                    created_at="2026-12-14T23:59:59Z",
                )
                with self.assertRaises(supervisor.Refusal):
                    supervisor.select_admission(
                        registry([run_row(), prior]), registry([run_row(False)]), self.ctx()
                    )

    def test_incomplete_duplicate_mismatched_and_ambiguous_registry_refused(self):
        for mutation in (
            "count",
            "extra",
            "duplicate",
            "attempt",
            "path",
            "sha",
            "actor",
            "bool",
            "chronology",
        ):
            with self.subTest(mutation=mutation):
                native = {"total_count": 1, "workflow_runs": [run_row()]}
                row = native["workflow_runs"][0]
                if mutation == "count":
                    native["total_count"] = 2
                elif mutation == "extra":
                    native["unknown"] = True
                elif mutation == "duplicate":
                    native["workflow_runs"].append(copy.deepcopy(row))
                    native["total_count"] = 2
                elif mutation == "attempt":
                    row["run_attempt"] = 2
                elif mutation == "path":
                    row["path"] = ".github/workflows/engineering.yml"
                elif mutation == "sha":
                    row["head_sha"] = "b" * 40
                elif mutation == "actor":
                    row["actor"]["login"] = "other"
                elif mutation == "bool":
                    row["id"] = True
                else:
                    later = copy.deepcopy(row)
                    later.update(id=99, run_number=18, created_at="2026-12-15T00:00:02Z")
                    native["workflow_runs"].append(later)
                    native["total_count"] = 2
                with self.assertRaises(supervisor.Refusal):
                    supervisor.select_admission(
                        supervisor.canonical(native), registry([run_row(False)]), self.ctx()
                    )

    def test_control_must_be_real_owner_same_sha_manual_completed_success(self):
        for field, value in (
            ("status", "in_progress"),
            ("conclusion", "failure"),
            ("head_sha", "b" * 40),
            ("event", "push"),
            ("workflow_id", 8),
            ("updated_at", "2026-12-15T00:00:02Z"),
        ):
            with self.subTest(field=field):
                row = run_row(False)
                row[field] = value
                with self.assertRaises(supervisor.Refusal):
                    supervisor.select_admission(registry([run_row()]), registry([row]), self.ctx())
        row = run_row(False)
        row["actor"]["login"] = "other"
        with self.assertRaises(supervisor.Refusal):
            supervisor.select_admission(registry([run_row()]), registry([row]), self.ctx())

    def test_http_one_request_fixed_host_timeout_and_no_pagination_or_oversize(self):
        for failure in (None, "next", "size", "http"):
            with self.subTest(failure=failure):
                headers = Message()
                if failure == "next":
                    headers["Link"] = '<https://api.github.com/next>; rel="next"'
                response = MagicMock()
                response.status = 200
                response.headers = headers
                response.read.return_value = (
                    b"x" * (supervisor.MIB + 1) if failure == "size" else registry([run_row()])
                )
                response.__enter__ = Mock(return_value=response)
                response.__exit__ = Mock(return_value=False)
                opener = Mock()

                def open_response(request, timeout, response=response, failure=failure):
                    self.assertEqual(timeout, 10)
                    self.assertTrue(
                        request.full_url.startswith(
                            "https://api.github.com/repos/Darrenus/tickwitness/"
                            "actions/workflows/docs.yml/runs?"
                        )
                    )
                    response.geturl.return_value = request.full_url
                    if failure == "http":
                        raise supervisor.urllib.error.URLError("controlled")
                    return response

                opener.open.side_effect = open_response
                with patch.object(supervisor.urllib.request, "build_opener", return_value=opener):
                    if failure is None:
                        supervisor.fetch_registry(supervisor.BRANCH, "synthetic")
                    else:
                        with self.assertRaises(supervisor.Refusal):
                            supervisor.fetch_registry(supervisor.BRANCH, "synthetic")
                self.assertEqual(opener.open.call_count, 1)

    def test_admission_is_create_once_reserves_both_cases_and_never_stores_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp).resolve() / "r1-spot-feasibility-100"
            admission = self.admit(out)
            self.assertEqual(admission["reserved_cases"], ["C01", "C02"])
            self.assertEqual(admission["reserved_engine_runs"], 2)
            self.assertNotIn(
                b"synthetic-control-placeholder", b"".join(p.read_bytes() for p in out.iterdir())
            )
            with (
                patch.object(supervisor, "fetch_registry") as fetch,
                self.assertRaises(FileExistsError),
            ):
                supervisor.admit(out, environment(out.parent))
            fetch.assert_not_called()

    def test_same_dispatch_cannot_gain_cases_by_changing_output_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            temporary = Path(tmp).resolve()
            original = temporary / "r1-spot-feasibility-100"
            self.admit(original)
            changed = temporary / "another-root"
            with (
                patch.object(supervisor, "fetch_registry") as fetch,
                patch.object(supervisor.subprocess, "Popen") as child,
            ):
                with self.assertRaises(supervisor.Refusal):
                    supervisor.admit(changed, environment(temporary))
                with self.assertRaises(supervisor.Refusal):
                    supervisor.run_probe(
                        changed, Path("/fixed/pinned/python"), environment(temporary)
                    )
            self.assertFalse(changed.exists())
            fetch.assert_not_called()
            child.assert_not_called()

    def test_both_preregistered_fee_hypotheses_and_money_observations(self):
        for hypothesis in ("Q", "B"):
            with self.subTest(hypothesis=hypothesis):
                document = result_document(hypothesis)
                self.assertEqual(self.validate(document), "PASS")
                self.assertEqual(document["cases"][0]["hypotheses"][hypothesis], True)
                other = "B" if hypothesis == "Q" else "Q"
                self.assertEqual(document["cases"][0]["hypotheses"][other], False)
        document = result_document()
        document["money"][0].update(value=None, error="ValueError: controlled rounding rejection")
        self.assertEqual(self.validate(document), "PASS")

    def test_funding_reason_is_not_missing_instrument_quote_or_generic_rejection(self):
        worker = load_script("r1_spot_worker_funding_control", "research/spikes/spot_cash/probe.py")
        for reason in (
            "USDT missing quote",
            "invalid size balance USDT insufficient",
            "insufficient BTC balance for BTCUSDTFIXTURE.SIM",
            "insufficient BTC balance; available USDT balance 0.50",
            "NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 BTC, balance_impact=-1.01 USDT",
            "NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, balance_impact=-1.01 BTC",
            "NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, balance_impact=1.01 USDT",
            "CUM_NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, cum_notional=-1.01 USDT",
            "NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, cum_notional=1.01 USDT",
            "CUM_NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, balance_impact=-1.01 USDT",
            "NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, balance_impact=-1.01 USDT extra",
            (
                "NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, "
                "balance_impact=-1.01 USDT, balance_impact=-2 BTC"
            ),
            "Rejected",
            "USDT balance unchanged",
        ):
            with self.subTest(reason=reason):
                self.assertFalse(supervisor.funding_reason(reason))
                self.assertFalse(worker.funding_reason(reason))
                document = result_document()
                document["cases"][1]["events"][0]["reason"] = reason
                with self.assertRaises(supervisor.Refusal):
                    self.validate(document)
        self.assertTrue(
            supervisor.funding_reason(
                "CUM_NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.50 USDT, cum_notional=1.01 USDT"
            )
        )

    def test_unknown_fields_false_success_counter_and_balance_mutants_refused(self):
        for mutation in (
            "top",
            "case",
            "fill",
            "precision",
            "hypothesis",
            "global_bool",
            "counter",
            "duplicate",
            "third_fee",
            "zero_fee",
            "partial",
            "price",
            "lock",
            "native",
            "source",
            "money",
            "resource_bool",
            "no_event",
            "short_quotes",
        ):
            with self.subTest(mutation=mutation):
                document = result_document()
                case = document["cases"][0]
                if mutation == "top":
                    document["unknown"] = True
                elif mutation == "case":
                    case["unknown"] = True
                elif mutation == "fill":
                    case["fills"][0]["unknown"] = True
                elif mutation == "precision":
                    document["precision"]["unknown"] = 8
                elif mutation == "hypothesis":
                    case["hypotheses"] = {"Q": False, "B": True}
                elif mutation == "global_bool":
                    document["counters"]["run_returns"] = True
                elif mutation == "counter":
                    case["counters"]["run_intents"] = 3
                elif mutation == "duplicate":
                    document["cases"][1] = copy.deepcopy(case)
                elif mutation == "third_fee":
                    case["fills"][0]["commission_currency"] = "OTHER"
                elif mutation == "zero_fee":
                    case["fills"][0]["commission"] = "0"
                elif mutation == "partial":
                    case["fills"][0]["quantity"] = "0.005"
                elif mutation == "price":
                    case["fills"][0]["price"] = "99"
                elif mutation == "lock":
                    case["after"]["USDT"].update(free="8.98", locked="0.01")
                elif mutation == "native":
                    document["native_version"] = "2.0.0"
                elif mutation == "source":
                    document["source_sha"] = "b" * 40
                elif mutation == "money":
                    document["money"][0]["input"] = "1"
                elif mutation == "no_event":
                    case["events"] = []
                elif mutation == "short_quotes":
                    case["quotes"] = [1_000_000_000]
                else:
                    document["resources"]["core"] = [False, False]
                with self.assertRaises(supervisor.Refusal):
                    self.validate(document)

    def test_pass_requires_complete_progress_and_matching_call_counters(self):
        document = result_document()
        rows = progress_document(document)
        supervisor.validate_progress(rows, document)
        self.assertEqual(len(rows), 17)
        for mutation in ("missing", "empty", "phase", "counter", "bool", "observation", "unknown"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(rows)
                if mutation == "missing":
                    changed.pop(5)
                elif mutation == "empty":
                    changed = []
                elif mutation == "phase":
                    changed[5]["phase"] = "case_observed"
                elif mutation == "counter":
                    changed[5]["counters"]["run_returns"] = 1
                elif mutation == "bool":
                    changed[0]["counters"]["run_returns"] = False
                elif mutation == "observation":
                    changed[-1]["observation"]["before"]["USDT"]["total"] = "10"
                else:
                    changed[0]["unknown"] = True
                with self.assertRaises(supervisor.Refusal):
                    supervisor.validate_progress(changed, document)

    def test_worker_c01_checks_all_observations_before_allowing_c02(self):
        worker = load_script("r1_spot_worker_case_control", "research/spikes/spot_cash/probe.py")
        case = result_document()["cases"][0]
        self.assertTrue(worker.completed_case(case))
        self.assertEqual(worker.hypotheses(case), {"Q": True, "B": False})
        for mutation in ("start", "quotes", "event_id", "event_time", "counter", "lock"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(case)
                if mutation == "start":
                    changed["before"]["USDT"]["total"] = "11"
                elif mutation == "quotes":
                    changed["quotes"].pop()
                elif mutation == "event_id":
                    changed["events"][0]["event_id"] = ""
                elif mutation == "event_time":
                    changed["events"][0]["ts_event"] = 4_000_000_000
                elif mutation == "counter":
                    changed["counters"]["run_returns"] = 0
                else:
                    changed["after"]["USDT"]["locked"] = "0.01"
                self.assertFalse(worker.completed_case(changed))
                self.assertEqual(worker.hypotheses(changed), {"Q": False, "B": False})

    def test_partial_failure_preserves_unknown_and_cannot_execute_second_case(self):
        document = result_document()
        for case in document["cases"]:
            case.update(
                before=None,
                after=None,
                quotes=[],
                submitted=False,
                order_id=None,
                events=[],
                fills=[],
                hypotheses=None,
                status="NOT_RUN",
            )
            case["counters"] = {k: 0 for k in supervisor.COUNTERS}
        first = document["cases"][0]
        first["status"] = "UNKNOWN"
        first["counters"].update(construct_intents=1, construct_returns=1, run_intents=1)
        document["counters"] = dict(first["counters"])
        document.update(
            precision=None,
            money=[],
            error={"phase": "C01", "type": "RuntimeError", "message": "controlled"},
            synthetic_probe="FAIL",
        )
        self.assertEqual(self.validate(document), "FAIL")
        document["cases"][1]["counters"]["construct_intents"] = 1
        document["counters"]["construct_intents"] += 1
        with self.assertRaises(supervisor.Refusal):
            self.validate(document)

    def execute_mock(self, root, mode="pass", interrupt=None, termination_facts=None):
        self.admit(root)
        process = SimpleNamespace(
            pid=4321, poll=Mock(return_value=None if interrupt else 0), wait=Mock(return_value=0)
        )
        original_inventory = supervisor.inventory
        raised = False

        def inventory_once(out):
            nonlocal raised
            if interrupt is not None and (out / "launch.json").exists() and not raised:
                raised = True
                raise interrupt
            return original_inventory(out)

        def spawn(argv, **kwargs):
            self.assertEqual(argv[1:3], ["-I", "-B"])
            self.assertEqual(argv[3], str(supervisor.worker_path()))
            self.assertTrue(kwargs["start_new_session"])
            self.assertTrue(kwargs["close_fds"])
            self.assertIs(kwargs["preexec_fn"], supervisor.child_limits)
            self.assertEqual(kwargs["env"], supervisor.child_environment())
            self.assertFalse(set(kwargs["env"]) & {"GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "HOME"})
            if mode == "startup":
                raise OSError("Controlled uncertain startup")
            if mode == "pass":
                document = result_document()
                (root / "progress.jsonl").write_bytes(
                    b"".join(
                        supervisor.canonical(row) + b"\n" for row in progress_document(document)
                    )
                )
                (root / "result.json").write_bytes(supervisor.canonical(document))
            else:
                (root / "progress.jsonl").write_bytes(b'{"phase":"engine_run_intent"}\n')
            if mode == "partial":
                (root / "result.json").write_bytes(b'{"unfinished":')
            return process

        termination = (
            termination_facts
            if termination_facts is not None
            else {"kill_attempted": True, "process_reaped": True, "group_absent": True}
        )
        with (
            patch.object(supervisor.subprocess, "Popen", side_effect=spawn) as popen,
            patch.object(supervisor, "terminate_group", return_value=termination) as terminate,
            patch.object(supervisor, "inventory", side_effect=inventory_once),
            patch.object(supervisor.signal, "signal"),
            patch.object(supervisor.signal, "setitimer") as timer,
            patch.object(supervisor.sys, "platform", "linux"),
        ):
            summary = supervisor.run_probe(
                root, Path("/fixed/pinned/python"), environment(root.parent)
            )
        self.assertEqual(popen.call_count, 1)
        self.assertEqual(terminate.call_count, 1)
        self.assertTrue((root / "launch.json").exists())
        self.assertEqual(summary["overall"], "NO_GO_REAL_SOURCE")
        self.assertFalse(summary["product_spot_profile_ready"])
        self.assertGreater(timer.call_args_list[0].args[1], 0)
        self.assertLessEqual(timer.call_args_list[0].args[1], 60)
        with (
            patch.object(supervisor.subprocess, "Popen") as second,
            self.assertRaises(supervisor.Refusal),
        ):
            supervisor.run_probe(root, Path("/fixed/pinned/python"), environment(root.parent))
        second.assert_not_called()
        return summary

    def test_supervisor_one_child_clean_environment_and_fixed_no_go_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self.execute_mock(Path(tmp).resolve() / "r1-spot-feasibility-100")
            self.assertEqual(summary["synthetic_probe"], "PASS")
            self.assertTrue(summary["result_validated"])

    def test_startup_missing_or_partial_output_is_unknown_without_retry(self):
        for mode in ("startup", "missing", "partial"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                summary = self.execute_mock(
                    Path(tmp).resolve() / "r1-spot-feasibility-100", mode=mode
                )
                self.assertEqual(summary["synthetic_probe"], "UNKNOWN")
                self.assertFalse(summary["result_validated"])
                self.assertFalse(summary["native_call_started_from_intent"])

    def test_timeout_sigterm_sigint_and_unexpected_error_always_cleanup_group(self):
        failures = (
            supervisor.DeadlineExpired(),
            supervisor.Interrupted(signal.SIGTERM),
            supervisor.Interrupted(signal.SIGINT),
            RuntimeError("Controlled parent failure"),
        )
        for failure in failures:
            with self.subTest(type=type(failure).__name__), tempfile.TemporaryDirectory() as tmp:
                summary = self.execute_mock(
                    Path(tmp).resolve() / "r1-spot-feasibility-100",
                    mode="missing",
                    interrupt=failure,
                )
                self.assertEqual(summary["synthetic_probe"], "UNKNOWN")
                self.assertTrue(summary["termination"]["group_absent"])
                self.assertFalse(summary["output_collection_completed_within_window"])
                self.assertIn(
                    b"engine_run_intent",
                    (Path(tmp).resolve() / "r1-spot-feasibility-100/progress.jsonl").read_bytes(),
                )

    def test_terminate_group_reaps_and_confirms_absence_within_shared_deadline(self):
        process = SimpleNamespace(pid=4321, wait=Mock(return_value=-signal.SIGKILL))
        with (
            patch.object(supervisor.os, "killpg", side_effect=[None, ProcessLookupError()]) as kill,
            patch.object(supervisor.time, "monotonic", side_effect=[100.0, 100.25, 100.5]),
        ):
            facts = supervisor.terminate_group(process)
        self.assertEqual(kill.call_args_list, [call(4321, signal.SIGKILL), call(4321, 0)])
        process.wait.assert_called_once_with(timeout=1.75)
        self.assertEqual(
            facts,
            {
                "kill_attempted": True,
                "process_reaped": True,
                "group_absent": True,
                "exit_code": -signal.SIGKILL,
            },
        )

    def test_terminate_group_timeout_does_not_restart_the_two_second_window(self):
        process = SimpleNamespace(
            pid=4321, wait=Mock(side_effect=subprocess.TimeoutExpired("fixed", 1.8))
        )
        with (
            patch.object(supervisor.os, "killpg") as kill,
            patch.object(
                supervisor.time, "monotonic", side_effect=[10.0, 10.2, 11.9, 11.99, 12.0]
            ) as clock,
            patch.object(supervisor.time, "sleep") as sleep,
        ):
            facts = supervisor.terminate_group(process)
        self.assertEqual(kill.call_args_list, [call(4321, signal.SIGKILL), call(4321, 0)])
        timeout = process.wait.call_args.kwargs["timeout"]
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, 2)
        self.assertEqual(clock.call_count, 5)
        self.assertLessEqual(sleep.call_args.args[0], 0.02)
        self.assertFalse(facts["process_reaped"])
        self.assertFalse(facts["group_absent"])
        self.assertIsNone(facts["exit_code"])

    def test_terminate_group_no_pid_or_kill_permission_keeps_confirmation_unknown(self):
        with patch.object(supervisor.os, "killpg") as kill:
            absent = supervisor.terminate_group(None)
        kill.assert_not_called()
        self.assertIsNone(absent["group_absent"])
        process = SimpleNamespace(pid=4321, wait=Mock())
        with patch.object(
            supervisor.os, "killpg", side_effect=PermissionError("controlled")
        ) as kill:
            denied = supervisor.terminate_group(process)
        kill.assert_called_once_with(4321, signal.SIGKILL)
        process.wait.assert_not_called()
        self.assertTrue(denied["kill_attempted"])
        self.assertFalse(denied["process_reaped"])
        self.assertIsNone(denied["group_absent"])

    def test_unconfirmed_cleanup_cannot_produce_a_pass(self):
        for reaped, absent in ((False, True), (True, False), (False, None)):
            with self.subTest(reaped=reaped, absent=absent), tempfile.TemporaryDirectory() as tmp:
                summary = self.execute_mock(
                    Path(tmp).resolve() / "r1-spot-feasibility-100",
                    termination_facts={
                        "kill_attempted": True,
                        "process_reaped": reaped,
                        "group_absent": absent,
                        "exit_code": None,
                    },
                )
                self.assertEqual(summary["synthetic_probe"], "UNKNOWN")
                self.assertTrue(summary["result_validated"])
                self.assertEqual(summary["overall"], "NO_GO_REAL_SOURCE")

    def test_managed_file_types_and_bounds_refuse_unknown_or_oversize(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "unknown.bin").write_bytes(b"x")
            with self.assertRaises(supervisor.Refusal):
                supervisor.inventory(root)
            (root / "unknown.bin").unlink()
            (root / "stdout.txt").write_bytes(b"x" * (4 * supervisor.MIB + 1))
            with self.assertRaises(supervisor.Refusal):
                supervisor.inventory(root)
            (root / "stdout.txt").unlink()
            (root / "stdout.txt").symlink_to(root / "outside")
            with self.assertRaises(OSError):
                supervisor.inventory(root)

    def test_strict_json_refuses_duplicate_extra_numbers_and_partial(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1.0}', b'{"x":'):
            with self.subTest(raw=raw), self.assertRaises(supervisor.Refusal):
                supervisor.strict_json(raw)

    def test_resource_configuration_is_exact_and_no_live_limits_are_set(self):
        with patch.object(supervisor.resource, "setrlimit") as setlimit:
            supervisor.child_limits()
        self.assertEqual(setlimit.call_count, 4)
        self.assertEqual(setlimit.call_args_list[0].args[1], (30, 30))
        self.assertEqual(setlimit.call_args_list[1].args[1], (8 * 1024**3, 8 * 1024**3))
        self.assertEqual(
            setlimit.call_args_list[2].args[1], (4 * supervisor.MIB, 4 * supervisor.MIB)
        )
        self.assertEqual(setlimit.call_args_list[3].args[1], (0, 0))


if __name__ == "__main__":
    unittest.main()
