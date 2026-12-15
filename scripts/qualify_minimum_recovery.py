#!/usr/bin/env python3
"""Qualify the recovery consistency checker in process using six fixed cases."""

import argparse
import json
import os
import time
from pathlib import Path

from check_minimum_recovery import (
    BACKUP_DRIVER_REVISIONS,
    DEFAULT_BACKUP_DRIVER_REVISION,
    INSUFFICIENT,
    MIB,
    PASS,
    PROFILES,
    REJECTED,
    ROLES,
    EvidenceProblem,
    ReadBudget,
    Records,
    canonical,
    check_recovery,
    compact,
    exit_for,
    missing,
    require,
    select_backup_driver_sha256,
    sha,
    write_report,
)

CASES = ("G01", "G02", "G03", "G04", "G05", "G06")
EXPECTED = (PASS, REJECTED, REJECTED, INSUFFICIENT, REJECTED, REJECTED)
EXPECTED_DIAGNOSTICS = {
    "G02": "artifact_file_hash_mismatch",
    "G03": "actual_exceeds_charged",
    "G04": "required_record_missing:backup/transcripts/0002.stdout.bin",
    "G05": "B08_postpublish_unknown",
    "G06": "protected_original_bytes",
}


class Qualification:
    def __init__(
        self,
        profile,
        roots,
        records,
        *,
        clock=time.monotonic,
        backup_driver_revision=DEFAULT_BACKUP_DRIVER_REVISION,
    ):
        select_backup_driver_sha256(backup_driver_revision)
        self.backup_driver_revision = backup_driver_revision
        self.profile = profile
        self.roots = {role: Path(roots[role]).absolute() for role in ROLES}
        self.records = records
        self.shared = ReadBudget(limit=1024 * MIB, seconds=90, clock=clock)
        self.copy_charged = 0
        self.copy_confirmed = 0
        self.calls = 0
        self.observations = []
        self.original = None
        self.mutations = []

    def tick(self):
        self.shared.tick()

    def write_copy(self, target, raw, *, new=False):
        self.tick()
        if self.copy_charged + len(raw) > 128 * MIB:
            missing("qualification_copy_limit")
        self.copy_charged += len(raw)
        with target.open("xb" if new else "wb") as stream:
            written = stream.write(raw)
            self.copy_confirmed += written
            if written != len(raw):
                raise OSError("Short disposable-copy write")

    def read_copy(self, target, *, json_record=False):
        self.tick()
        size = target.lstat().st_size
        if size > (8 if json_record else 64) * MIB:
            missing("mutation_JSON_or_record_limit")
        self.shared.reserve(size + 1)
        raw = target.read_bytes()
        self.shared.observe(len(raw))
        require(len(raw) == size, "disposable_copy_changed_during_read")
        return raw

    def edit_json(self, target, change):
        value = json.loads(self.read_copy(target, json_record=True))
        change(value)
        self.write_copy(target, canonical(value))
        return value

    def clone_role(self, case, role):
        destination = self.records / case / ("input-" + role)
        destination.mkdir(mode=0o700)
        data = self.original.inventory[role]
        for name in data["directories"]:
            self.tick()
            (destination / name).mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in data["files"]:
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.write_copy(target, self.original.raw(role, name), new=True)
        return destination

    def fix_manifest(self, root):
        """Only the declared disposable root is edited; original bytes never change."""
        result = {}
        for directory, dirs, files in os.walk(root, followlinks=False):
            self.tick()
            if len(result) + len(dirs) + len(files) > 8192:
                missing("disposable_copy_scan_limit")
            for name in sorted(files):
                target = Path(directory) / name
                relative = str(target.relative_to(root))
                if relative == "artifact-files.json":
                    continue
                result[relative] = sha(self.read_copy(target))
        self.write_copy(root / "artifact-files.json", canonical(result))

    def coherent_backup(self, root, case, change):
        """Update all checked redundant JSON/raw references, retaining false semantics."""
        number = {"B01": "0002", "B08": "0011"}[case]
        for filename in (case + "-result.json", "parent-observation.json"):
            self.edit_json(root / "cases" / case / filename, change)
        if case == "B08":
            self.edit_json(root / "cases" / case / "operation-3.json", change)
        worker_result = json.loads(self.read_copy(root / "cases" / case / (case + "-result.json")))
        stdout = canonical(worker_result) + b"\n"
        self.write_copy(root / "transcripts" / (number + ".stdout.bin"), stdout)

        def completion(value):
            value["actual_operation_counters"] = worker_result["actual"]
            value["stdout_raw"]["sha256"] = sha(stdout)
            value["stdout_raw"]["size_bytes"] = len(stdout)
            value["stdout_preview"] = stdout[:4096].decode("utf-8", errors="backslashreplace")
            value["decoded_previews_complete"] = len(stdout) <= 4096

        self.edit_json(root / "transcripts" / (number + "-completion.json"), completion)
        parent_raw = self.read_copy(root / "cases" / case / "parent-observation.json")
        parent = json.loads(parent_raw)
        transcript_bytes = 0
        for target in (root / "transcripts").iterdir():
            self.tick()
            if target.is_file():
                transcript_bytes += target.stat().st_size

        def report(value):
            selected = next(item for item in value["observations"] if item["case_id"] == case)
            selected.update(
                sha256=sha(parent_raw), size_bytes=len(parent_raw), actual=parent["actual"]
            )
            selected["charged"] = parent["charged"]
            value["budget"]["children"][int(number) - 1]["actual_operation_counters"] = (
                worker_result["actual"]
            )
            value["budget"]["transcript_bytes_charged"] = transcript_bytes

        self.edit_json(root / "report.json", report)
        self.fix_manifest(root)

    def mutate(self, case):
        if case == "G01":
            return dict(self.roots), {"origin": "unaltered_current_original_records"}
        role = "controls" if case == "G06" else "backup"
        destination = self.clone_role(case, role)
        roots = {**self.roots, role: destination}
        fact = {
            "origin": "declared_disposable_copy_mutation",
            "copied_role": role,
            "complete_copy": str(destination.relative_to(self.records)),
            "source_unchanged": True,
        }
        self.mutations.append(fact)
        if case == "G02":
            target = destination / "cases/B01/source/catalog.sqlite3"
            raw = self.read_copy(target)
            self.write_copy(target, bytes([raw[0] ^ 1]) + raw[1:])
            fact.update(target="cases/B01/source/catalog.sqlite3", manifest_updated=False)
        elif case == "G03":

            def overcharge(value):
                value["actual"]["operations_started"] = value["charged"][0] + 1

            self.coherent_backup(destination, "B01", overcharge)
            fact.update(
                target="B01 actual.operations_started",
                dependent_refs_rehashed=True,
                intended_diagnostic="actual_exceeds_charged",
            )
        elif case == "G04":
            target = destination / "transcripts/0002.stdout.bin"
            fact.update(
                target="transcripts/0002.stdout.bin", removed_sha256=sha(self.read_copy(target))
            )
            target.unlink()
            self.fix_manifest(destination)
        elif case == "G05":

            def promote(value):
                if isinstance(value, dict):
                    if value.get("kind") == "restore" and value.get("fault") == "parent_fsync":
                        value["outcome"] = "COMPLETED"
                        value["durability"] = "SYNC_CONFIRMED_IN_REHEARSAL"
                    for child in value.values():
                        promote(child)
                elif isinstance(value, list):
                    for child in value:
                        promote(child)

            self.coherent_backup(destination, "B08", promote)
            fact.update(
                target="B08 postpublish outcome/durability",
                dependent_refs_rehashed=True,
                intended_diagnostic="B08_postpublish_unknown",
            )
        elif case == "G06":
            target = destination / "controls/core-worker.py"
            raw = self.read_copy(target)
            self.write_copy(target, bytes([raw[0] ^ 1]) + raw[1:])
            self.fix_manifest(destination)
            fact.update(
                target="controls/core-worker.py",
                original_manifest_updated=True,
                backup_inventories_unchanged=True,
            )
        else:
            raise ValueError("No mutation outside the frozen six cases")
        return roots, fact

    def run_case(self, case, roots, fault):
        self.tick()
        if self.calls >= 6:
            missing("qualification_six_invocation_limit")
        self.calls += 1
        number = self.calls
        case_directory = self.records / case
        admission = {
            "case_id": case,
            "charged_invocation": number,
            "fault": fault,
            "actual_result": "UNKNOWN",
            "refund": False,
        }
        write_report(case_directory / "admission.json", admission)
        report = check_recovery(
            self.profile,
            roots,
            budget=self.shared,
            backup_driver_revision=self.backup_driver_revision,
        )
        report_path = case_directory / "actual-gate-report.json"
        write_report(report_path, report, roots.values())
        expected = EXPECTED[number - 1]
        diagnostics = [item["diagnostic"] for item in report["issues"]]
        semantic_hit = case == "G01" or EXPECTED_DIAGNOSTICS[case] in diagnostics
        observation = {
            "case_id": case,
            "charged_invocation": number,
            "expected_status": expected,
            "actual_status": report["status"],
            "actual_exit": exit_for(report),
            "required_oracle_hit": semantic_hit,
            "diagnostics": diagnostics,
            "fault": fault,
            "report": {
                "path": str(report_path.relative_to(self.records)),
                "sha256": sha(canonical(report)),
                "size_bytes": len(canonical(report)),
            },
            "inputs_unchanged": report["inputs_unchanged"],
        }
        self.observations.append(observation)
        write_report(case_directory / "observation.json", observation)
        require(
            report["status"] == expected and semantic_hit and report["inputs_unchanged"] is True,
            "qualification_unexpected_result",
        )

    def run(self):
        before_meter = ReadBudget(parent=self.shared)
        self.original = Records(self.roots, before_meter)
        after = None
        failure = None
        try:
            self.original.capture()
            write_report(
                self.records / "original-inventory-before.json", compact(self.original.inventory)
            )
            for case in CASES:
                self.tick()
                (self.records / case).mkdir(mode=0o700)
                roots, fault = self.mutate(case)
                write_report(self.records / case / "fault-origin.json", fault)
                self.run_case(case, roots, fault)
        except Exception as error:
            failure = {
                "type": type(error).__name__,
                "message": str(error),
                "diagnostic": getattr(error, "diagnostic", None),
            }
        finally:
            after = Records(self.roots, ReadBudget(parent=self.shared))
            try:
                after.capture()
            except Exception as error:
                if failure is None:
                    failure = {"type": type(error).__name__, "message": str(error)}
            write_report(self.records / "original-inventory-after.json", compact(after.inventory))
            if (
                self.original.complete
                and after.complete
                and self.original.inventory != after.inventory
            ):
                failure = {
                    "type": "OriginalChanged",
                    "message": "Original input tree bytes or members changed",
                }
        unchanged = (
            self.original.inventory == after.inventory
            if self.original.complete and after.complete
            else "UNKNOWN"
        )
        accepted = (
            failure is None
            and unchanged is True
            and [item["case_id"] for item in self.observations] == list(CASES)
        )
        return {
            "kind": "minimum_recovery_qualification_v1",
            "schema_version": 1,
            "accepted": accepted,
            "profile": self.profile,
            "cases": self.observations,
            "failure": failure,
            "originals_before_after": {
                "unchanged": unchanged,
                "before_complete": self.original.complete,
                "after_complete": after.complete,
                "before": "original-inventory-before.json",
                "after": "original-inventory-after.json",
            },
            "budget": {
                "gate_invocations_charged": self.calls,
                "max_gate_invocations": 6,
                "shared_seconds": 90,
                "elapsed_seconds": self.shared.clock() - self.shared.started,
                "read_bytes_charged": self.shared.charged,
                "read_bytes_confirmed": self.shared.confirmed,
                "read_byte_limit": self.shared.limit,
                "copy_bytes_charged": self.copy_charged,
                "copy_bytes_confirmed": self.copy_confirmed,
                "copy_byte_limit": 128 * MIB,
                "children": 0,
                "SQLite_calls": 0,
                "native_calls": 0,
                "network_calls": 0,
            },
            "checker_sha256": sha(
                Path(__file__).with_name("check_minimum_recovery.py").read_bytes()
            ),
            "qualifier_sha256": sha(Path(__file__).read_bytes()),
            "scope": {
                "trusted_current_CI_consistency_only": True,
                "source_authenticity_attested": False,
                "historical_compatibility_facet": "SEPARATE_REQUIRED_REPORTS",
                "whole_17check_Engineering": "SEPARATE_REQUIRED_CHECKS",
                "product_backup_API": False,
                "beta": False,
                "M1": "DISABLED",
                "external_humans": "PENDING",
                "security": "NOT_PERFORMED",
            },
        }


def manifest_outputs(root, budget):
    result = {}
    count = 0
    for directory, dirs, files in os.walk(root, followlinks=False):
        budget.tick()
        count += len(dirs) + len(files)
        if count > 6 * 8192:
            missing("qualification_output_scan_limit")
        for name in sorted(files):
            target = Path(directory) / name
            relative = str(target.relative_to(root))
            if relative == "artifact-files.json":
                continue
            size = target.lstat().st_size
            if size > 64 * MIB:
                missing("qualification_output_file_limit")
            budget.reserve(size + 1)
            raw = target.read_bytes()
            budget.observe(len(raw))
            require(len(raw) == size, "qualification_output_changed")
            result[relative] = sha(raw)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument(
        "--backup-driver-revision",
        choices=tuple(BACKUP_DRIVER_REVISIONS),
        default=DEFAULT_BACKUP_DRIVER_REVISION,
    )
    for role in ROLES:
        parser.add_argument("--" + role + "-records", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--records-dir", type=Path, required=True)
    args = parser.parse_args()
    roots = {role: getattr(args, role + "_records").absolute() for role in ROLES}
    for destination in (args.report, args.records_dir):
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("Qualification outputs must be NEW")
        resolved = destination.resolve()
        if any(
            resolved.is_relative_to(root.resolve()) or root.resolve().is_relative_to(resolved)
            for root in roots.values()
        ):
            raise ValueError("Qualification output and input roots must be disjoint")
    if args.report.resolve().is_relative_to(
        args.records_dir.resolve()
    ) or args.records_dir.resolve().is_relative_to(args.report.resolve()):
        raise ValueError("Qualification report and records must be disjoint")
    args.records_dir.mkdir(mode=0o700)
    qualification = Qualification(
        args.profile,
        roots,
        args.records_dir,
        backup_driver_revision=args.backup_driver_revision,
    )
    report = qualification.run()
    try:
        manifest = manifest_outputs(args.records_dir, qualification.shared)
        raw = canonical(manifest)
        if len(raw) > 8 * MIB:
            missing("qualification_manifest_limit")
        with (args.records_dir / "artifact-files.json").open("xb") as stream:
            if stream.write(raw) != len(raw):
                raise OSError("Incomplete qualification manifest write")
        report["output_manifest"] = {"complete": True, "sha256": sha(raw), "members": len(manifest)}
    except (OSError, EvidenceProblem) as error:
        report["accepted"] = False
        report["output_manifest_failure"] = {"type": type(error).__name__, "message": str(error)}
    report["budget"].update(
        read_bytes_charged=qualification.shared.charged,
        read_bytes_confirmed=qualification.shared.confirmed,
        elapsed_seconds=qualification.shared.clock() - qualification.shared.started,
    )
    write_report(args.report, report)
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
