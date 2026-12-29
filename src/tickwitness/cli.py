"""Command-line adapter for implemented application use cases."""

import argparse
import errno
import json
import os
import re
import select
import sys
from contextlib import suppress
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from typing import BinaryIO, TextIO, cast

from tickwitness.application.datasets import import_events, inspect_dataset
from tickwitness.application.experiments import ProtocolRunError, interrupted_attempt
from tickwitness.application.jobs import JobStoreError
from tickwitness.application.queue_execution import QueueReservationUnconfirmed
from tickwitness.application.reduction_search import ReductionSearchPublicationError
from tickwitness.application.replay import compare_replays, replay_dataset
from tickwitness.application.replay_plugins import ContractReplayAdapter
from tickwitness.application.research import (
    ConfirmationAccessDenied,
    ResearchEvidenceNotFoundError,
    freeze_protocol,
    inspect_protocol,
    read_protocol_data,
)
from tickwitness.application.tagged_queue_execution import TaggedQueueReservationUnconfirmed
from tickwitness.cli_alpha import COMMANDS as ALPHA_COMMANDS
from tickwitness.cli_alpha import add_commands as add_alpha_commands
from tickwitness.cli_alpha import execute as execute_alpha_command
from tickwitness.cli_campaign_budgets import COMMANDS as CAMPAIGN_BUDGET_COMMANDS
from tickwitness.cli_campaign_budgets import add_commands as add_campaign_budget_commands
from tickwitness.cli_campaign_budgets import execute as execute_campaign_budget_command
from tickwitness.cli_confirmation import COMMANDS as CONFIRMATION_COMMANDS
from tickwitness.cli_confirmation import add_commands as add_confirmation_commands
from tickwitness.cli_confirmation import execute as execute_confirmation_command
from tickwitness.cli_decimal_grid import COMMANDS as DECIMAL_GRID_COMMANDS
from tickwitness.cli_decimal_grid import add_commands as add_decimal_grid_commands
from tickwitness.cli_decimal_grid import execute as execute_decimal_grid_command
from tickwitness.cli_experiments import COMMANDS as EXPERIMENT_COMMANDS
from tickwitness.cli_experiments import InspectionNotFoundError
from tickwitness.cli_experiments import add_commands as add_experiment_commands
from tickwitness.cli_experiments import execute as execute_experiment_command
from tickwitness.cli_finding_errors import FINDING_REFUSAL_EXCEPTIONS, render_finding_refusal
from tickwitness.cli_job_errors import render_job_result_refusal
from tickwitness.cli_jobs import COMMANDS as JOB_COMMANDS
from tickwitness.cli_jobs import JobResultNotSucceededError
from tickwitness.cli_jobs import add_commands as add_job_commands
from tickwitness.cli_jobs import execute as execute_job_command
from tickwitness.cli_queue_execution import COMMANDS as QUEUE_EXECUTION_COMMANDS
from tickwitness.cli_queue_execution import add_commands as add_queue_execution_commands
from tickwitness.cli_queue_execution import execute as execute_queue_execution_command
from tickwitness.cli_queues import COMMAND as QUEUE_COMMAND
from tickwitness.cli_queues import add_commands as add_queue_commands
from tickwitness.cli_queues import execute as execute_queue_command
from tickwitness.cli_reduction_comparison import COMMANDS as REDUCTION_COMPARISON_COMMANDS
from tickwitness.cli_reduction_comparison import add_commands as add_reduction_comparison_commands
from tickwitness.cli_reduction_comparison import execute as execute_reduction_comparison_command
from tickwitness.cli_reduction_execution import COMMANDS as REDUCTION_EXECUTION_COMMANDS
from tickwitness.cli_reduction_execution import add_commands as add_reduction_execution_commands
from tickwitness.cli_reduction_execution import execute as execute_reduction_execution_command
from tickwitness.cli_reduction_search import COMMANDS as REDUCTION_SEARCH_COMMANDS
from tickwitness.cli_reduction_search import add_commands as add_reduction_search_commands
from tickwitness.cli_reduction_search import execute as execute_reduction_search_command
from tickwitness.cli_reductions import COMMANDS as REDUCTION_COMMANDS
from tickwitness.cli_reductions import add_commands as add_reduction_commands
from tickwitness.cli_reductions import execute as execute_reduction_command
from tickwitness.cli_retention import COMMANDS as RETENTION_COMMANDS
from tickwitness.cli_retention import add_commands as add_retention_commands
from tickwitness.cli_retention import execute as execute_retention_command
from tickwitness.cli_scenarios import COMMANDS as SCENARIO_COMMANDS
from tickwitness.cli_scenarios import add_commands as add_scenario_commands
from tickwitness.cli_scenarios import execute as execute_scenario_command
from tickwitness.cli_search import COMMANDS as SEARCH_COMMANDS
from tickwitness.cli_search import add_commands as add_search_commands
from tickwitness.cli_search import execute as execute_search_command
from tickwitness.cli_search_evidence import COMMANDS as SEARCH_EVIDENCE_COMMANDS
from tickwitness.cli_search_evidence import add_commands as add_search_evidence_commands
from tickwitness.cli_search_evidence import execute as execute_search_evidence_command
from tickwitness.cli_search_execution import COMMANDS as SEARCH_EXECUTION_COMMANDS
from tickwitness.cli_search_execution import add_commands as add_search_execution_commands
from tickwitness.cli_search_execution import execute as execute_search_execution_command
from tickwitness.cli_search_findings import COMMANDS as SEARCH_FINDING_COMMANDS
from tickwitness.cli_search_findings import add_commands as add_search_finding_commands
from tickwitness.cli_search_findings import execute as execute_search_finding_command
from tickwitness.cli_spot_cash import COMMANDS as SPOT_CASH_COMMANDS
from tickwitness.cli_spot_cash import add_commands as add_spot_cash_commands
from tickwitness.cli_spot_cash import execute as execute_spot_cash_command
from tickwitness.cli_spot_cash import sanitized_validation_error as spot_cash_error
from tickwitness.cli_spot_prefix_query import COMMANDS as SPOT_PREFIX_COMMANDS
from tickwitness.cli_spot_prefix_query import add_commands as add_spot_prefix_commands
from tickwitness.cli_spot_prefix_query import execute as execute_spot_prefix_command
from tickwitness.cli_spot_prefix_query import sanitized_validation_error as spot_prefix_error
from tickwitness.cli_spot_preflight import COMMANDS as SPOT_PREFLIGHT_COMMANDS
from tickwitness.cli_spot_preflight import add_commands as add_spot_preflight_commands
from tickwitness.cli_spot_preflight import execute as execute_spot_preflight_command
from tickwitness.cli_spot_preflight import sanitized_validation_error as spot_preflight_error
from tickwitness.cli_spot_source_mapping import COMMANDS as SPOT_MAPPING_COMMANDS
from tickwitness.cli_spot_source_mapping import add_commands as add_spot_mapping_commands
from tickwitness.cli_spot_source_mapping import execute as execute_spot_mapping_command
from tickwitness.cli_spot_source_mapping import sanitized_validation_error as spot_mapping_error
from tickwitness.cli_tagged_evidence import COMMANDS as TAGGED_EVIDENCE_COMMANDS
from tickwitness.cli_tagged_evidence import add_commands as add_tagged_evidence_commands
from tickwitness.cli_tagged_evidence import execute as execute_tagged_evidence_command
from tickwitness.cli_tagged_findings import COMMANDS as TAGGED_FINDING_COMMANDS
from tickwitness.cli_tagged_findings import add_commands as add_tagged_finding_commands
from tickwitness.cli_tagged_findings import execute as execute_tagged_finding_command
from tickwitness.cli_tagged_queue import COMMANDS as TAGGED_QUEUE_COMMANDS
from tickwitness.cli_tagged_queue import add_commands as add_tagged_queue_commands
from tickwitness.cli_tagged_queue import execute as execute_tagged_queue_command
from tickwitness.cli_unit_inspection import COMMANDS as UNIT_INSPECTION_COMMANDS
from tickwitness.cli_unit_inspection import add_commands as add_unit_inspection_commands
from tickwitness.cli_unit_inspection import execute as execute_unit_inspection_command
from tickwitness.domain.assumptions.queue_constraints import QueueConstraintValidationError
from tickwitness.domain.assumptions.specs import AssumptionValidationError
from tickwitness.domain.data_evidence.decimal_grid import DecimalGridValidationError
from tickwitness.domain.data_evidence.events import DataValidationError, ValidationLimits
from tickwitness.domain.data_evidence.spot_prefix_query import SpotPrefixQueryValidationError
from tickwitness.domain.data_evidence.spot_preflight import SpotPreflightValidationError
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    SpotSourceMappingValidationError,
)
from tickwitness.domain.data_evidence.units import UnitInspectionValidationError
from tickwitness.domain.evidence.alpha_scorecard import AlphaValidationError
from tickwitness.domain.evidence.evaluation import EvaluationValidationError
from tickwitness.domain.evidence.run_records import EvidenceValidationError
from tickwitness.domain.evidence.tagged_finding_report import TaggedFindingIneligibleError
from tickwitness.domain.jobs.contracts import JobValidationError
from tickwitness.domain.replay.adapter_contracts import (
    ReplayAdapterContractError,
    ReplayAdapterRequirements,
    negotiate_replay_adapter,
)
from tickwitness.domain.replay.capabilities import ReplayCapability
from tickwitness.domain.replay.specs import ReplayValidationError
from tickwitness.domain.replay.spot_cash import SpotCashValidationError
from tickwitness.domain.research_contracts.confirmation import (
    ConfirmationAlreadyExposed,
    ConfirmationValidationError,
)
from tickwitness.domain.research_contracts.protocols import ProtocolValidationError
from tickwitness.domain.search.plans import SearchPlanValidationError
from tickwitness.infrastructure.alpha_reproduction_kits import (
    AlphaKitDestinationExistsError,
    AlphaKitDurabilityError,
    AlphaKitError,
    AlphaKitNotFoundError,
)
from tickwitness.infrastructure.attempt_ledger import (
    AttemptBudgetExceededError,
    AttemptLedgerError,
    AttemptNotFoundError,
    AttemptReservationUnconfirmedError,
)
from tickwitness.infrastructure.campaign_budget_store import (
    CampaignBudgetNotFoundError,
    CampaignBudgetStoreError,
)
from tickwitness.infrastructure.evidence_bundles import (
    BundleDestinationExistsError,
    BundleDurabilityError,
    BundleError,
    BundleMissingObjectError,
    BundleNotFoundError,
)
from tickwitness.infrastructure.executable_registry import (
    ExecutableProtocolNotFoundError,
    ExecutableRegistryError,
)
from tickwitness.infrastructure.local_confirmation import (
    ConfirmationNotFoundError,
    ConfirmationStoreError,
)
from tickwitness.infrastructure.local_dataset_store import (
    DatasetNotFoundError,
    DatasetStoreError,
    LocalDatasetStore,
)
from tickwitness.infrastructure.local_protocol_registry import (
    LocalProtocolRegistry,
    ProtocolNotFoundError,
    ProtocolRegistryError,
)
from tickwitness.infrastructure.nautilus_replay import PLUGIN_DESCRIPTOR
from tickwitness.infrastructure.queue_family_registry import (
    QueueFamilyNotFoundError,
    QueueFamilyRegistryError,
)
from tickwitness.infrastructure.safe_input import InputReadError, read_jsonl, read_regular_file
from tickwitness.infrastructure.search_campaign_store import (
    SearchCampaignNotFoundError,
    SearchCampaignStoreError,
)
from tickwitness.infrastructure.search_evidence_bundles import SearchEvidenceMissingObjectError
from tickwitness.infrastructure.search_finding_registry import (
    SearchFindingNotFoundError,
    SearchFindingStoreError,
)
from tickwitness.infrastructure.search_plan_registry import (
    SearchPlanNotFoundError,
    SearchPlanRegistryError,
)
from tickwitness.infrastructure.subprocess_replay import ReplayProcessError, SubprocessReplayAdapter
from tickwitness.infrastructure.tagged_evidence_bundles import TaggedPairMissingObjectError
from tickwitness.infrastructure.tagged_finding_bundles import TaggedFindingMissingObjectError
from tickwitness.infrastructure.tagged_finding_registry import (
    TaggedFindingNotFoundError,
    TaggedFindingRegistryError,
)
from tickwitness.infrastructure.tagged_queue_registry import (
    TaggedQueueNotFoundError,
    TaggedQueueRegistryError,
)
from tickwitness.infrastructure.termination import (
    TerminationRequested,
    end_by_interrupt,
    unwind_on_termination,
)


def _positive_integer(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("Limit must be a positive integer")
    return number


def _dataset_identity(value: str) -> str:
    if re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise argparse.ArgumentTypeError("dataset_id must be a lowercase SHA-256 digest")
    return value


def _protocol_identity(value: str) -> str:
    if re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise argparse.ArgumentTypeError("protocol_id must be a lowercase SHA-256 digest")
    return value


def _discard(stream: TextIO | None) -> None:
    """Drop what a stream could not write: Python tries again at its end, then returns 120."""
    if stream is None:
        return
    with suppress(OSError, ValueError):
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, stream.fileno())
        os.close(nowhere)


def _write_all(stream: BinaryIO, data: bytes) -> None:
    """With PYTHONUNBUFFERED=1 the stream is raw: one write takes what fits and says how much."""
    rest = memoryview(data)
    while rest:
        taken = stream.write(rest)
        if not taken:  # a raw stream returns None where a buffered one raises this error
            raise BlockingIOError(errno.EAGAIN, "The output takes no more bytes for now")
        rest = rest[taken:]


def _deliver(result: str | dict[str, object]) -> int:
    """Print the documented UTF-8 text or JSON, whatever encoding the terminal has.

    It is handed over at once, so that a full disk or a closed pipe is reported here.
    """
    if isinstance(result, dict):
        result = json.dumps(
            result, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        result += "\n"
    try:
        if sys.stdout is None:  # started with `>&-`: print() would drop the result silently
            raise OSError(errno.EBADF, "Standard output is closed")
        binary = getattr(sys.stdout, "buffer", None)
        if binary is None:  # a caller replaced stdout by a text stream
            print(result, end="", flush=True)
        else:
            sys.stdout.flush()
            # A file name that is not valid UTF-8 becomes the JSON escape of the same characters.
            _write_all(binary, result.encode("utf-8", errors="backslashreplace"))
            binary.flush()
    except OSError as error:
        _discard(sys.stdout)
        message = "The command finished, but its result could not be written"
        return _write_error("io_failure", OSError(f"{message}: {error}"), 3)
    return 0


def _report(line: str, *, end: str = "\n") -> None:
    """Tell the reader of stderr in one write, if there still is one.

    The exit status must not depend on it.
    """
    if sys.stderr is None:
        return
    try:
        sys.stderr.write(line + end)
        sys.stderr.flush()
    except (OSError, ValueError):  # a closed terminal, or a reader that the same Ctrl-C ended
        _discard(sys.stderr)


def _write_error(code: str, error: Exception, exit_code: int) -> int:
    _report(json.dumps({"error": {"code": code, "message": str(error)}}))
    return exit_code


def _write_interruption(error: BaseException) -> None:
    details: dict[str, object] = {
        "code": "interrupted",
        "message": "Stopped by a signal; whatever was already committed stays committed",
    }
    attempt = interrupted_attempt(error)
    if attempt is not None:
        details |= {"attempt_id": attempt[0], "budget_consumed": attempt[1]}
    if _has_room(sys.stderr):
        _report(json.dumps({"error": details}))


def _has_room(stream: TextIO | None) -> bool:
    """Wait a moment for a paused terminal or a full pipe, but do not keep a stopped command."""
    try:
        return stream is not None and bool(select.select([], [stream], [], 1)[1])
    except (OSError, TypeError, ValueError):  # nothing that can be waited for; the write will tell
        return True


@unwind_on_termination()
def main(argv: list[str] | None = None) -> int:
    """Import, freeze, execute a scoped baseline and verify portable accounting evidence."""
    parser = argparse.ArgumentParser(
        prog="tickwitness",
        description=(
            "TickWitness scoped execution, portable evidence and conditional tagged findings. "
            "Arbitrary strategy execution remains unsupported."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('tickwitness')}")
    commands = parser.add_subparsers(dest="command")
    importer = commands.add_parser(
        "import-events", help="Validate and seal normalized JSONL events"
    )
    importer.add_argument("input", help="Relative .jsonl path under --input-root")
    importer.add_argument("--input-root", required=True, type=Path)
    importer.add_argument("--store", required=True, type=Path)
    importer.add_argument("--id-only", action="store_true", help="Print only the sealed dataset ID")
    importer.add_argument("--max-bytes", type=_positive_integer, default=8 * 1024 * 1024)
    importer.add_argument("--max-records", type=_positive_integer, default=100_000)
    inspector = commands.add_parser("inspect-dataset", help="Verify and inspect a sealed dataset")
    inspector.add_argument("dataset_id", type=_dataset_identity)
    inspector.add_argument("--store", required=True, type=Path)
    freezer = commands.add_parser(
        "freeze-protocol", help="Seal a declaration and verified bindings"
    )
    freezer.add_argument("input", help="Relative request .json path under --input-root")
    freezer.add_argument("--input-root", required=True, type=Path)
    freezer.add_argument("--strategy-source", required=True, help="Relative Python source .py path")
    freezer.add_argument("--development-dataset", required=True, type=_dataset_identity)
    freezer.add_argument("--confirmation-dataset", required=True, type=_dataset_identity)
    freezer.add_argument("--store", required=True, type=Path)
    freezer.add_argument("--registry", required=True, type=Path)
    freezer.add_argument("--id-only", action="store_true")
    protocol_inspector = commands.add_parser(
        "inspect-protocol", help="Verify a frozen declaration, source and data references"
    )
    protocol_reader = commands.add_parser(
        "read-protocol-data", help="Read only the development split bound to a frozen protocol"
    )
    for command in (protocol_inspector, protocol_reader):
        command.add_argument("protocol_id", type=_protocol_identity)
        command.add_argument("--store", required=True, type=Path)
        command.add_argument("--registry", required=True, type=Path)
    protocol_reader.add_argument(
        "--split", choices=("development", "confirmation"), default="development"
    )
    protocol_reader.add_argument(
        "--limit",
        type=_positive_integer,
        help="1 to 1000 records, within the frozen max_events; at most 100 if omitted",
    )
    replay = commands.add_parser(
        "replay-dataset", help="Qualify sealed data with a bounded built-in L2 strategy"
    )
    replay.add_argument("dataset_id", type=_dataset_identity)
    replay.add_argument("input", help="Relative replay spec .json path under --input-root")
    replay.add_argument("--input-root", required=True, type=Path)
    replay.add_argument("--store", required=True, type=Path)
    replay.add_argument("--timeout-seconds", type=_positive_integer, default=60)
    replay.add_argument(
        "--engine-python",
        type=Path,
        help="Trusted Python environment with TickWitness and its nautilus extra installed",
    )
    comparison = commands.add_parser(
        "compare-replays", help="Compare validated replay conditions and traces"
    )
    comparison.add_argument("left", help="Relative left result .json path")
    comparison.add_argument("right", help="Relative right result .json path")
    comparison.add_argument("--input-root", required=True, type=Path)
    add_experiment_commands(commands)
    add_scenario_commands(commands)
    add_queue_commands(commands)
    add_queue_execution_commands(commands)
    add_tagged_queue_commands(commands)
    add_tagged_evidence_commands(commands)
    add_tagged_finding_commands(commands)
    add_search_commands(commands)
    add_search_execution_commands(commands)
    add_campaign_budget_commands(commands)
    add_search_finding_commands(commands)
    add_search_evidence_commands(commands)
    add_confirmation_commands(commands)
    add_alpha_commands(commands)
    add_reduction_commands(commands)
    add_reduction_execution_commands(commands)
    add_reduction_search_commands(commands)
    add_reduction_comparison_commands(commands)
    add_job_commands(commands)
    add_retention_commands(commands)
    add_unit_inspection_commands(commands)
    add_decimal_grid_commands(commands)
    add_spot_preflight_commands(commands)
    add_spot_cash_commands(commands)
    add_spot_mapping_commands(commands)
    add_spot_prefix_commands(commands)
    arguments = parser.parse_args(argv)
    if arguments.command is None:
        parser.print_help()
        return 0

    try:
        if arguments.command in SPOT_PREFIX_COMMANDS:
            return _deliver(execute_spot_prefix_command(arguments).decode("utf-8"))
        elif arguments.command in SPOT_MAPPING_COMMANDS:
            return _deliver(execute_spot_mapping_command(arguments).decode("utf-8"))
        elif arguments.command in SPOT_CASH_COMMANDS:
            return _deliver(execute_spot_cash_command(arguments).decode("utf-8"))
        elif arguments.command in SPOT_PREFLIGHT_COMMANDS:
            return _deliver(execute_spot_preflight_command(arguments).decode("utf-8"))
        elif arguments.command in DECIMAL_GRID_COMMANDS:
            output, identity = execute_decimal_grid_command(arguments), ""
        elif arguments.command in UNIT_INSPECTION_COMMANDS:
            output, identity = execute_unit_inspection_command(arguments), ""
        elif arguments.command in RETENTION_COMMANDS:
            output, identity = execute_retention_command(arguments), ""
        elif arguments.command in JOB_COMMANDS:
            try:
                job_output = execute_job_command(arguments)
            except JobResultNotSucceededError as error:
                if (
                    arguments.command != "read-job-result"
                    or getattr(arguments, "error_format", "json") != "text"
                ):
                    raise
                exit_code, refusal = render_job_result_refusal(error)
                _report(refusal, end="")
                return exit_code
            if isinstance(job_output, str):
                return _deliver(job_output)
            output, identity = job_output, ""
        elif arguments.command in REDUCTION_COMPARISON_COMMANDS:
            return _deliver(execute_reduction_comparison_command(arguments))
        elif arguments.command in REDUCTION_SEARCH_COMMANDS:
            output, identity = execute_reduction_search_command(arguments), ""
        elif arguments.command in REDUCTION_EXECUTION_COMMANDS:
            output, identity = execute_reduction_execution_command(arguments), ""
        elif arguments.command in REDUCTION_COMMANDS:
            output, identity = execute_reduction_command(arguments), ""
        elif arguments.command in ALPHA_COMMANDS:
            output, identity = execute_alpha_command(arguments), ""
        elif arguments.command in CONFIRMATION_COMMANDS:
            output, identity = execute_confirmation_command(arguments)
        elif arguments.command in SEARCH_EVIDENCE_COMMANDS:
            output, identity = execute_search_evidence_command(arguments), ""
        elif arguments.command in SEARCH_FINDING_COMMANDS:
            output, identity = execute_search_finding_command(arguments), ""
        elif arguments.command in CAMPAIGN_BUDGET_COMMANDS:
            output = execute_campaign_budget_command(arguments)
            identity = str(output.get("budget_id", ""))
        elif arguments.command in SEARCH_EXECUTION_COMMANDS:
            output = execute_search_execution_command(arguments)
            identity = str(output.get("campaign_id", ""))
        elif arguments.command in SEARCH_COMMANDS:
            output = execute_search_command(arguments)
            identity = str(output.get("plan_id", ""))
        elif arguments.command in TAGGED_FINDING_COMMANDS:
            try:
                finding_output = execute_tagged_finding_command(arguments)
            except FINDING_REFUSAL_EXCEPTIONS as error:
                if (
                    arguments.command != "verify-tagged-findings"
                    or getattr(arguments, "error_format", "json") != "text"
                ):
                    raise
                exit_code, refusal = render_finding_refusal(error)
                _report(refusal, end="")
                return exit_code
            if isinstance(finding_output, str):
                return _deliver(finding_output)
            output, identity = finding_output, ""
        elif arguments.command in TAGGED_EVIDENCE_COMMANDS:
            output, identity = execute_tagged_evidence_command(arguments), ""
        elif arguments.command in TAGGED_QUEUE_COMMANDS:
            output, identity = execute_tagged_queue_command(arguments), ""
        elif arguments.command in QUEUE_EXECUTION_COMMANDS:
            output, identity = execute_queue_execution_command(arguments), ""
        elif arguments.command == QUEUE_COMMAND:
            output, identity = execute_queue_command(arguments), ""
        elif arguments.command in SCENARIO_COMMANDS:
            output, identity = execute_scenario_command(arguments), ""
        elif arguments.command in EXPERIMENT_COMMANDS:
            output, identity = execute_experiment_command(arguments)
        elif arguments.command == "import-events":
            limits = ValidationLimits(
                max_bytes=arguments.max_bytes, max_records=arguments.max_records
            )
            raw = read_jsonl(arguments.input_root, arguments.input, max_bytes=limits.max_bytes)
            imported = import_events(raw, lambda: LocalDatasetStore(arguments.store), limits=limits)
            output = asdict(imported)
            identity = imported.dataset_id
        elif arguments.command == "inspect-dataset":
            inspected = inspect_dataset(
                arguments.dataset_id, LocalDatasetStore(arguments.store, create=False)
            )
            output = asdict(inspected)
            identity = inspected.dataset_id
        elif arguments.command == "freeze-protocol":
            request = read_regular_file(
                arguments.input_root,
                arguments.input,
                max_bytes=64 * 1024,
                allowed_suffixes=frozenset({".json"}),
            )
            source = read_regular_file(
                arguments.input_root,
                arguments.strategy_source,
                max_bytes=256 * 1024,
                allowed_suffixes=frozenset({".py"}),
            )
            frozen = freeze_protocol(
                request,
                development_dataset_id=arguments.development_dataset,
                confirmation_dataset_id=arguments.confirmation_dataset,
                strategy_source=source,
                datasets=LocalDatasetStore(arguments.store, create=False),
                registry_factory=lambda: LocalProtocolRegistry(arguments.registry),
            )
            output = asdict(frozen)
            identity = frozen.protocol_id
        elif arguments.command == "inspect-protocol":
            protocol = inspect_protocol(
                arguments.protocol_id,
                LocalProtocolRegistry(arguments.registry, create=False),
                LocalDatasetStore(arguments.store, create=False),
            )
            output = asdict(protocol)
            identity = protocol.protocol_id
        elif arguments.command == "read-protocol-data":
            observations = read_protocol_data(
                arguments.protocol_id,
                split=arguments.split,
                limit=arguments.limit,
                registry_factory=lambda: LocalProtocolRegistry(arguments.registry, create=False),
                datasets_factory=lambda: LocalDatasetStore(arguments.store, create=False),
            )
            output = asdict(observations)
            identity = observations.protocol_id
        elif arguments.command == "replay-dataset":
            request = read_regular_file(
                arguments.input_root,
                arguments.input,
                max_bytes=64 * 1024,
                allowed_suffixes=frozenset({".json"}),
            )
            # Validate supervisor configuration before opening a dataset.
            supervisor = SubprocessReplayAdapter(
                timeout_seconds=arguments.timeout_seconds, python_executable=arguments.engine_python
            )
            requirements = ReplayAdapterRequirements(
                adapter_id=PLUGIN_DESCRIPTOR.adapter_id,
                adapter_version=PLUGIN_DESCRIPTOR.adapter_version,
                engine_id=PLUGIN_DESCRIPTOR.engine_id,
                engine_version=PLUGIN_DESCRIPTOR.engine_version,
                semantic_id=PLUGIN_DESCRIPTOR.semantic_id,
                required=frozenset(
                    {
                        ReplayCapability.INPUT_EVENT_TRACE,
                        ReplayCapability.DECISION_TRACE,
                        ReplayCapability.ORDER_LIFECYCLE,
                        ReplayCapability.FILL_TRACE,
                        ReplayCapability.ACCOUNT_LEDGER,
                    }
                ),
            )
            contract = negotiate_replay_adapter(PLUGIN_DESCRIPTOR, requirements)
            adapter = ContractReplayAdapter(contract, lambda: supervisor)
            replayed = replay_dataset(
                arguments.dataset_id,
                request,
                datasets_factory=lambda: LocalDatasetStore(arguments.store, create=False),
                engine_factory=lambda: adapter,
            )
            output = replayed.document
            identity = arguments.dataset_id
        else:
            result_files = [
                read_regular_file(
                    arguments.input_root,
                    name,
                    max_bytes=16 * 1024 * 1024 + 1,
                    allowed_suffixes=frozenset({".json"}),
                )
                for name in (arguments.left, arguments.right)
            ]
            output = compare_replays(*result_files).document
            identity = ""
    except JobValidationError as error:
        return _write_error("invalid_job", error, 2)
    except JobResultNotSucceededError as error:
        _report(
            json.dumps(
                {
                    "error": {
                        "code": error.code,
                        "message": str(error),
                        "reason": error.reason,
                        "command": error.command,
                        "requested_job_id": error.requested_job_id,
                        "stored_state": error.stored_state,
                    }
                },
                sort_keys=True,
            )
        )
        return error.exit_code
    except JobStoreError as error:
        return _write_error(error.code, error, error.exit_code)
    except AlphaValidationError as error:
        return _write_error("invalid_alpha_evidence", error, 2)
    except AlphaKitNotFoundError as error:
        return _write_error("alpha_kit_not_found", error, 4)
    except AlphaKitDestinationExistsError as error:
        return _write_error("alpha_kit_destination_exists", error, 3)
    except AlphaKitDurabilityError as error:
        return _write_error("alpha_kit_durability_unconfirmed", error, 3)
    except AlphaKitError as error:
        return _write_error("alpha_kit_integrity_or_io_failure", error, 3)
    except ConfirmationAlreadyExposed as error:
        _report(
            json.dumps(
                {
                    "error": {
                        "code": "confirmation_already_exposed",
                        "message": str(error),
                        "related_exposure_ids": sorted(
                            item.exposure_id for item in error.exposures
                        ),
                    }
                },
                sort_keys=True,
            )
        )
        return 5
    except ConfirmationValidationError as error:
        return _write_error("invalid_confirmation_protocol", error, 2)
    except ConfirmationNotFoundError as error:
        return _write_error("confirmation_protocol_not_found", error, 4)
    except ConfirmationStoreError as error:
        return _write_error("confirmation_store_integrity_or_io_failure", error, 3)
    except ConfirmationAccessDenied as error:
        return _write_error("confirmation_access_denied", error, 5)
    except SpotPrefixQueryValidationError as error:
        return _write_error("invalid_spot_prefix_query", spot_prefix_error(error), 2)
    except SpotSourceMappingValidationError as error:
        return _write_error("invalid_spot_mapping", spot_mapping_error(error), 2)
    except SpotCashValidationError as error:
        return _write_error("invalid_spot_cash", spot_cash_error(error), 2)
    except SpotPreflightValidationError as error:
        return _write_error("invalid_spot_preflight", spot_preflight_error(error), 2)
    except InputReadError as error:
        return _write_error("unsafe_input", error, 2)
    except DecimalGridValidationError as error:
        return _write_error("invalid_decimal_grid_inspection", error, 2)
    except UnitInspectionValidationError as error:
        return _write_error("invalid_unit_inspection", error, 2)
    except DataValidationError as error:
        return _write_error("invalid_data", error, 2)
    except AssumptionValidationError as error:
        return _write_error("invalid_scenario_contract", error, 2)
    except QueueConstraintValidationError as error:
        return _write_error("invalid_queue_constraints", error, 2)
    except SearchPlanValidationError as error:
        return _write_error("invalid_search_plan", error, 2)
    except ProtocolValidationError as error:
        return _write_error("invalid_protocol", error, 2)
    except ReplayAdapterContractError as error:
        return _write_error(error.code, error, 2)
    except ReplayValidationError as error:
        return _write_error("invalid_replay", error, 2)
    except ReplayProcessError as error:
        return _write_error(error.code, error, error.exit_code)
    except (
        QueueReservationUnconfirmed,
        TaggedQueueReservationUnconfirmed,
        AttemptReservationUnconfirmedError,
    ) as error:
        if isinstance(error, QueueReservationUnconfirmed):
            owner = {"family_id": error.family_id}
        elif isinstance(error, TaggedQueueReservationUnconfirmed):
            owner = {"protocol_id": error.protocol_id}
        else:
            owner = {"attempt_id": error.attempt_id}
        _report(
            json.dumps(
                {
                    "error": {
                        "code": error.code,
                        "message": str(error),
                        **owner,
                        "budget_consumed": error.budget_consumed,
                    }
                }
            )
        )
        return error.exit_code
    except ProtocolRunError as error:
        _report(
            json.dumps(
                {
                    "error": {
                        "code": error.code,
                        "message": str(error),
                        "attempt_id": error.attempt_id,
                        "budget_consumed": True,
                    }
                }
            )
        )
        return error.exit_code
    except TaggedFindingIneligibleError as error:
        _report(
            json.dumps(
                {
                    "error": {
                        "code": error.code,
                        "reason": error.reason,
                        "message": str(error),
                        "source_pair_bundle_id": error.source_pair_bundle_id,
                        "finding_issued": False,
                    }
                }
            )
        )
        return error.exit_code
    except ReductionSearchPublicationError as error:
        return _write_error(error.code, error, error.exit_code)
    except ResearchEvidenceNotFoundError as error:
        return _write_error("research_evidence_not_found", error, 4)
    except (EvaluationValidationError, EvidenceValidationError) as error:
        return _write_error("invalid_research_evidence", error, 2)
    except InspectionNotFoundError as error:
        context = {
            "code": error.code,
            "message": str(error),
            "reason": error.reason,
            "command": error.command,
            "requested_id": error.requested_id,
            "lookup": error.lookup,
        }
        if error.resource_id is not None:
            context["resource_id"] = error.resource_id
        _report(json.dumps({"error": context}, sort_keys=True))
        return 4
    except AttemptBudgetExceededError as error:
        return _write_error("attempt_budget_exhausted", error, 8)
    except (
        AttemptNotFoundError,
        ExecutableProtocolNotFoundError,
        BundleNotFoundError,
        QueueFamilyNotFoundError,
        TaggedQueueNotFoundError,
        TaggedFindingNotFoundError,
        SearchPlanNotFoundError,
        SearchCampaignNotFoundError,
        CampaignBudgetNotFoundError,
        SearchFindingNotFoundError,
    ) as error:
        return _write_error("research_evidence_not_found", error, 4)
    except SearchEvidenceMissingObjectError as error:
        _report(
            json.dumps(
                {
                    "error": {
                        "code": "search_evidence_object_missing",
                        "message": str(error),
                        "role": error.role,
                        "roles": list(error.roles),
                        "sha256": error.sha256,
                    }
                }
            )
        )
        return 3
    except TaggedFindingMissingObjectError as error:
        if arguments.command != "verify-tagged-findings":
            return _write_error("research_store_integrity_or_io_failure", error, 3)
        _report(
            json.dumps(
                {
                    "error": {
                        "code": "research_store_integrity_or_io_failure",
                        "message": str(error),
                        "reason": error.reason,
                        "role": error.role,
                        "roles": list(error.roles),
                        "sha256": error.sha256,
                    }
                },
                sort_keys=True,
            )
        )
        return 3
    except TaggedPairMissingObjectError as error:
        if arguments.command != "verify-tagged-queue-pair":
            return _write_error("research_store_integrity_or_io_failure", error, 3)
        _report(
            json.dumps(
                {
                    "error": {
                        "code": "research_store_integrity_or_io_failure",
                        "message": str(error),
                        "reason": error.reason,
                        "role": error.role,
                        "roles": list(error.roles),
                        "sha256": error.sha256,
                    }
                },
                sort_keys=True,
            )
        )
        return 3
    except BundleMissingObjectError as error:
        _report(
            json.dumps(
                {
                    "error": {
                        "code": "research_store_integrity_or_io_failure",
                        "message": str(error),
                        "reason": error.reason,
                        "role": error.role,
                        "roles": list(error.roles),
                        "sha256": error.sha256,
                    }
                }
            )
        )
        return 3
    except BundleDestinationExistsError as error:
        return _write_error("bundle_destination_exists", error, 3)
    except BundleDurabilityError as error:
        return _write_error("bundle_durability_unconfirmed", error, 3)
    except (
        AttemptLedgerError,
        ExecutableRegistryError,
        BundleError,
        QueueFamilyRegistryError,
        TaggedQueueRegistryError,
        TaggedFindingRegistryError,
        SearchPlanRegistryError,
        SearchCampaignStoreError,
        CampaignBudgetStoreError,
        SearchFindingStoreError,
    ) as error:
        return _write_error("research_store_integrity_or_io_failure", error, 3)
    except DatasetNotFoundError as error:
        return _write_error("dataset_not_found", error, 4)
    except DatasetStoreError as error:
        return _write_error("store_integrity_or_publication_failure", error, 3)
    except ProtocolNotFoundError as error:
        return _write_error("protocol_not_found", error, 4)
    except ProtocolRegistryError as error:
        return _write_error("protocol_integrity_or_publication_failure", error, 3)
    except OSError as error:
        return _write_error("io_failure", error, 3)
    except (KeyboardInterrupt, TerminationRequested) as error:
        _write_interruption(error)
        if argv is None and isinstance(error, KeyboardInterrupt):
            end_by_interrupt()
        raise

    if getattr(arguments, "id_only", False):
        return _deliver(identity + "\n")
    undelivered = _deliver(output)
    if undelivered:
        return undelivered
    if (
        arguments.command in ("run-queue-family", "run-tagged-queue-pair")
        and output["status"] != "completed"
    ):
        failures = output["failures"]
        if isinstance(failures, list) and failures and isinstance(failures[0], dict):
            return int(failures[0].get("exit_code", 7))
        return 7
    if arguments.command in ("run-search-plan", "run-bounded-search-plan", "run-reduction-search"):
        return cast("int", output["exit_code"])
    if arguments.command == "apply-dataset-retention":
        return 0 if output["status"] == "APPLIED" else 9
    return 0
