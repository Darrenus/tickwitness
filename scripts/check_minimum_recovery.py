#!/usr/bin/env python3
"""Check fixed current-CI recovery records; never run a Store or recovery operation."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import time
from pathlib import Path, PurePosixPath

MIB = 1024 * 1024
BACKUP_DRIVER_SHA = "9c5a16107bd61910a4afa72497c1f03380d7271a0005156fbe619913f16beb76"
DEFAULT_BACKUP_DRIVER_REVISION = "pr128-v1"
BACKUP_DRIVER_REVISIONS = {
    "pr128-v1": "9c5a16107bd61910a4afa72497c1f03380d7271a0005156fbe619913f16beb76",
    "prior-report-json8-v1": "b1be2e28c3dc8d89e67bdfa6370f20440b56d3cec5410150691cfc22a87abff9",
}
ROLES = ("controls", "retention", "faults", "backup")
PROFILES = ("core", "ubuntu-24.04", "macos-26", "source-wheel")
PASS = "TECHNICAL_PASS_FIXED_REFERENCE"
REJECTED = "REJECTED"
INSUFFICIENT = "INSUFFICIENT_EVIDENCE"
EXITS = {PASS: 0, REJECTED: 1, INSUFFICIENT: 2}
HASH = re.compile(r"[0-9a-f]{64}\Z")
CASES = tuple(f"B{i:02d}" for i in range(1, 9))
CHILD_CASES = (
    "identity",
    "B01",
    "B02-prepare",
    "holder",
    "B02",
    "B03",
    "B04",
    "B05",
    "B06",
    "B07",
    "B08",
)


class EvidenceProblem(ValueError):
    def __init__(self, status, diagnostic):
        self.status = status
        self.diagnostic = diagnostic
        super().__init__(diagnostic)


def reject(diagnostic):
    raise EvidenceProblem(REJECTED, diagnostic)


def missing(diagnostic):
    raise EvidenceProblem(INSUFFICIENT, diagnostic)


def require(condition, diagnostic):
    if not condition:
        reject(diagnostic)


def select_backup_driver_sha256(revision):
    if not isinstance(revision, str) or revision not in BACKUP_DRIVER_REVISIONS:
        missing("unsupported_backup_driver_revision")
    return BACKUP_DRIVER_REVISIONS[revision]


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def integer(value):
    return type(value) is int and value >= 0


def decode_json(raw, location):
    if len(raw) > 8 * MIB:
        missing("json_record_limit")

    def object_pairs(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                reject("duplicate_json_field")
            result[name] = value
        return result

    def constant(value):
        reject("nonfinite_json_value")

    try:
        return json.loads(raw, object_pairs_hook=object_pairs, parse_constant=constant)
    except EvidenceProblem:
        raise
    except (ValueError, UnicodeError, RecursionError) as error:
        reject(f"invalid_json:{location}:{type(error).__name__}")


class ReadBudget:
    """Nonrefundable admission plus separately observed bytes, optionally shared."""

    def __init__(self, limit=256 * MIB, seconds=30, *, parent=None, clock=time.monotonic):
        self.clock = clock
        self.started = clock()
        self.deadline = (
            min(self.started + seconds, parent.deadline) if parent else self.started + seconds
        )
        self.limit = limit
        self.parent = parent
        self.charged = 0
        self.confirmed = 0

    def tick(self):
        if self.clock() >= self.deadline:
            missing("ordinary_read_deadline_exhausted")

    def reserve(self, count):
        current = self
        while current is not None:
            current.tick()
            if current.charged + count > current.limit:
                missing("actual_read_admission_limit")
            current = current.parent
        current = self
        while current is not None:
            current.charged += count
            current = current.parent

    def observe(self, count):
        current = self
        while current is not None:
            current.confirmed += count
            current = current.parent


def relative_name(value):
    if not isinstance(value, str) or not value or "\\" in value:
        reject("unsafe_record_reference")
    item = PurePosixPath(value)
    if item.is_absolute() or any(part in ("", ".", "..") for part in value.split("/")):
        reject("unsafe_record_reference")
    return value


class Records:
    def __init__(self, roots, budget):
        self.roots = roots
        self.budget = budget
        self.inventory = {}
        self.blobs = {}
        self.complete = False
        self.file_count = 0
        self.directory_count = 0

    def capture(self):
        for role in ROLES:
            self.budget.tick()
            root = self.roots[role]
            result = {"files": {}, "directories": []}
            self.inventory[role] = result
            self._directory(role, root, "", result)
        self.complete = True
        return self.inventory

    def _directory(self, role, root, relative, result):
        self.budget.tick()
        directory = root / relative
        info = directory.lstat()
        require(
            stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode), "unsafe_input_directory"
        )
        self.directory_count += 1
        if self.directory_count > 4096:
            missing("directory_scan_limit")
        names = []
        with os.scandir(directory) as entries:
            for entry in entries:
                self.budget.tick()
                names.append(entry.name)
                if len(names) + self.file_count + self.directory_count > 8192:
                    missing("entry_scan_limit")
        for name in sorted(names):
            rel = f"{relative}/{name}" if relative else name
            relative_name(rel)
            target = root / rel
            before = target.lstat()
            if stat.S_ISDIR(before.st_mode):
                result["directories"].append(rel)
                self._directory(role, root, rel, result)
                continue
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "unsafe_input_file")
            self.file_count += 1
            if self.file_count > 4096:
                missing("regular_file_scan_limit")
            if before.st_size > 64 * MIB:
                missing("individual_file_read_limit")
            self.budget.reserve(before.st_size + 1)
            descriptor = os.open(target, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as stream:
                opened = os.fstat(stream.fileno())
                require(
                    (opened.st_dev, opened.st_ino, opened.st_size)
                    == (before.st_dev, before.st_ino, before.st_size),
                    "input_changed_during_open",
                )
                raw = stream.read(before.st_size + 1)
                self.budget.observe(len(raw))
                after = os.fstat(stream.fileno())
            require(
                len(raw) == before.st_size
                and (
                    after.st_dev,
                    after.st_ino,
                    after.st_size,
                    after.st_mtime_ns,
                    after.st_ctime_ns,
                )
                == (
                    before.st_dev,
                    before.st_ino,
                    before.st_size,
                    before.st_mtime_ns,
                    before.st_ctime_ns,
                ),
                "input_changed_during_read",
            )
            self.blobs[(role, rel)] = raw
            result["files"][rel] = {"sha256": sha(raw), "size_bytes": len(raw)}

    def raw(self, role, relative):
        relative_name(relative)
        key = (role, relative)
        if key not in self.blobs:
            missing(f"required_record_missing:{role}/{relative}")
        return self.blobs[key]

    def json(self, role, relative):
        return decode_json(self.raw(role, relative), f"{role}/{relative}")

    def manifest(self, role):
        manifest = self.json(role, "artifact-files.json")
        require(isinstance(manifest, dict), "invalid_artifact_manifest")
        actual = self.inventory[role]["files"]
        actual_names = set(actual) - {"artifact-files.json"}
        for name, digest in manifest.items():
            relative_name(name)
            require(
                isinstance(digest, str) and HASH.fullmatch(digest) is not None,
                "invalid_manifest_digest",
            )
        if set(manifest) - actual_names:
            missing("manifest_references_missing_files")
        require(actual_names == set(manifest), "unmanifested_record_files")
        for name, digest in manifest.items():
            require(actual[name]["sha256"] == digest, "artifact_file_hash_mismatch")


class Gate:
    def __init__(self, records, profile, *, backup_driver_revision=DEFAULT_BACKUP_DRIVER_REVISION):
        self.backup_driver_sha256 = select_backup_driver_sha256(backup_driver_revision)
        self.r = records
        self.profile = profile
        self.images = {}
        self.operations = []
        self.checks = {}
        self.cases = {}

    def ref(self, reference):
        require(isinstance(reference, dict), "invalid_record_reference")
        name = reference.get("record", reference.get("path"))
        raw = self.r.raw("backup", name)
        require(
            reference.get("sha256") == sha(raw) and reference.get("size_bytes") == len(raw),
            "record_reference_hash_or_size",
        )
        return self.r.json("backup", name)

    def old_roots(self, report):
        for role in ROLES[:-1]:
            before = self.ref(report["protected_sources_before"][role])
            after = self.ref(report["protected_sources_after"][role])
            require(before == after, "recorded_original_inventories_disagree")
            require(before["files"] == self.r.inventory[role]["files"], "protected_original_bytes")
        self.checks["actual_three_roots_match_both_backup_inventories"] = True

    def old_formats(self):
        paths = {
            "controls": "job-controls-smoke/report.json",
            "retention": "dataset-retention-smoke/report.json",
            "faults": "dataset-faults-smoke/report.json",
        }
        kinds = {
            "controls": "installed_job_controls_acceptance_v1",
            "retention": "installed_dataset_retention_acceptance_v1",
            "faults": "installed_dataset_fault_budget_acceptance_v1",
        }
        core = self.profile == "core"
        text_count = 0
        for role in ROLES[:-1]:
            report = self.r.json(role, paths[role])
            require(report.get("kind") == kinds[role], "old_report_kind")
            if role != "controls" and report.get("schema_version") != 1:
                missing("unsupported_old_report_version")
            if report.get("accepted") is not True:
                missing("upstream_qualification_incomplete")
            if role == "controls":
                require(report.get("core_only_profile") is core, "core_native_profile_mismatch")
                require(
                    report["scope"]["actual_native_controls"] is (not core), "native_scope_mismatch"
                )
                require(
                    report["scope"]["research_budget_reset"] is False, "research_budget_reset_claim"
                )
                if core:
                    require(report.get("native_lifecycle") is None, "core_claims_native_lifecycle")
                else:
                    if not isinstance(report.get("native_lifecycle"), dict):
                        missing("native_lifecycle_missing")
                    require(
                        report["native_lifecycle"]["research_after_ack_unchanged"] is True,
                        "ack_research_changed",
                    )
            elif role == "retention":
                require(
                    report.get("source_controls_core_only") is core, "retention_profile_mismatch"
                )
                require(
                    report["scope"]["new_native_calls"] == 0
                    and report["scope"]["new_research_slots"] == 0,
                    "retention_execution_claim",
                )
            else:
                require(
                    report["scope"]["source_controls_core_only"] is core, "fault_profile_mismatch"
                )
                require(
                    [item["case_id"] for item in report["observations"]]
                    == ["P01", "P02", "P03", "R01", "R02", "L01", "M01", "M02"],
                    "fault_matrix_incomplete",
                )
                require(
                    report["scope"]["new_native_calls"] == 0
                    and report["scope"]["new_research_slots"] == 0,
                    "fault_execution_claim",
                )
            transcripts = [
                name
                for name in self.r.inventory[role]["files"]
                if name.startswith("transcripts/") and name.endswith(".json")
            ]
            if not transcripts:
                missing("old_saved_transcripts_missing")
            for name in transcripts:
                saved = self.r.json(role, name)
                require(
                    isinstance(saved.get("entry"), list)
                    and saved["entry"]
                    and isinstance(saved.get("executable"), str),
                    "old_helper_entry",
                )
                require(
                    type(saved.get("exit_code")) is int
                    and saved["exit_code"] == saved.get("expected_exit_code"),
                    "old_observed_exit",
                )
                require(
                    isinstance(saved.get("stdout"), str) and isinstance(saved.get("stderr"), str),
                    "old_saved_text_format",
                )
                if saved.get("timed_out") is True:
                    missing("old_helper_timeout")
                text_count += 1
        self.checks["older_normalized_text_transcripts_checked"] = text_count
        self.checks["older_original_binary_streams_reconstructed"] = False

    def children(self, report):
        budget = report["budget"]
        if "limits" not in budget:
            missing("backup_operational_limits_missing")
        require(
            budget["limits"]
            == {
                "child_wait_seconds": 30,
                "children": 24,
                "operations": 32,
                "restore": 8,
                "shared_admission_wait_seconds": 180,
                "sqlite_backup": 8,
            },
            "backup_operational_limit_contract",
        )
        require(
            budget.get("children_charged") == 11 and budget.get("grants_charged") == [19, 3, 7],
            "fixed_parent_grants",
        )
        require(budget.get("raw_image_grants_charged_bytes") == 64 * MIB, "fixed_image_grants")
        require(0 <= budget["elapsed_seconds"] < 180, "backup_shared_elapsed")
        charges = [0, 0, 0]
        image_grants = 0
        actual = {}
        self.child_outputs = {}
        require(len(budget["children"]) == 11, "fixed_child_count")
        for index, expected_case in enumerate(CHILD_CASES, 1):
            number = f"{index:04d}"
            admitted = self.r.json("backup", f"transcripts/{number}-admission.json")
            started = self.r.json("backup", f"transcripts/{number}-started.json")
            done = self.r.json("backup", f"transcripts/{number}-completion.json")
            require(
                admitted["case"] == expected_case
                and done["case"] == expected_case
                and admitted["number"] == number,
                "child_case_binding",
            )
            require(
                admitted["pid"] is None
                and admitted["started"] is False
                and admitted["actual_execution"] == "UNKNOWN",
                "precharge_before_launch",
            )
            if (
                done.get("started") is not True
                or done.get("pid") is None
                or done.get("exit_code") is None
                or done.get("actual_execution") in (None, "UNKNOWN")
            ):
                missing("unknown_actual_helper_execution")
            require(integer(done["pid"]) and started["pid"] == done["pid"], "child_actual_pid")
            require(
                done["exit_code"] == 0 and done["actual_execution"] == "COMPLETED",
                "child_actual_exit",
            )
            if (
                done.get("timed_out")
                or done.get("output_complete") is not True
                or done.get("cleanup") is not None
            ):
                missing("incomplete_backup_child")
            for entry in (admitted, done):
                require(
                    entry["driver_sha256"] == self.backup_driver_sha256
                    and len(entry["entry"]) == 3
                    and sha(entry["entry"][2].encode()) == self.backup_driver_sha256,
                    "backup_helper_driver_pin",
                )
            require(
                done["argv"][0] == report["interpreter_identity"]["executable"]
                and done["argv"][1:3] == ["-I", "-B"],
                "isolated_helper_argv",
            )
            grant = admitted["grant_charged"]
            require(
                len(grant) == 3 and all(integer(value) for value in grant), "invalid_child_grant"
            )
            require(
                admitted["charged_child"] == index
                and admitted["argv"] == started["argv"] == done["argv"],
                "child_stage_argv",
            )
            argv = done["argv"]
            require(
                argv.count("--driver-sha256") == 1
                and argv[argv.index("--worker") + 1] == expected_case
                and json.loads(argv[argv.index("--grant") + 1]) == grant
                and argv[argv.index("--driver-sha256") + 1] == self.backup_driver_sha256,
                "child_argv_admission_binding",
            )
            image_grant = admitted["image_grant_charged"]
            require(
                integer(image_grant)
                and image_grant <= 8 * MIB
                and int(argv[argv.index("--image-limit") + 1]) == image_grant,
                "child_image_grant_binding",
            )
            image_grants += image_grant
            charges = [a + b for a, b in zip(charges, grant, strict=True)]
            require(admitted["parent_grants_charged"] == charges, "retained_parent_precharge")
            streams = {}
            for label in ("stdout", "stderr"):
                reference = done[label + "_raw"]
                raw = self.r.raw("backup", reference["path"])
                require(
                    reference["sha256"] == sha(raw) and reference["size_bytes"] == len(raw),
                    "binary_stream_ref",
                )
                if reference.get("complete") is not True:
                    missing("binary_stream_incomplete")
                streams[label] = raw
            require(
                not streams["stderr"] and len(streams["stdout"]) <= MIB, "backup_stream_outcome"
            )
            output = self.r.json("backup", done["stdout_raw"]["path"])
            require(isinstance(output, dict), "invalid_helper_result")
            self.child_outputs[expected_case] = output
            if expected_case == "holder":
                require(
                    output.get("pid") == done["pid"] and output.get("released") is True,
                    "holder_process_exit_binding",
                )
            if expected_case not in ("identity", "holder"):
                if not isinstance(output.get("actual"), dict) or not isinstance(
                    output.get("charged"), list
                ):
                    missing("unknown_actual_helper_counters")
                if not isinstance(done.get("actual_operation_counters"), dict):
                    missing("unknown_actual_completion_counters")
                require(
                    output["actual"] == done["actual_operation_counters"],
                    "actual_counter_raw_binding",
                )
                charged = output["charged"]
                require(
                    len(charged) == 3
                    and all(
                        integer(value) and value <= cap
                        for value, cap in zip(charged, grant, strict=True)
                    ),
                    "child_charged_exceeds_parent_grant",
                )
                counters = output["actual"]
                require(
                    all(integer(value) for value in counters.values()), "invalid_actual_counter"
                )
                require(
                    counters["operations_returned"] <= counters["operations_started"] <= charged[0]
                    and counters["sqlite_backup_completed"]
                    <= counters["sqlite_backup_started"]
                    <= charged[1]
                    and counters["restore_publications"]
                    <= counters["restore_attempts_started"]
                    <= charged[2],
                    "actual_exceeds_charged",
                )
                for key, value in counters.items():
                    actual[key] = actual.get(key, 0) + value
            observed = budget["children"][index - 1]
            if (
                observed.get("actual_execution") in (None, "UNKNOWN")
                or observed.get("exit_code") is None
            ):
                missing("unknown_actual_budget_child")
            require(
                observed["number"] == number
                and observed["pid"] == done["pid"]
                and observed["exit_code"] == 0
                and observed["grant_charged"] == grant,
                "budget_child_binding",
            )
            require(observed["actual_execution"] == "COMPLETED", "budget_actual_execution_binding")
            require(
                observed["actual_operation_counters"] == done["actual_operation_counters"],
                "budget_actual_counter_binding",
            )
        require(charges == [19, 3, 7] and image_grants == 64 * MIB, "summed_grants")
        expected = {
            "operations_returned": 19,
            "operations_started": 19,
            "sqlite_backup_started": 3,
            "sqlite_backup_completed": 3,
            "restore_attempts_started": 7,
            "restore_publications": 3,
        }
        require(actual == expected, "summed_actual_counters")
        transcript_bytes = sum(
            fact["size_bytes"]
            for name, fact in self.r.inventory["backup"]["files"].items()
            if name.startswith("transcripts/")
        )
        require(
            transcript_bytes == budget["transcript_bytes_charged"] and transcript_bytes <= 8 * MIB,
            "all_transcript_bytes_charged",
        )
        require(
            self.child_outputs["identity"] == report["interpreter_identity"], "raw_identity_binding"
        )
        self.checks["actual_counters"] = actual

    def image(self, obj, case_directory):
        prefix = case_directory + "/" + relative_name(obj["image"]) + "/"
        if prefix in self.images:
            require(self.images[prefix]["files"] == obj["files"], "duplicate_image_conflict")
            return
        names = {
            name[len(prefix) :]
            for name in self.r.inventory["backup"]["files"]
            if name.startswith(prefix)
        }
        require(names == set(obj["files"]), "image_membership")
        total = 0
        for name, fact in obj["files"].items():
            raw = self.r.raw("backup", prefix + relative_name(name))
            require(
                sha(raw) == fact["sha256"] and len(raw) == fact["size_bytes"],
                "raw_image_hash_or_size",
            )
            require(
                len(obj["fingerprints"][name]) == 6
                and all(integer(n) for n in obj["fingerprints"][name]),
                "remote_fingerprint_shape",
            )
            total += len(raw)
        require(obj.get("sqlite_opened") is False, "raw_image_sql_claim")
        self.images[prefix] = {"bytes": total, "files": obj["files"]}

    def recurse_images(self, obj, directory):
        if isinstance(obj, dict):
            if isinstance(obj.get("image"), str) and "files" in obj and "fingerprints" in obj:
                self.image(obj, directory)
            for value in obj.values():
                self.recurse_images(value, directory)
        elif isinstance(obj, list):
            for value in obj:
                self.recurse_images(value, directory)

    def case_records(self, report):
        if len(report.get("observations", [])) != 8:
            missing("required_fixed_case_missing")
        for expected, reference in zip(CASES, report["observations"], strict=True):
            data = self.ref(reference)
            require(
                reference["case_id"] == expected and data["case_id"] == expected,
                "fixed_case_order_or_identity",
            )
            require(
                data["actual"] == reference["actual"] and data["charged"] == reference["charged"],
                "case_accounting_reference",
            )
            output = self.child_outputs[expected]
            for key, value in output.items():
                require(data.get(key) == value, "case_raw_stdout_binding")
            self.cases[expected] = data
            directory = str(PurePosixPath(reference["record"]).parent)
            self.recurse_images(data, directory)
            for item in data["observations"]:
                operation = item.get("operation", item)
                require(
                    operation["events"]["forbidden_payload_attempts"] == 0,
                    "forbidden_payload_access",
                )
                if "source_after" in operation:
                    require(
                        operation["source_before"] == operation["source_after"],
                        "source_backup_phase_changed",
                    )
                for summary, image in (
                    ("source_before", "source_image_before"),
                    ("prepared", "prepared_image"),
                ):
                    if image in operation:
                        require(
                            operation[summary]["files"] == operation[image]["files"],
                            "snapshot_image_binding",
                        )
                if "prepared" in operation:
                    require(
                        operation["source_before"]["catalog_rows"]
                        == operation["prepared"]["catalog_rows"],
                        "logical_catalog_record_mismatch",
                    )
                if operation["kind"] == "backup" and operation["outcome"] == "COMPLETED":
                    backup = operation["sqlite_backup"]
                    require(
                        backup["started"] is True
                        and backup["completed"] is True
                        and backup["progress"][-1][0:2] == [101, 0],
                        "actual_sqlite_backup_not_completed",
                    )
                    require(
                        operation["source_before"]["catalog_rows"]
                        == operation["prepared"]["catalog_rows"],
                        "logical_catalog_record_mismatch",
                    )
                self.operations.append(operation)
        require(len(self.operations) == 19, "fixed_operation_count")
        image_bytes = sum(value["bytes"] for value in self.images.values())
        declared = (
            sum(item["raw_image_bytes"] for item in report["observations"])
            + self.cases["B02"]["prepared"]["raw_image_bytes"]
        )
        require(image_bytes == declared and image_bytes <= 64 * MIB, "raw_image_accounting")
        self.checks["raw_image_bytes"] = image_bytes
        self.checks["raw_image_snapshots"] = len(self.images)

    def image_raw(self, case, image, name):
        return self.r.raw(
            "backup", f"cases/{case}/{relative_name(image['image'])}/{relative_name(name)}"
        )

    def positive(self):
        data = self.cases["B01"]
        backup, restored = data["observations"]
        require(
            backup["kind"] == "backup"
            and restored["kind"] == "restore"
            and backup["outcome"] == restored["outcome"] == "COMPLETED",
            "positive_roundtrip",
        )
        physical = backup["source_before"]["files"]
        manifests = [name for name in physical if name.startswith("manifests/")]
        objects = [name for name in physical if name.startswith("objects/sha256/")]
        rows = backup["source_before"]["catalog_rows"]
        require(
            len(manifests) == 3 and len(objects) == 8 and len(rows) == 2,
            "full_physical_reference_fixture",
        )
        references = set()
        parsed = {}
        for name in objects:
            require(
                sha(self.image_raw("B01", backup["source_image_before"], name))
                == name.rsplit("/", 1)[1],
                "physical_cas_hash",
            )
        for name in manifests:
            raw = self.image_raw("B01", backup["source_image_before"], name)
            identity = name.rsplit("/", 1)[1][:-5]
            require(sha(raw) == identity, "physical_manifest_hash")
            document = decode_json(raw, "B01 physical manifest")
            require(
                canonical(document) == raw
                and document["schema_version"] == 1
                and set(document["objects"]) == {"raw", "normalized", "report"},
                "canonical_manifest_shape",
            )
            parsed[identity] = (document, raw)
            for role, ref in document["objects"].items():
                require(ref["ref"] == "objects/sha256/" + ref["sha256"], "restricted_cas_reference")
                body = self.image_raw("B01", backup["source_image_before"], ref["ref"])
                require(
                    sha(body) == ref["sha256"] and len(body) == ref["size_bytes"],
                    "complete_role_bytes",
                )
                if role == "report":
                    report = decode_json(body, "B01 physical report")
                    require(
                        isinstance(report, dict) and canonical(report) == body, "canonical_report"
                    )
                references.add(ref["sha256"])
        ids = [row[0] for row in rows]
        require(all(row[0] == row[1] and row[2] == 1 for row in rows), "sealed_catalog_rows")
        require(
            len(set(parsed) - set(ids)) == 1
            and len([name for name in objects if name.rsplit("/", 1)[1] not in references]) == 1,
            "unindexed_manifest_and_orphan",
        )
        for operation in (backup, restored):
            expected_content = {
                name: fact
                for name, fact in operation["source_before"]["files"].items()
                if name != "catalog.sqlite3"
            }
            require(
                expected_content
                == {
                    name: fact
                    for name, fact in operation["prepared"]["files"].items()
                    if name != "catalog.sqlite3"
                },
                "physical_closure_not_preserved",
            )
        source = data["source_public_read"]
        target = data["restored_public_read"]
        require(
            source["source_create"] is False
            and source["preparation"] is None
            and source["later_catalog_rows"] == "UNKNOWN"
            and source["later_rows_queried"] is False,
            "source_public_lifecycle",
        )
        require(
            target["preparation"]["declared_restored_copy_rw_initialization"] is True
            and "after_preparation_before_read" in target["preparation"],
            "restored_preparation_phase",
        )
        require(
            source["values"] == target["values"] and set(source["values"]) == set(ids),
            "public_read_values",
        )
        for identity, value in source["values"].items():
            document, raw = parsed[identity]
            require(
                value["manifest"] == document
                and bytes.fromhex(value["artifacts"]["dataset_manifest"]) == raw,
                "public_manifest_bytes",
            )
            for role, ref in document["objects"].items():
                require(
                    bytes.fromhex(value["artifacts"][role])
                    == self.image_raw("B01", backup["source_image_before"], ref["ref"]),
                    "public_exact_role_bytes",
                )
        self.checks["positive_physical_and_public_content"] = {
            "indexed": 2,
            "manifests": 3,
            "CAS": 8,
            "unindexed": 1,
            "orphan": 1,
        }

    def negatives(self):
        holder = self.cases["B02"]
        ready = holder["holder_ready"]
        require(
            ready == self.r.json("backup", "cases/B02/holder-ready.json")
            and ready["pid"] == holder["holder_result"]["pid"]
            and holder["holder_result"]["released"] is True
            and ready["lock"] == "EX"
            and integer(ready["device"])
            and integer(ready["inode"]),
            "holder_identity_or_release",
        )
        require(
            ready
            == {
                key: value
                for key, value in self.child_outputs["holder"].items()
                if key != "released"
            },
            "actual_holder_stdout",
        )
        for case in ("B02", "B03", "B06"):
            for item in self.cases[case]["observations"]:
                operation = item["operation"]
                require(
                    operation["outcome"] == "REFUSED"
                    and operation["published"] is False
                    and all(value == 0 for value in operation["events"].values()),
                    "early_admission_refusal",
                )
                require(
                    item["before"]["files"] == item["after"]["files"]
                    and item["before"]["fingerprints"] == item["after"]["fingerprints"],
                    "refused_original_changed",
                )
        require(
            len(self.cases["B03"]["observations"]) == 3
            and len(self.cases["B04"]["observations"]) == 2
            and len(self.cases["B05"]["observations"]) == 2,
            "negative_variant_count",
        )
        for marker, item in zip(
            ("catalog.sqlite3-wal", "catalog.sqlite3-shm", "catalog.sqlite3-journal"),
            self.cases["B03"]["observations"],
            strict=True,
        ):
            require(
                self.image_raw("B03", item["before"], marker)
                == b"explicit synthetic sidecar admission marker\n",
                "sidecar_marker_bytes",
            )
        for index, item in enumerate(self.cases["B04"]["observations"]):
            require(
                item["operation"]["outcome"] == "REFUSED"
                and item["before"]["files"] == item["after"]["files"],
                "invalid_content_not_preserved",
            )
            absent = []
            broken = []
            for name in item["before"]["files"]:
                if not name.startswith("manifests/"):
                    continue
                document = decode_json(
                    self.image_raw("B04", item["before"], name), "B04 physical manifest"
                )
                for reference in document["objects"].values():
                    fact = item["before"]["files"].get(reference["ref"])
                    if fact is None:
                        absent.append(reference)
                    elif fact["sha256"] != reference["sha256"]:
                        broken.append(reference)
            require(
                (len(absent), len(broken)) == ((1, 0) if index == 0 else (0, 1)),
                "actual_missing_or_corrupt_reference",
            )
            if broken:
                reference = broken[0]
                raw = self.image_raw("B04", item["before"], reference["ref"])
                known = self.image_raw(
                    "B01",
                    self.cases["B01"]["observations"][0]["source_image_before"],
                    reference["ref"],
                )
                require(
                    len(raw) == len(known) == reference["size_bytes"]
                    and sum(a != b for a, b in zip(raw, known, strict=True)) == 1,
                    "actual_same_size_one_byte_damage",
                )
        for version, item in zip((0, 2), self.cases["B05"]["observations"], strict=True):
            raw = self.image_raw("B05", item["before"], "catalog.sqlite3")
            require(
                raw[:16] == b"SQLite format 3\0"
                and int.from_bytes(raw[60:64], "big") == version
                and int.from_bytes(raw[68:72], "big") == 0x54574453,
                "actual_unsupported_catalog_header",
            )
            manifest_names = [
                name for name in item["before"]["files"] if name.startswith("manifests/")
            ]
            require(
                manifest_names
                and any(name.rsplit("/", 1)[1][:-5].encode() in raw for name in manifest_names),
                "unsupported_catalog_not_nonempty",
            )
            require(
                item["operation"]["outcome"] == "REFUSED"
                and item["before"]["files"] == item["after"]["files"],
                "unsupported_original_changed",
            )
        mixed = self.cases["B06"]["observations"][0]
        require(
            self.image_raw("B06", mixed["before"], "reservations/marker.txt")
            == b"synthetic mixed namespace, never an authority\n",
            "mixed_namespace_marker",
        )
        existing = self.cases["B07"]["observations"]
        require(
            len(existing) == 5 and existing[0]["outcome"] == existing[1]["outcome"] == "COMPLETED",
            "new_restore_success",
        )
        for item in existing[2:]:
            require(
                item["before"] == item["after"]
                and item["operation"]["diagnostic"] == "destination_exists"
                and item["operation"]["outcome"] == "REFUSED"
                and not item["operation"]["published"],
                "existing_target_overwritten",
            )
        _, partial, uncertain = self.cases["B08"]["observations"]
        hit = partial["fault_hits"][0]
        require(
            partial["outcome"] == "NOT_PUBLISHED"
            and partial["published"] is False
            and hit["origin"] == "injected_boundary"
            and hit["errno"] == 28
            and 0 < hit["written"] == hit["actual_partial_size"] < hit["requested"],
            "partial_prefix_boundary",
        )
        prefix = self.image_raw("B08", partial["stage_preserved"], hit["file"])
        source = self.image_raw("B08", partial["source_image_before"], hit["file"])
        require(
            len(prefix) == hit["written"] and prefix == source[: len(prefix)],
            "actual_copied_prefix",
        )
        require(
            not any(
                name.startswith("cases/B08/prefix_enospc/")
                for name in self.r.inventory["backup"]["files"]
            ),
            "partial_final_target_present",
        )
        require(
            uncertain["outcome"] == "IO_UNCONFIRMED"
            and uncertain["published"] is True
            and uncertain["durability"] == "UNKNOWN"
            and uncertain["fault_hits"][0]["errno"] == 5
            and uncertain["fault_hits"][0]["operation"] == "private_parent_fsync",
            "B08_postpublish_unknown",
        )
        require(
            uncertain["independent_content_readback"]["values"]
            == self.cases["B01"]["source_public_read"]["values"],
            "uncertain_complete_content_readback",
        )
        require(
            uncertain["prepared"]["files"]
            == uncertain["target_image"]["files"]
            == uncertain["independent_content_readback"]["before"]["files"],
            "uncertain_target_complete_before_read",
        )
        outcomes = {}
        for operation in self.operations:
            outcomes[operation["outcome"]] = outcomes.get(operation["outcome"], 0) + 1
        require(
            outcomes == {"COMPLETED": 5, "REFUSED": 12, "NOT_PUBLISHED": 1, "IO_UNCONFIRMED": 1},
            "fixed_operation_outcomes",
        )
        self.checks["operation_outcomes"] = outcomes
        self.checks["restore_outcomes"] = {
            "attempts": 7,
            "publications": 3,
            "COMPLETED": 2,
            "postpublish_UNKNOWN": 1,
        }

    def run(self):
        for role in ROLES:
            self.r.manifest(role)
        report = self.r.json("backup", "report.json")
        if report.get("schema_version") != 1:
            missing("unsupported_backup_report_version")
        require(report.get("kind") == "installed_dataset_backup_rehearsal_v1", "backup_report_kind")
        if report.get("accepted") is not True or report.get("failure") is not None:
            missing("backup_qualification_incomplete")
        require(
            report.get("source_driver_sha256") == self.backup_driver_sha256,
            "backup_report_driver_pin",
        )
        require(
            report["scope"]
            == {
                "beta": False,
                "external_humans": "PENDING",
                "fixture_only": True,
                "m1": "DISABLED",
                "product_backup_api": False,
                "research_execution": False,
            },
            "backup_scope",
        )
        self.old_roots(report)
        self.old_formats()
        self.children(report)
        self.case_records(report)
        self.positive()
        self.negatives()


def compact(inventory):
    return {
        role: {
            "files": {
                name: [fact["sha256"], fact["size_bytes"]] for name, fact in data["files"].items()
            },
            "directories": data["directories"],
        }
        for role, data in inventory.items()
    }


def check_recovery(
    profile, roots, budget=None, *, backup_driver_revision=DEFAULT_BACKUP_DRIVER_REVISION
):
    try:
        backup_driver_sha256 = select_backup_driver_sha256(backup_driver_revision)
    except EvidenceProblem as error:
        return _recovery_report(
            profile,
            "UNKNOWN",
            None,
            None,
            None,
            {},
            [{"status": error.status, "diagnostic": error.diagnostic}],
        )
    meter = ReadBudget(parent=budget)
    normalized = {role: Path(roots[role]).absolute() for role in ROLES}
    before = Records(normalized, meter)
    after = Records(normalized, meter)
    issues = []
    checks = {}
    try:
        if profile not in PROFILES:
            missing("unsupported_profile")
        values = list(normalized.values())
        require(
            all(
                not a.is_relative_to(b) and not b.is_relative_to(a)
                for i, a in enumerate(values)
                for b in values[i + 1 :]
            ),
            "input_roots_overlap",
        )
        before.capture()
        gate = Gate(before, profile, backup_driver_revision=backup_driver_revision)
        checks = gate.checks
        gate.run()
        checks = gate.checks
    except EvidenceProblem as error:
        issues.append({"status": error.status, "diagnostic": error.diagnostic})
    except (OSError, KeyError, IndexError) as error:
        issues.append(
            {
                "status": INSUFFICIENT,
                "diagnostic": f"missing_or_unreadable_evidence:{type(error).__name__}:{error}",
            }
        )
    except (TypeError, ValueError) as error:
        issues.append(
            {
                "status": REJECTED,
                "diagnostic": f"invalid_record_value:{type(error).__name__}:{error}",
            }
        )
    finally:
        try:
            after.capture()
        except EvidenceProblem as error:
            issues.append(
                {"status": error.status, "diagnostic": "after_inventory:" + error.diagnostic}
            )
        except OSError as error:
            issues.append(
                {
                    "status": INSUFFICIENT,
                    "diagnostic": f"after_inventory:{type(error).__name__}:{error}",
                }
            )
        if before.complete and after.complete and before.inventory != after.inventory:
            issues.append(
                {"status": REJECTED, "diagnostic": "checker_changed_or_observed_changed_inputs"}
            )
    return _recovery_report(profile, backup_driver_sha256, meter, before, after, checks, issues)


def _recovery_report(profile, backup_driver_sha256, meter, before, after, checks, issues):
    before_complete = before.complete if before is not None else False
    after_complete = after.complete if after is not None else False
    status = (
        REJECTED
        if any(item["status"] == REJECTED for item in issues)
        else INSUFFICIENT
        if issues
        else PASS
    )
    return {
        "kind": "minimum_reference_recovery_gate_v1",
        "schema_version": 1,
        "status": status,
        "profile": profile,
        "backup_driver_sha256": backup_driver_sha256,
        "checks": checks,
        "issues": issues,
        "inputs_before": compact(before.inventory) if before is not None else {},
        "inputs_after": compact(after.inventory) if after is not None else {},
        "inventory_complete": {"before": before_complete, "after": after_complete},
        "inputs_unchanged": before.inventory == after.inventory
        if before_complete and after_complete
        else "UNKNOWN",
        "budget": {
            "read_bytes_charged": meter.charged if meter is not None else 0,
            "read_bytes_confirmed": meter.confirmed if meter is not None else 0,
            "elapsed_seconds": meter.clock() - meter.started if meter is not None else 0,
            "per_invocation_limit": meter.limit if meter is not None else 256 * MIB,
            "read_deadline_seconds": 30,
            "regular_file_limit": 4096,
            "directory_limit": 4096,
        },
        "scope": {
            "trusted_current_CI_consistency_only": True,
            "source_authenticity_attested": False,
            "SQLite_opened": False,
            "subprocesses": 0,
            "native_calls": 0,
            "network_calls": 0,
            "all_Job_campaign_recoveries_replayed": False,
            "legacy_facet_ingested": False,
            "product_backup_API": False,
            "beta": False,
            "M1": "DISABLED",
            "external_humans": "PENDING",
            "security": "NOT_PERFORMED",
        },
    }


def exit_for(report):
    return EXITS[report["status"]]


def write_report(path, report, roots=()):
    original = Path(path)
    if original.exists() or original.is_symlink():
        raise FileExistsError("Recovery gate output must be NEW")
    destination = original.resolve()
    if any(destination.is_relative_to(Path(root).resolve()) for root in roots):
        raise ValueError("Recovery gate report must be disjoint from inputs")
    raw = canonical(report)
    if len(raw) > MIB:
        missing("report_size_limit")
    with destination.open("xb") as stream:
        if stream.write(raw) != len(raw):
            raise OSError("Incomplete recovery gate report write")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument(
        "--backup-driver-revision",
        choices=tuple(BACKUP_DRIVER_REVISIONS),
        default=DEFAULT_BACKUP_DRIVER_REVISION,
    )
    for role in ROLES:
        parser.add_argument("--" + role + "-records", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    roots = {role: getattr(args, role + "_records") for role in ROLES}
    report = check_recovery(args.profile, roots, backup_driver_revision=args.backup_driver_revision)
    try:
        write_report(args.report, report, roots.values())
    except (OSError, ValueError) as error:
        sys.stderr.write(
            json.dumps({"status": INSUFFICIENT, "report_persisted": False, "error": str(error)})
            + "\n"
        )
        return 2
    return exit_for(report)


if __name__ == "__main__":
    raise SystemExit(main())
