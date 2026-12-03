"""Exercise the shipped consumer's owned layout without extending the public SDK."""

import hashlib
import json
import runpy
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

from tickwitness.sdk import SDKError

ROOT = Path(__file__).resolve().parents[1]
CONSUMER = ROOT / "examples/sdk/development_consumer.py"
INPUT_NAMES = ("development.jsonl", "confirmation.jsonl", "request.json", "strategy.py")


def copy_inputs(destination: Path) -> Path:
    destination.mkdir(parents=True)
    for name in INPUT_NAMES:
        (destination / name).write_bytes((CONSUMER.parent / name).read_bytes())
    return destination


def inventory(root: Path) -> dict[str, object]:
    """Retain names and exact bytes, including new directories, without following links."""
    result = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[name] = {"kind": "symlink", "target": str(path.readlink())}
        elif path.is_dir():
            result[name] = {"kind": "directory"}
        else:
            raw = path.read_bytes()
            result[name] = {
                "kind": "file",
                "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
    return result


def invoke_main(monkeypatch, *, input_root, store, registry, consumer=None):
    """Use the real __main__ entry, or its unchanged main with an explicit sentinel."""
    argv = [
        str(CONSUMER),
        "--input-root",
        str(input_root),
        "--store",
        str(store),
        "--registry",
        str(registry),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    stdout, stderr = StringIO(), StringIO()
    exit_code, unexpected = None, None
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            if consumer is None:
                runpy.run_path(str(CONSUMER), run_name="__main__")
            else:
                exit_code = consumer["main"]()
        except SystemExit as error:
            exit_code = error.code
        except Exception as error:
            # Keep baseline failures observable even if an old implementation
            # raises before it can produce its ordinary exit or JSON envelope.
            unexpected = {"type": type(error).__name__, "message": str(error)}
    return {
        "argv": argv,
        "exit_code": exit_code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
        "unexpected_exception": unexpected,
    }


def assert_layout_refusal(observed):
    assert observed["unexpected_exception"] is None, observed
    assert observed["exit_code"] == 2, observed
    assert observed["stdout"] == "", observed
    envelope = json.loads(observed["stderr"])
    assert set(envelope) == {"error"}
    assert set(envelope["error"]) == {"code", "message"}
    assert envelope["error"]["code"] == "invalid_example_layout"
    assert isinstance(envelope["error"]["message"], str)
    assert envelope["error"]["message"]


def consumer_with_forbidden_client(monkeypatch):
    consumer = runpy.run_path(str(CONSUMER), run_name="sdk_consumer_layout_test")
    calls = []

    def forbidden(*args, **kwargs):
        calls.append({"args": args, "kwargs": kwargs})
        raise AssertionError("A refused example layout must not construct Client")

    # runpy's returned mapping need not be the function's live globals mapping.
    monkeypatch.setitem(consumer["integrate"].__globals__, "Client", forbidden)
    return consumer, calls


@pytest.mark.parametrize("output", ["store", "registry"])
def test_real_entry_refuses_input_destination_without_writing(
    tmp_path, monkeypatch, record_property, output
):
    """Remote RED retains real old-entry mutations rather than only a mocked failure."""
    inputs = copy_inputs(tmp_path / "inputs")
    paths = {"store": tmp_path / "store", "registry": tmp_path / "registry"}
    paths[output] = inputs
    before = inventory(tmp_path)

    observed = invoke_main(monkeypatch, input_root=inputs, **paths)

    after = inventory(tmp_path)
    evidence = {
        "case": f"{output}_equals_inputs",
        "entry": str(CONSUMER),
        "client_replaced": False,
        "before": before,
        "after": after,
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "changed": sorted(
            name for name in before.keys() & after.keys() if before[name] != after[name]
        ),
        "observed": observed,
    }
    serialized = json.dumps(evidence, sort_keys=True, allow_nan=False)
    record_property("actual_consumer_layout_observation", serialized)
    print(f"SDK_LAYOUT_REAL_ENTRY {serialized}")

    assert_layout_refusal(observed)
    assert after == before, evidence


@pytest.mark.parametrize(
    "case",
    [
        "store_equals_input",
        "store_inside_input",
        "store_contains_input",
        "registry_equals_input",
        "registry_inside_input",
        "registry_contains_input",
        "outputs_equal",
        "store_contains_registry",
        "registry_contains_store",
    ],
)
def test_declared_overlaps_refuse_before_client(tmp_path, monkeypatch, case):
    inputs = copy_inputs(tmp_path / "workspace/inputs")
    store, registry = tmp_path / "store", tmp_path / "registry"
    if case == "store_equals_input":
        store = inputs
    elif case == "store_inside_input":
        store = inputs / "new-store"
    elif case == "store_contains_input":
        store = inputs.parent
    elif case == "registry_equals_input":
        registry = inputs
    elif case == "registry_inside_input":
        registry = inputs / "new-registry"
    elif case == "registry_contains_input":
        registry = inputs.parent
    elif case == "outputs_equal":
        registry = store
    elif case == "store_contains_registry":
        registry = store / "nested-registry"
    else:
        store = registry / "nested-store"
    consumer, calls = consumer_with_forbidden_client(monkeypatch)
    before = inventory(tmp_path)

    observed = invoke_main(
        monkeypatch, input_root=inputs, store=store, registry=registry, consumer=consumer
    )

    assert_layout_refusal(observed)
    assert calls == []
    assert inventory(tmp_path) == before


def test_direct_integrate_refusal_is_local_and_precedes_client(tmp_path, monkeypatch):
    inputs = copy_inputs(tmp_path / "inputs")
    consumer, calls = consumer_with_forbidden_client(monkeypatch)
    before = inventory(tmp_path)

    with pytest.raises(Exception) as caught:
        consumer["integrate"](input_root=inputs, store=inputs, registry=tmp_path / "registry")

    assert not isinstance(caught.value, SDKError)
    assert calls == []
    assert inventory(tmp_path) == before


def test_programmatic_nul_path_refuses_locally_without_client(tmp_path, monkeypatch):
    """A direct Python caller can supply NUL; an actual shell argv cannot."""
    inputs = copy_inputs(tmp_path / "inputs")
    consumer, calls = consumer_with_forbidden_client(monkeypatch)
    before = inventory(tmp_path)

    with pytest.raises(consumer["ConsumerLayoutError"]):
        consumer["integrate"](
            input_root=inputs,
            store=tmp_path / "bad\0name",
            registry=tmp_path / "registry",
        )

    assert calls == []
    assert inventory(tmp_path) == before


def test_dangling_root_alias_refuses_without_creating_target(tmp_path, monkeypatch):
    inputs = copy_inputs(tmp_path / "inputs")
    target = tmp_path / "missing-store"
    alias = tmp_path / "dangling-store"
    alias.symlink_to(target, target_is_directory=True)
    consumer, calls = consumer_with_forbidden_client(monkeypatch)
    before = inventory(tmp_path)

    observed = invoke_main(
        monkeypatch,
        input_root=inputs,
        store=alias,
        registry=tmp_path / "registry",
        consumer=consumer,
    )

    assert_layout_refusal(observed)
    assert calls == []
    assert not target.exists()
    assert inventory(tmp_path) == before


@pytest.mark.parametrize("alias_target", ["inputs", "store"])
def test_resolved_alias_overlap_refuses_before_client(tmp_path, monkeypatch, alias_target):
    inputs = copy_inputs(tmp_path / "inputs")
    store, registry = tmp_path / "store", tmp_path / "registry"
    alias = tmp_path / "alias"
    if alias_target == "inputs":
        alias.symlink_to(inputs, target_is_directory=True)
        store = alias
    else:
        store.mkdir()
        alias.symlink_to(store, target_is_directory=True)
        registry = alias / "nested-registry"
    consumer, calls = consumer_with_forbidden_client(monkeypatch)
    before = inventory(tmp_path)

    observed = invoke_main(
        monkeypatch, input_root=inputs, store=store, registry=registry, consumer=consumer
    )

    assert_layout_refusal(observed)
    assert calls == []
    assert inventory(tmp_path) == before


@pytest.mark.parametrize("unresolvable", ["input_root", "store", "registry"])
def test_symlink_loop_refuses_unknown_layout_without_client(tmp_path, monkeypatch, unresolvable):
    inputs = copy_inputs(tmp_path / "inputs")
    first, second = tmp_path / "loop-a", tmp_path / "loop-b"
    first.symlink_to(second, target_is_directory=True)
    second.symlink_to(first, target_is_directory=True)
    paths = {"input_root": inputs, "store": tmp_path / "store", "registry": tmp_path / "registry"}
    paths[unresolvable] = first / "unresolved"
    consumer, calls = consumer_with_forbidden_client(monkeypatch)
    before = inventory(tmp_path)

    observed = invoke_main(monkeypatch, consumer=consumer, **paths)

    assert_layout_refusal(observed)
    assert calls == []
    assert inventory(tmp_path) == before


def assert_capture_declaration(observed, *, created):
    assert observed["unexpected_exception"] is None, observed
    assert observed["exit_code"] == 0, observed
    assert observed["stderr"] == "", observed
    result = json.loads(observed["stdout"])
    assert result["sdk_contract_version"] == 1
    assert result["dataset_first"]["created"] is created
    assert result["confirmation_first"]["created"] is created
    assert result["protocol_first"]["created"] is created
    assert result["dataset_repeated"]["created"] is False
    assert result["protocol_repeated"]["created"] is False
    assert result["quiescence"]["created"] is False
    assert result["protocol_first"]["document"]["budget"]["max_events"] == 2
    assert result["protocol_first"]["document"]["execution_ready"] is False
    assert result["development"]["total_records"] == 2
    assert result["development"]["truncated"] is True
    assert len(result["development"]["observations"]) == 1
    assert result["development"]["observations"][0]["receive_time_ns"] is None
    assert result["summary"]["unknown_receive_times"] == 1
    assert result["summary"]["research_claim_evaluated"] is False
    return result


def test_real_siblings_then_existing_healthy_roots_remain_idempotent(tmp_path, monkeypatch):
    inputs = copy_inputs(tmp_path / "inputs")
    before = inventory(inputs)
    store, registry = tmp_path / "store", tmp_path / "registry"

    first = assert_capture_declaration(
        invoke_main(monkeypatch, input_root=inputs, store=store, registry=registry), created=True
    )
    repeated = assert_capture_declaration(
        invoke_main(monkeypatch, input_root=inputs, store=store, registry=registry), created=False
    )

    assert first["dataset_first"]["dataset_id"] == repeated["dataset_first"]["dataset_id"]
    assert first["protocol_first"]["protocol_id"] == repeated["protocol_first"]["protocol_id"]
    assert store.is_dir() and registry.is_dir()
    assert inventory(inputs) == before


def test_relative_sibling_paths_retain_callers_cwd_meaning(tmp_path, monkeypatch):
    inputs = copy_inputs(tmp_path / "inputs")
    before = inventory(inputs)
    monkeypatch.chdir(tmp_path)

    observed = invoke_main(
        monkeypatch,
        input_root=Path("inputs"),
        store=Path("owned/store"),
        registry=Path("owned/registry"),
    )

    assert_capture_declaration(observed, created=True)
    assert (tmp_path / "owned/store").is_dir()
    assert (tmp_path / "owned/registry").is_dir()
    assert inventory(inputs) == before


def test_disjoint_names_with_common_prefix_are_not_ancestry(tmp_path, monkeypatch):
    inputs = copy_inputs(tmp_path / "shared")
    before = inventory(inputs)

    observed = invoke_main(
        monkeypatch,
        input_root=inputs,
        store=tmp_path / "shared-store",
        registry=tmp_path / "shared-registry",
    )

    assert_capture_declaration(observed, created=True)
    assert inventory(inputs) == before


def test_ordinary_parent_alias_does_not_ban_disjoint_outputs(tmp_path, monkeypatch):
    inputs = copy_inputs(tmp_path / "inputs")
    before = inventory(inputs)
    owned = tmp_path / "owned"
    owned.mkdir()
    alias = tmp_path / "owned-alias"
    alias.symlink_to(owned, target_is_directory=True)

    observed = invoke_main(
        monkeypatch, input_root=inputs, store=alias / "store", registry=alias / "registry"
    )

    assert_capture_declaration(observed, created=True)
    assert (owned / "store").is_dir() and (owned / "registry").is_dir()
    assert inventory(inputs) == before


def test_disjoint_layout_keeps_existing_sdk_error_envelope(tmp_path, monkeypatch):
    inputs = copy_inputs(tmp_path / "inputs")
    (inputs / "development.jsonl").write_bytes(b"{}\n")
    before = inventory(tmp_path)

    observed = invoke_main(
        monkeypatch, input_root=inputs, store=tmp_path / "store", registry=tmp_path / "registry"
    )

    assert observed["unexpected_exception"] is None, observed
    assert observed["exit_code"] == 2
    assert observed["stdout"] == ""
    assert json.loads(observed["stderr"])["error"]["code"] == "invalid_data"
    assert inventory(tmp_path) == before
