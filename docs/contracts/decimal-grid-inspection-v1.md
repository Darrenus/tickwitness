# Exact declared decimal-grid inspection v1

Status: frozen before implementation. Date: 2026-12-16 Asia/Singapore. Scope: R1-03b, execution [#146](https://github.com/Darrenus/tickwitness/issues/146). This is numeric preparation for source conversion, not a source converter or an order/market-data admission.

## Boundary and authority

Reuse the public UnitDeclaration/build_unit_declaration v1 contract unchanged. Reconstruct and validate the declaration before reading its public document. Bind the same declaration_id as unit inspection. Only price_increment and quantity_increment drive this computation; currency labels and currency units remain declaration identity context, not verified source or settlement rules. Do not import the old module's private decimal parser or change old SDK, replay, DatasetStore, normalized-events-v1, manifest, evaluator or oracles.

A new domain module computes exact ratios; an application service builds a bounded immutable receipt; a thin CLI reads two safe files. No DatasetReader/store, engine, ledger, Job, protocol, worker, native, network or Agent factory is acquired. No data is persisted or promoted to an accepted normalized dataset.

## Input v1

Declaration: the existing closed v1 JSON, at most 32,768 bytes.

Samples: nonempty UTF-8 JSON bytes, at most 32,768 bytes. The top object has exactly schema_version (integer 1, never bool), format_id (tickwitness.decimal-grid-samples.v1) and samples (array of 1 through 128 objects). Each sample has exactly price and quantity. Reject unknown/missing/duplicate keys, JSON floats/nonfinite constants, wrong types, malformed UTF-8 or excessive nesting. Array order is significant.

Both values are decoded ASCII unsigned plain decimal strings matching (0|[1-9][0-9]*)(\.[0-9]+)?. No signs, exponents, Unicode digits, whitespace, separators or empty fraction. At most 28 total digits and 18 fractional digits, checked before removing any trailing zero. Price must be strictly positive; quantity may be zero. Zero quantity is a numeric result, not proof of a valid order, trade or deletion.

Original literal means the decoded decimal character sequence. Therefore 1 and 1.0 remain distinct sample identities. JSON whitespace, object-key order and equivalent ASCII JSON escapes canonicalize normally. samples_id is SHA256 of compact, sorted-object-key UTF-8 JSON of the closed samples document, preserving numeric literals and array order. samples_input_sha256 separately hashes the actual original input bytes.

Malformed input rejects the entire inspection without a partial receipt. A valid numeric value that is off-grid or outside the count range is a completed finding, not malformed input.

## Exact arithmetic and result

For value n/d and declared increment a/b, calculate n*b/(d*a) using integers only. Do not use float, Decimal, native conversion, rounding, truncation, clamping or guessed source precision.

Each scalar result contains exactly value, status, integer_count, ratio_numerator and ratio_denominator. value preserves the decoded literal. Ratios are always reduced, with positive denominator; zero quantity is 0/1.

First inspect the remainder of the ratio. A nonzero remainder gives status non_integral_grid. If integral but greater than 9223372036854775807, use grid_count_out_of_range. Only an integral count in range gives representable. integer_count is a canonical decimal string on success and null on any finding; ratios are canonical decimal integer strings on every result. No approximate substitute is emitted. This string encoding preserves INT64 values in clients with binary64 JSON numbers.

Results retain every sample, in original array order. Each item has exactly sample_index (zero-based integer), price and quantity, with two complete scalar results. No sampling or truncation. sample_count is 1..128; scalar_check_count is twice sample_count; finding_count counts failed scalars, not failed pairs. Overall status is representable iff finding_count is zero, otherwise not_representable.

Examples under price_increment 0.005 and quantity_increment 0.0001: 99.995 becomes 19999 ticks; 0.0003 becomes 3 lots; 99.999 gives 99999/5 ticks with null count; 0.00035 gives 7/2 lots; quantity 0 gives count 0 and ratio 0/1. Nonintegral wins over overflow for a ratio having both a remainder and large magnitude.

## Receipt and limits

Receipt maximum is 131,072 bytes. It has exactly:
schema_version, format_id, declaration_id, declaration, samples_id, samples_input_sha256, status, sample_count, scalar_check_count, finding_count, results, input_basis, unit_basis, source_metadata_verified, clock_accuracy_verified, order_rules_verified, funding_verified, fees_verified, native_conversion_verified, replay_qualified, normalized_dataset_admitted.

schema_version is integer 1; format_id is tickwitness.decimal-grid-inspection.v1; input_basis is caller_decimal_samples; unit_basis is caller_declared. All eight verification/admission booleans are false, with exact bool types. declaration is the complete canonical v1 declaration.

The receipt value object stores canonical immutable bytes and returns fresh documents. It validates closed fields, types, identities, counts, order, rational reduction and exact outcomes by independently recomputing from the declaration and retained numeric literals. samples_input_sha256 is a checksum reference observed by the application, not a signature or proof of source identity; a verifier needs the original raw input to check that reference. Unknown fields and forged integer counts or elevated claims must refuse.

## Application and CLI

CLI: inspect-decimal-grid DECLARATION.json SAMPLES.json --input-root ROOT. Both leaf .json files use the existing bounded regular-file reader. No --store or implicit output path. No dataset is created.

Valid completed inspections, including findings, exit 0 and print the receipt; callers must inspect status. Malformed declaration/samples/receipt exits 2 as invalid_decimal_grid_inspection, with structured stderr and empty stdout. Existing safe-input errors retain unsafe_input/exit2. Argument errors retain the existing CLI behavior; unexpected programming errors are not reclassified as successful findings.

Ship an original synthetic positive/negative walkthrough that runs the actual CLI, records original stdout receipts, verifies fixture bytes unchanged, and refuses an existing work directory before writing. Core integration guards must show the command does not import native code or invoke a process/network/store/execution factory. The walkthrough itself may use fixed-argv, bounded subprocesses solely to run the installed CLI; that is distinct from the command's own no-process contract.

## Qualification and holds

Freeze this contract, ADR0071 and the plan in a separately published commit and exactly read them back before code. Meaningful domain/app/CLI tests, strict type/format checks and the standalone example run only remotely. Preserve actual failures, original logs, reports and package evidence. Ordinary CI may use its original synthetic qualifications, original 17 jobs and caps; no spent spot diagnostic, old AWS24/ACK, live market, vendor contact/purchase, new native experiment or model request.

Original research 5/8/11, SDK32/shared180s and ended model clock do not reset. M1 remains disabled; human reproduction stays 0/0 PENDING, security NOT_PERFORMED, ALPHA/HOLD and CURRENT132 unchanged. This feature grants no research execution, source rights, Agent access, funding, fees or replay qualification.
