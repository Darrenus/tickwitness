"""Trusted budgeted coordinator entry point; its descendants share the supervised group."""

import os
import resource
import secrets
import signal
import sys
import threading
import time
from pathlib import Path
from typing import cast

from tickwitness.application.search_execution import run_search_plan
from tickwitness.domain.evidence.run_records import canonical, identity, parse
from tickwitness.domain.search.budgets import load_campaign_budget
from tickwitness.infrastructure.attempt_ledger import AttemptLedgerError, LocalAttemptLedger
from tickwitness.infrastructure.bounded_replay import BoundedReplayAdapter
from tickwitness.infrastructure.campaign_budget_store import (
    CampaignBudgetStoreError,
    LocalCampaignBudgetStore,
)
from tickwitness.infrastructure.campaign_resource_guard import (
    CampaignLimitReached,
    CampaignResourceGuard,
    activate_resource_guard,
)
from tickwitness.infrastructure.campaign_supervisor import MAX_PATH_BYTES
from tickwitness.infrastructure.executable_registry import LocalExecutableProtocolRegistry
from tickwitness.infrastructure.local_dataset_store import LocalDatasetStore
from tickwitness.infrastructure.search_campaign_store import (
    LocalSearchCampaignStore,
    SearchCampaignStoreError,
)
from tickwitness.infrastructure.search_plan_registry import LocalSearchPlanRegistry
from tickwitness.infrastructure.termination import INTERRUPTIONS


def _request(raw: bytes) -> dict[str, object]:
    if not raw or len(raw) > 64 * 1024:
        raise ValueError("Campaign IPC exceeds its bounded request size")
    value: object = parse(raw, limit=64 * 1024)
    fields = {
        "schema_version",
        "plan_id",
        "budget_id",
        "runs",
        "plans",
        "store",
        "registry",
        "engine_python",
        "deadline_ns",
        "supervisor_pid",
    }
    if (
        not isinstance(value, dict)
        or value.keys() != fields
        or type(value["schema_version"]) is not int
        or value["schema_version"] != 1
    ):
        raise ValueError("Invalid trusted campaign IPC fields")
    identity(value["plan_id"])
    identity(value["budget_id"])
    for name in ("runs", "plans", "store", "registry"):
        _path(value[name])
    if value["engine_python"] is not None:
        _path(value["engine_python"])
    if type(value["deadline_ns"]) is not int or value["deadline_ns"] <= 0:
        raise ValueError("Invalid absolute campaign deadline")
    if value["supervisor_pid"] != os.getppid() or os.getpgrp() != os.getpid():
        raise ValueError("Campaign worker requires its live supervisor and its own process group")
    return cast("dict[str, object]", value)


def _path(value: object) -> Path:
    """Paths travel as hexadecimal bytes, because a POSIX name need not be UTF-8."""
    if not isinstance(value, str) or not 0 < len(value) <= 2 * MAX_PATH_BYTES:
        raise ValueError("Invalid trusted campaign path")
    raw = bytes.fromhex(value)
    if b"\x00" in raw:
        raise ValueError("Invalid trusted campaign path")
    return Path(os.fsdecode(raw))


def _require_supervisor(supervisor: int) -> None:
    """End this whole group once the supervisor that enforces its limits is gone."""
    if os.getppid() != supervisor:
        os.killpg(os.getpid(), signal.SIGKILL)


def _watch(supervisor: int) -> None:
    while True:
        _require_supervisor(supervisor)
        time.sleep(0.1)


def _cause(error: Exception) -> str:
    text = f"{type(error).__name__}: {error}"
    return "".join(item if item.isprintable() else " " for item in text)[:1024]


def main() -> int:
    signal.pthread_sigmask(signal.SIG_UNBLOCK, INTERRUPTIONS)
    # Native crashes must not create an unmetered core-dump payload.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    message: str | None = None
    try:
        request = _request(sys.stdin.buffer.read(64 * 1024 + 1))
        supervisor = cast("int", request["supervisor_pid"])
        threading.Thread(target=_watch, args=(supervisor,), daemon=True).start()
        plan_id = cast("str", request["plan_id"])
        runs = _path(request["runs"])
        budgets = LocalCampaignBudgetStore(runs, create=True)
        raw = budgets.get_budget(plan_id)
        if raw is None:
            raise ValueError("Frozen outer budget is missing")
        budget = load_campaign_budget(raw)
        if budget.budget_id != request["budget_id"]:
            raise ValueError("Outer budget identity differs from the supervised request")
        deadline = cast("int", request["deadline_ns"])
        guard = CampaignResourceGuard(budget, budgets, time.monotonic_ns, deadline)
        managed = budgets.managed_root(plan_id)
        engine = request["engine_python"]
        engine_path = None if engine is None else _path(engine)

        def admit(ordinal: int) -> None:
            _require_supervisor(supervisor)
            guard.admit(ordinal)

        with activate_resource_guard(guard):
            report = run_search_plan(
                plan_id,
                split="development",
                plans_factory=lambda: LocalSearchPlanRegistry(
                    _path(request["plans"]), create=False
                ),
                registry_factory=lambda: LocalExecutableProtocolRegistry(
                    _path(request["registry"]), create=False
                ),
                datasets_factory=lambda: LocalDatasetStore(_path(request["store"]), create=False),
                ledger_factory=lambda: LocalAttemptLedger(runs, create=True),
                ledger_reader_factory=lambda: LocalAttemptLedger(runs, create=False),
                campaigns_factory=lambda: LocalSearchCampaignStore(managed, create=True),
                engine_factory=lambda timeout: BoundedReplayAdapter(
                    timeout_seconds=timeout,
                    deadline_ns=deadline,
                    python_executable=engine_path,
                ),
                nonce_factory=lambda: secrets.token_hex(16),
                candidate_gate=admit,
            )
        reason = "completed" if report["status"] == "completed" else "execution_stopped"
        code = cast("int", report["exit_code"])
    except CampaignLimitReached as error:
        reason, code = error.reason, 8
    except (
        CampaignBudgetStoreError,
        SearchCampaignStoreError,
        AttemptLedgerError,
        OSError,
    ) as error:
        reason, code, message = "publication_unconfirmed", 3, _cause(error)
    except Exception as error:
        reason, code, message = "worker_failed", 7, _cause(error)
    sys.stdout.buffer.write(canonical({"reason": reason, "exit_code": code, "message": message}))
    sys.stdout.buffer.flush()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
