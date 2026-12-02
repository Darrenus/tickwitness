"""Check actual Actions duties without executing a policy or qualification."""

import copy
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/restricted-reference.yml"
ARCHIVE = ROOT / "research/security/legacy-restricted-reference-workflow.yml"
ARCHIVE_SHA256 = "62ecc59bc6d246d0133bde195912ac0dd80a127b4c2d8830e9d1d88cdde089e2"
TEST_FILES = (
    "tests/test_reference_policy.py",
    "tests/test_restricted_reference_qualification.py",
    "tests/test_restricted_reference_diagnostics.py",
    "tests/test_ec2_reference_policy.py",
    "tests/test_ec2_reference_qualification_v3.py",
    "tests/test_reference_ci.py",
    "tests/test_reference_ci_report.py",
)
PYTEST_COMMAND = " ".join(
    [
        "uv",
        "run",
        "--locked",
        "pytest",
        "-q",
        *TEST_FILES,
        "--junitxml=/tmp/reference-contracts.xml",
    ]
)
REPORT_COMMAND = (
    "/usr/bin/python3 -I scripts/report_reference_contracts.py "
    "--junit /tmp/reference-contracts.xml --output /tmp/reference-contracts.json "
    '--source-revision "${{ github.sha }}" '
    '--run-id "${{ github.run_id }}" --run-attempt "${{ github.run_attempt }}"'
)


def workflow():
    return json.loads(WORKFLOW.read_bytes())


def assert_regression_boundary(document):
    """Reject extra execution or implicit authority in the actual configuration."""
    assert set(document) == {"name", "on", "permissions", "concurrency", "jobs"}
    assert document["name"] == "Reference contract regressions"
    assert document["on"] == {
        "push": {"branches": ["main"]},
        "pull_request": {},
        "workflow_dispatch": {},
    }
    assert document["permissions"] == {"contents": "read"}
    assert document["concurrency"] == {
        "group": "reference-contracts-${{ github.ref }}",
        "cancel-in-progress": True,
    }
    assert set(document["jobs"]) == {"reference-contracts"}
    job = document["jobs"]["reference-contracts"]
    assert set(job) == {"runs-on", "timeout-minutes", "steps"}
    assert job["runs-on"] == "ubuntu-24.04" and job["timeout-minutes"] == 10
    steps = job["steps"]
    assert len(steps) == 6
    checkout, interpreter, install, tests, report, upload = steps
    assert set(checkout) == {"name", "uses", "with"}
    assert checkout["uses"] == "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
    assert checkout["with"] == {"persist-credentials": False}
    assert set(interpreter) == {"name", "uses", "with"}
    assert interpreter["uses"] == "astral-sh/setup-uv@07a047e608db84b3d8c06cd9a7c7dcc9c355c18e"
    assert interpreter["with"] == {
        "version": "0.12.13",
        "python-version": "3.12",
        "enable-cache": True,
    }
    assert set(install) == {"name", "run"} and install["run"] == "uv sync --locked"
    assert set(tests) == {"name", "id", "env", "run"}
    assert tests["id"] == "regressions"
    assert tests["env"] == {
        "PYTHONPATH": "tests:tests/application:tests/domain:tests/infrastructure:tests/integration"
    }
    assert tests["run"] == PYTEST_COMMAND
    assert set(report) == {"name", "id", "if", "run"}
    assert report["id"] == "report" and report["if"] == "always()"
    assert report["run"] == REPORT_COMMAND
    assert set(upload) == {"name", "if", "uses", "with"}
    assert upload["if"] == "always()"
    assert upload["uses"] == "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
    assert upload["with"] == {
        "name": "reference-contracts-${{ github.sha }}-${{ github.run_attempt }}",
        "path": "/tmp/reference-contracts.xml\n/tmp/reference-contracts.json",
        "if-no-files-found": "error",
        "retention-days": 30,
    }
    assert all(isinstance(step["name"], str) and step["name"] for step in steps)


def test_actual_json_workflow_is_only_nonprivileged_contract_regression():
    assert_regression_boundary(workflow())


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("permissions",), "write-all"),
        (("env",), {"BASH_ENV": "/tmp/injected"}),
        (("on", "workflow_dispatch"), {"inputs": {"qualify": {"default": True}}}),
        (("jobs", "reference-contracts", "runs-on"), "self-hosted"),
        (("jobs", "reference-contracts", "timeout-minutes"), 20),
        (("jobs", "reference-contracts", "permissions"), {"contents": "write"}),
        (("jobs", "reference-contracts", "container"), "unreviewed:latest"),
        (("jobs", "reference-contracts", "steps", 0, "uses"), "actions/checkout@main"),
        (("jobs", "reference-contracts", "steps", 3, "continue-on-error"), True),
        (("jobs", "reference-contracts", "steps", 3, "if"), "false"),
        (("jobs", "reference-contracts", "steps", 3, "run"), "true"),
        (
            ("jobs", "reference-contracts", "steps", 3, "run"),
            "sudo python3 scripts/prepare_reference_policy.py",
        ),
        (("jobs", "reference-contracts", "steps", 4, "if"), "success()"),
        (("jobs", "reference-contracts", "steps", 4, "run"), "echo PASS"),
        (("jobs", "reference-contracts", "steps", 5, "with", "retention-days"), 1),
        (("jobs", "reference-contracts", "steps", 5, "with", "if-no-files-found"), "ignore"),
    ],
)
def test_boundary_guard_rejects_privilege_qualification_skips_or_fabricated_success(
    path, replacement
):
    document = copy.deepcopy(workflow())
    parent = document
    for component in path[:-1]:
        parent = parent[component]
    parent[path[-1]] = replacement
    with pytest.raises(AssertionError):
        assert_regression_boundary(document)


def test_archive_keeps_exact_original_f80_bytes_outside_active_workflows():
    original = ARCHIVE.read_bytes()
    assert len(original) == 2218
    assert hashlib.sha256(original).hexdigest() == ARCHIVE_SHA256
    assert not ARCHIVE.resolve().is_relative_to(WORKFLOW.parent.resolve())
    assert b"scripts/prepare_reference_policy.py" in original
    assert b"scripts/qualify_restricted_reference.py" in original
    active = [
        path
        for path in WORKFLOW.parent.iterdir()
        if path.suffix in {".yml", ".yaml"} and path.is_file()
    ]
    assert active
    assert all(path.read_bytes() != original for path in active)


def test_actual_pytest_includes_existing_refusal_and_both_new_regression_modules():
    command = workflow()["jobs"]["reference-contracts"]["steps"][3]["run"]
    assert command == PYTEST_COMMAND
    assert all((ROOT / relative).is_file() for relative in TEST_FILES)
    assert command.count("--junitxml=") == 1
    assert "scripts/qualify_restricted_reference.py" not in command
    assert "scripts/prepare_reference_policy.py" not in command
