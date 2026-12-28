#!/usr/bin/env python3
"""Four installed CLI derivations plus four independent readers in one 60s budget."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

CONTRACT_SHA256 = "3dc298dd5601d47bee21f48b2eb21e0a6d0240d0a44b34b23e8b00b1a36aeb31"
SHARED_SECONDS = 60
MAX_OUTPUT = 2101248

READER = """
import hashlib, json, pathlib, sys
import tickwitness
from tickwitness.domain.data_evidence.spot_source_mapping_verify import verify_synthetic_spot_bundle
request=pathlib.Path(sys.argv[1]).read_bytes()
transport=json.loads(pathlib.Path(sys.argv[2]).read_bytes())
bundle=verify_synthetic_spot_bundle(
    request,transport['observations_jsonl'].encode(),
    transport['crosswalk_jsonl'].encode(),transport['manifest_json'].encode()
)
print(json.dumps({
    'request_sha256':bundle.request_sha256,
    'manifest_sha256':hashlib.sha256(bundle.manifest_bytes).hexdigest(),
    'package_file':str(pathlib.Path(tickwitness.__file__).resolve())
},sort_keys=True))
"""


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)


def encode_lines(rows):
    return b"".join(canonical(row) + b"\n" for row in rows).decode()


def cases(fixture):
    events = [json.loads(row) for row in fixture["source_events_jsonl"].splitlines()]
    parents = [json.loads(row) for row in fixture["parent_dispositions_jsonl"].splitlines()]
    book = copy.deepcopy(fixture)
    book["case_id"] = "original_book"
    book["source_events_jsonl"] = encode_lines(events[:2])
    book["parent_dispositions_jsonl"] = encode_lines(parents[:4])
    rejected = copy.deepcopy(book)
    rejected["case_id"] = "original_all_rejected"
    invalid = copy.deepcopy(events[0])
    invalid["receive_timestamp"] = "1970-02-30T00:00:00Z"
    rejected["source_events_jsonl"] = encode_lines([invalid])
    rejected["parent_dispositions_jsonl"] = encode_lines(parents[:2])
    precision = copy.deepcopy(fixture)
    precision["case_id"] = "original_atomic_precision"
    precision_events = copy.deepcopy(events)
    precision_events[1]["price"] = "9" * 80
    precision["source_events_jsonl"] = encode_lines(precision_events)
    return {
        "six_variants": fixture,
        "book_batch": book,
        "all_rejected": rejected,
        "atomic_precision": precision,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    arguments = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    work = arguments.work_dir.resolve()
    require(not work.is_relative_to(source), "Smoke directory must be outside checkout")
    require(not work.exists(), "Smoke directory must be new")
    work.mkdir(parents=True)
    fixture = json.loads((source / "examples/spot-source-mapping.synthetic.json").read_bytes())
    environment = {
        key: value for key, value in os.environ.items() if key not in {"PYTHONPATH", "PYTHONHOME"}
    }
    started = time.monotonic()
    deadline = started + SHARED_SECONDS
    evidence = []
    attempts = 0

    def invoke(command, stem):
        nonlocal attempts
        remaining = deadline - time.monotonic()
        require(remaining > 0 and attempts < 8, "Original shared child budget exhausted")
        attempts += 1
        completed = subprocess.run(
            command, cwd=work, env=environment, capture_output=True, timeout=remaining, check=False
        )
        save(work / (stem + ".stdout"), completed.stdout)
        save(work / (stem + ".stderr"), completed.stderr)
        require(
            completed.returncode == 0, "Installed derivation/reader failed; retained stdout/stderr"
        )
        require(not completed.stderr, "Installed child emitted stderr")
        require(len(completed.stdout) <= MAX_OUTPUT, "Installed child output exceeded bound")
        return completed.stdout

    for name, request in cases(fixture).items():
        raw = canonical(request)
        input_path = work / (name + ".json")
        save(input_path, raw)
        stdout = invoke(
            [
                str(arguments.python),
                "-I",
                "-m",
                "tickwitness",
                "map-synthetic-spot",
                input_path.name,
                "--input-root",
                str(work),
            ],
            name,
        )
        transport = json.loads(stdout)
        require(
            stdout == canonical(transport), "CLI did not retain exact no-LF canonical transport"
        )
        require(transport["contract_sha256"] == CONTRACT_SHA256, "Installed contract changed")
        require(transport["request_sha256"] == digest(raw), "Original input bytes not bound")
        for key, suffix in (
            ("observations_jsonl", "observations.jsonl"),
            ("crosswalk_jsonl", "crosswalk.jsonl"),
            ("manifest_json", "manifest.json"),
        ):
            save(work / (name + "." + suffix), transport[key].encode())
        manifest = json.loads(transport["manifest_json"])
        observations = [json.loads(row) for row in transport["observations_jsonl"].splitlines()]
        crosswalk = [json.loads(row) for row in transport["crosswalk_jsonl"].splitlines()]
        mapped = sum(row["class"] != "REJECTED_WITH_REASON" for row in crosswalk)
        rejected = len(crosswalk) - mapped
        require(
            len(crosswalk) == len(request["source_events_jsonl"].splitlines()),
            "Source occurrence partition incomplete",
        )
        require(manifest["accounting"]["source_events"] == len(crosswalk), "Manifest count changed")
        require(
            manifest["accounting"]["mapped_events"] == mapped
            and manifest["accounting"]["rejected_events"] == rejected,
            "Manifest partition changed",
        )
        require(
            manifest["gates"]["M1"] == "DISABLED" and manifest["gates"]["model"] == "PAUSED",
            "Closed gate changed",
        )
        require(
            manifest["gates"]["DataReady"] is False
            and manifest["gates"]["original_budget_reset"] is False,
            "Authority changed",
        )
        if name == "six_variants":
            require(len(observations) == 8, "Six-variant complete carrier accounting changed")
            require(
                {row["kind"] for row in observations}
                == {
                    "book_batch",
                    "new_trade",
                    "historical_trade_seed",
                    "instrument_rule",
                    "source_control",
                    "segment_boundary",
                },
                "Not all six variants derived",
            )
            require(mapped == 6 and rejected == 0, "Six-variant source partition changed")
        elif name == "book_batch":
            batches = [row for row in observations if row["kind"] == "book_batch"]
            require(
                len(batches) == 1 and len(batches[0]["payload"]["rows"]) == 2,
                "Atomic book batch split or lost rows",
            )
            require(
                [row["row_index"] for row in batches[0]["source_rows"]] == [0, 2],
                "Original row gap was renumbered",
            )
        elif name == "all_rejected":
            require(
                not observations and rejected == 1 and mapped == 0,
                "Rejected-only mapping invented records",
            )
        else:
            require(
                rejected == 2 and mapped == 4, "Product precision did not reject whole book carrier"
            )
            require(
                all(row["kind"] != "book_batch" for row in observations),
                "Rejected book was partially emitted",
            )
        require(
            manifest["outcome"]
            == ("FULL_MAPPED" if rejected == 0 else "COMPLETE_ACCOUNTED_WITH_REJECTIONS"),
            "Outcome changed",
        )
        reader = json.loads(
            invoke(
                [
                    str(arguments.python),
                    "-I",
                    "-c",
                    READER,
                    str(input_path),
                    str(work / (name + ".stdout")),
                ],
                name + ".reader",
            )
        )
        require(reader["request_sha256"] == digest(raw), "Reader did not bind original request")
        require(
            reader["manifest_sha256"] == digest(transport["manifest_json"].encode()),
            "Reader artifact bytes changed",
        )
        require(
            not Path(reader["package_file"]).is_relative_to(source),
            "Reader imported checkout instead of installed wheel",
        )
        evidence.append(
            {
                "name": name,
                "request_sha256": digest(raw),
                "transport_sha256": digest(stdout),
                "manifest_sha256": reader["manifest_sha256"],
                "mapped": mapped,
                "rejected": rejected,
                "outcome": manifest["outcome"],
                "independent_reader": "PASS",
                "package_file": reader["package_file"],
            }
        )
    elapsed = time.monotonic() - started
    require(
        attempts == 8 and elapsed <= SHARED_SECONDS,
        "Child count or original shared deadline changed",
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "contract_sha256": CONTRACT_SHA256,
                "shared_seconds": SHARED_SECONDS,
                "elapsed_ms": int(elapsed * 1000),
                "child_attempts": attempts,
                "cases": evidence,
                "source_checkout_imported": False,
                "model": "PAUSED",
                "M1": "DISABLED",
                "original_budget_reset": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
