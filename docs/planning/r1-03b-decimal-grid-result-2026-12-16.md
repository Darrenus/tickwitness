# R1-03b observed result: exact declared tick and lot grids

Date: 2026-12-16 Asia/Singapore. Execution [#146](https://github.com/Darrenus/tickwitness/issues/146). This is a four-hour preparation forecast within the original R1-03 fourteen hours. R1 remains 32h: 10h accepted, 4h selected and 18h uncommitted. Actual effort is UNMEASURED.

## Observed remote result

The [contract](../contracts/decimal-grid-inspection-v1.md), [ADR0071](../adr/0071-exact-declared-grid-preflight.md) and [plan](r1-03b-decimal-grid-2026-12-16.md) were separately published and exactly read back at 9e5e8a710eddcef50c9d35e5123db27f9aa7041c before implementation.

[Core controls 49810954983](https://github.com/Darrenus/tickwitness/actions/runs/49810954983) actually passed on source 7f055a9a8479da3794dcb40ce31f71af1979b45e / tree 8a48cbbb72506a853f4efdc7817530b1c55ffc94. All 221 focused tests passed in 1.80s; Ruff checks and formatting passed for eight files, and strict mypy passed for 178 source files. The separate standalone example step executed two installed CLI subprocesses successfully.

The first source e98c81c6be1dd29c7f445e536b6de782b5a6b4e3 failed [controls 49810409089](https://github.com/Darrenus/tickwitness/actions/runs/49810409089) on eight E501 line-length errors. Its tests, typing and example were skipped. The original remote formatter patch was applied without running a local formatter. Failure logs and both runs' original artifacts are retained. No arithmetic rule, input limit or test oracle was relaxed.

The final candidate must obtain its own full PR qualification and owner acceptance. Earlier core success is not inherited as final package or cross-platform qualification; those actual results belong in the PR and audit.

## Actual CLI behavior

[The original synthetic walkthrough](../../examples/decimal-grid/README.md) calls the installed CLI from a new directory using isolated Python, fixed arguments and a bounded subprocess timeout. It records original stdout, binds actual input hashes and checks that original and copied input bytes remain unchanged.

Under declared increments 0.005 and 0.0001:

| Sample | Exact result |
| --- | --- |
| Price 99.995, quantity 0.0003 | 19999 ticks and 3 lots |
| Price 100, quantity 0 | 20000 ticks and zero lots |
| Price 99.999, quantity 0.00035 | Off-grid ratios 99999/5 and 7/2; no integer substitutes |
| Price 9223372036854775808, quantity 0 | Exact price count 1844674407370955161600 exceeds INT64; zero quantity remains representable |

The positive invocation completed with zero findings. The negative invocation retained all four scalar results with three findings. Both exited zero, so callers must inspect status and finding_count. Invalid input refuses the whole request with exit 2 and structured stderr.

Original stdout is copied byte-for-byte in the [positive receipt](../../examples/decimal-grid/observed/2026-12-16-49810954983/positive.json.receipt.json), [negative receipt](../../examples/decimal-grid/observed/2026-12-16-49810954983/negative.json.receipt.json) and [standalone summary](../../examples/decimal-grid/observed/2026-12-16-49810954983/summary.json). Artifact 17007186127 is 7547 bytes, SHA256 d62f8a00c94f77e2fe37d1427f552fcf7c11abef4d299d06029b2010f18b7b32. Its nine ZIP members passed size, CRC and SHA checks; all extracted evidence was read back. The whole workflow ZIP and separate actual job log also match.

## Correctness and scope

The new path uses integer arithmetic and reduced ratios. Tests use independent Fraction oracles and cover zero, literal identity, the exact INT64 boundary, remainder precedence over overflow, 28/18 digit limits before normalization, all 128 pairs / 256 scalar outcomes, input byte limits, malformed JSON, duplicate/unknown fields, canonical identities and forged receipt fields. Actual CLI tests forbid native imports, processes, sockets, SQLite and execution/store factories. These guards demonstrate this command's boundary; they are not a malicious-code sandbox.

No normalized dataset is created. All eight verification/admission flags remain false. The declaration is caller supplied; source metadata, clocks, order rules, funds, fees, native conversion and replay are unverified. Existing dataset inspection, stable SDK methods, normalized schema, replay, worker, ledger and funding oracles remain unchanged.

Real-source capture and conversion are still blocked on compatible permission and fixed actual samples. This preparation does not complete business gate A or start the research Agent. PR139 remains separate and pending. Original research 5/8/11, SDK32/shared180s, existing 17 Engineering jobs/caps and the ended model clock do not reset. Model workflow stays paused, M1 disabled, M2 unsupported, human reproduction 0/0 PENDING, independent security NOT_PERFORMED, ALPHA/HOLD and CURRENT132 unchanged.
