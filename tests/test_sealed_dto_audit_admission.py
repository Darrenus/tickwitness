"""Private admission tests: metadata and original synthetic bytes only."""

import copy
import hashlib
import importlib.util
import sys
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


def admission(mode="actual"):
    return {
        "schema": "tickwitness.sealed-dto-audit-admission/v1",
        "mode": mode,
        "contract_sha256": q.CONTRACT_SHA256,
        "public_source": "a" * 40,
        "harness_source": "b" * 40,
        "source_manifest_sha256": "c" * 64,
        "old_delivery_manifest_sha256": q.OLD_MANIFEST_SHA256,
        "input_profile": q.ACTUAL_PROFILE if mode == "actual" else q.SYNTHETIC_PROFILE,
        "inputs": copy.deepcopy(q.ACTUAL_INPUTS if mode == "actual" else q.SYNTHETIC_INPUTS),
        "control": {
            "run_id": 1,
            "cipher_sha256": "d" * 64,
            "ack_sha256": "e" * 64,
            "ack_verified": True,
        }
        if mode == "actual"
        else None,
        "credential_cutoff_utc": q.CUTOFF,
        "packet": {
            "commit": "f" * 40,
            "blob": "1" * 40,
            "path": "input.cms",
            "cipher_bytes": 100,
            "cipher_sha256": "2" * 64,
            "gzip_bytes": 90,
            "gzip_sha256": "3" * 64,
            "tar_bytes": 4096,
            "tar_sha256": "4" * 64,
            "manifest_bytes": 500,
            "manifest_sha256": "5" * 64,
        },
    }


def parse(value):
    raw = c.canonical(value).decode()
    return q.parse_admission(raw, hashlib.sha256(raw.encode()).hexdigest())


def environment(value):
    branch = "source-audit-run" if value["mode"] == "actual" else "source-audit-controls"
    return {
        "GITHUB_REPOSITORY": q.REPOSITORY,
        "GITHUB_ACTOR": "Darrenus",
        "GITHUB_TRIGGERING_ACTOR": "Darrenus",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/" + branch,
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_WORKFLOW_REF": q.REPOSITORY + "/" + q.WORKFLOW + "@refs/heads/" + branch,
        "TW_AUDIT_PRIVATE": "true",
        "GITHUB_SHA": value["harness_source"],
        "GITHUB_RUN_ID": "2",
        "TW_PACKET_COMMIT": value["packet"]["commit"],
    }


def row(identifier, branch, status="in_progress", conclusion=None):
    return {
        "id": identifier,
        "event": "workflow_dispatch",
        "head_branch": branch,
        "path": q.WORKFLOW,
        "repository": {"full_name": q.REPOSITORY, "private": True},
        "actor": {"login": "Darrenus"},
        "head_sha": "b" * 40,
        "run_attempt": 1,
        "status": status,
        "conclusion": conclusion,
        "created_at": "2026-12-26T20:00:00Z" if identifier == 1 else "2026-12-26T20:02:00Z",
        "updated_at": "2026-12-26T20:01:00Z" if identifier == 1 else "2026-12-26T20:03:00Z",
    }


def registry(*rows):
    return {"total_count": len(rows), "workflow_runs": list(rows)}


@pytest.mark.parametrize("mode", ["actual", "controls"])
def test_exact_metadata_admissions_and_distinct_source_harness(mode):
    value = admission(mode)
    assert parse(value) == value
    assert value["public_source"] != value["harness_source"]
    assert q.environment(value, environment(value)) == 2


@pytest.mark.parametrize(
    "key,value",
    [
        ("mode", "latest"),
        ("contract_sha256", "0" * 64),
        ("old_delivery_manifest_sha256", "0" * 64),
        ("credential_cutoff_utc", "2030-01-01T00:00:00Z"),
        ("input_profile", q.SYNTHETIC_PROFILE),
        ("public_source", "a" * 39),
        ("source_manifest_sha256", None),
        ("control", None),
    ],
)
def test_actual_closed_admission_refuses_drift(key, value):
    item = admission()
    item[key] = value
    with pytest.raises(c.AuditHarnessError):
        parse(item)


@pytest.mark.parametrize(
    "field,value",
    [
        ("bytes", True),
        ("bytes", 0),
        ("bytes", 16 * c.MIB + 1),
        ("sha256", "0" * 64),
    ],
)
def test_original_input_pins_cannot_be_overridden(field, value):
    item = admission()
    item["inputs"]["source-events.jsonl"][field] = value
    with pytest.raises(c.AuditHarnessError):
        parse(item)


@pytest.mark.parametrize(
    "field,value",
    [
        ("path", "../input.cms"),
        ("commit", "latest"),
        ("blob", "0" * 64),
        ("cipher_bytes", True),
        ("cipher_bytes", 32 * c.MIB + 1),
        ("manifest_bytes", 32769),
        ("tar_sha256", "INVALID"),
    ],
)
def test_packet_identity_limits_are_closed(field, value):
    item = admission()
    item["packet"][field] = value
    with pytest.raises(c.AuditHarnessError):
        parse(item)


def test_synthetic_controls_cannot_alias_actual_or_accept_arbitrary_fixture():
    item = admission("controls")
    item["inputs"] = copy.deepcopy(q.ACTUAL_INPUTS)
    with pytest.raises(c.AuditHarnessError, match="SYNTHETIC_PINS"):
        parse(item)
    item["inputs"] = copy.deepcopy(q.SYNTHETIC_INPUTS)
    item["inputs"]["source-events.jsonl"]["sha256"] = "0" * 64
    with pytest.raises(c.AuditHarnessError, match="SYNTHETIC_PINS"):
        parse(item)


@pytest.mark.parametrize("key", sorted(q.ADMISSION_FIELDS))
def test_missing_admission_keys_are_refused(key):
    item = admission()
    del item[key]
    with pytest.raises(c.AuditHarnessError):
        parse(item)


def test_extra_duplicate_and_float_inputs_do_not_reach_execution():
    item = admission()
    item["unrequested"] = "sensitive-marker"
    with pytest.raises(c.AuditHarnessError, match="ADMISSION_SHAPE"):
        parse(item)
    for raw in ('{"x":1,"x":2}', '{"x":1.2}', '{"x":NaN}'):
        with pytest.raises(c.AuditHarnessError):
            c.strict_json(raw)
    with pytest.raises(c.AuditHarnessError, match="ADMISSION_HASH"):
        q.parse_admission(c.canonical(admission()).decode(), "0" * 64)


@pytest.mark.parametrize(
    "key",
    [
        "GITHUB_REPOSITORY",
        "GITHUB_ACTOR",
        "GITHUB_TRIGGERING_ACTOR",
        "GITHUB_EVENT_NAME",
        "GITHUB_REF",
        "GITHUB_RUN_ATTEMPT",
        "GITHUB_WORKFLOW_REF",
        "TW_AUDIT_PRIVATE",
        "GITHUB_SHA",
        "GITHUB_RUN_ID",
        "TW_PACKET_COMMIT",
    ],
)
def test_environment_gates_fail_closed(key):
    item = admission()
    env = environment(item)
    env[key] = "untrusted"
    with pytest.raises(c.AuditHarnessError):
        q.environment(item, env)


def test_actual_registry_has_one_attempt_and_a_prior_same_harness_control():
    control = row(1, "source-audit-controls", "completed", "success")
    actual = row(2, "source-audit-run")
    result = q.validate_registries(admission(), 2, registry(control), registry(actual))
    assert result == {"control_rows": 1, "execution_rows": 1, "run_id": 2, "attempt": 1}


@pytest.mark.parametrize(
    "field,value",
    [
        ("head_sha", "a" * 40),
        ("run_attempt", 2),
        ("status", "queued"),
        ("conclusion", "failure"),
        ("id", True),
        ("head_branch", "other"),
    ],
)
def test_actual_registry_never_refunds_or_switches_current_attempt(field, value):
    actual = row(2, "source-audit-run")
    actual[field] = value
    with pytest.raises(c.AuditHarnessError):
        q.validate_registries(
            admission(),
            2,
            registry(row(1, "source-audit-controls", "completed", "success")),
            registry(actual),
        )


def test_incomplete_duplicate_consumed_registry_and_late_control_are_refused():
    control = row(1, "source-audit-controls", "completed", "success")
    current = row(2, "source-audit-run")
    for actuals in (
        {"total_count": 101, "workflow_runs": [current]},
        registry(current, current),
        registry(current, row(3, "source-audit-run")),
    ):
        with pytest.raises(c.AuditHarnessError):
            q.validate_registries(admission(), 2, registry(control), actuals)
    control["updated_at"] = "2026-12-26T20:04:00Z"
    with pytest.raises(c.AuditHarnessError, match="CONTROL_NOT_PRIOR"):
        q.validate_registries(admission(), 2, registry(control), registry(current))


def test_controls_registry_does_not_admit_an_actual_or_rerun():
    item = admission("controls")
    current = row(2, "source-audit-controls")
    assert q.validate_registries(item, 2, registry(current), registry())["execution_rows"] == 0
    with pytest.raises(c.AuditHarnessError):
        q.validate_registries(item, 2, registry(current), registry(row(3, "source-audit-run")))


def test_packet_manifest_has_no_self_or_enclosing_identity_reference():
    value = q.input_manifest(admission())
    assert set(value) == {
        "schema",
        "contract_sha256",
        "old_delivery_manifest_sha256",
        "source_v2_profile",
        "input_profile",
        "inputs",
    }
    assert value["inputs"] == q.ACTUAL_INPUTS
    assert value["contract_sha256"] == q.CONTRACT_SHA256
    assert not {"packet", "commit", "blob", "cipher_sha256", "manifest_sha256"} & set(value)


def test_broker_routes_are_exact_two_first_pages_and_have_no_redirect():
    assert len(q.ROUTES) == 2 and len(set(q.ROUTES)) == 2
    assert all(url.endswith("&per_page=100&page=1") for url in q.ROUTES)
    assert q.NoRedirect().redirect_request(None, None, 302, None, None, "https://untrusted") is None


def test_safe_error_never_includes_arbitrary_exception_body():
    assert q.safe_code(RuntimeError("key-and-payload-secret")) == "INTERNAL_FAILURE"
    assert str(c.AuditHarnessError("key-and-payload-secret")) == "INTERNAL_FAILURE"


def test_original_synthetic_files_match_fixed_pins_without_runtime_generation():
    for name, pin in q.SYNTHETIC_INPUTS.items():
        raw = (ROOT / "research/spikes/source_dto_audit" / ("synthetic-" + name)).read_bytes()
        assert len(raw) == pin["bytes"]
        assert hashlib.sha256(raw).hexdigest() == pin["sha256"]
        assert raw.endswith(b"\n")
