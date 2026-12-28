# Sealed source DTO read-only audit v1

Issue: [#156](https://github.com/Darrenus/tickwitness/issues/156). Status: prospective freeze; implementation and actual DTO examination are not yet authorized by this document alone.

The machine declaration is [sealed-source-dto-audit-v1.json](../../research/contracts/sealed-source-dto-audit-v1.json). Its externally pinned SHA-256 is `db839977113c2da6f7d9e300c6ea5ecd68434bc3561d12f55f248baafb07677c`; the digest covers exact UTF-8 bytes including the final LF. The machine file describes this rule without embedding its own digest. The parent product contract remains `00acd4217bd7bbbd3316c503f1f2cc9bc0323ec9dccbf0d577755fcfe7748c61`. The new report format is `tickwitness.sealed-spot-dto-audit.v1`; this is separate from source-v2 and the synthetic preflight formats.

## Purpose and selected boundary

R2-01c spends the selected four-hour forecast on a bounded, read-only audit of the two already sealed source-v2 DTO members. It asks whether their recorded schemas, source carriers, row dispositions and event occurrences are internally accountable, and which information is absent. It emits no spot observations, observation IDs, crosswalks, executable groups or transformed market data. It does not run the old conversion, reinterpret raw messages, obtain new data, reproduce the PR155 numerical preflight, reconstruct state, run research, call a model or start AWS.

R2-01 originally reserved 16 hours: eight are accepted, four are selected here and four remain uncommitted. R2 overall originally reserved 34 hours and has 22 uncommitted after this selection. The original specialist 198-hour and quality 90-hour allocations remain unchanged; actual effort is `UNMEASURED`. This selection neither refunds nor reopens any ended execution or readback budget.

The implementation phase follows an exact public freeze/readback, then remote public regressions. Local work may prepare the packet by opaque copying, hashing and encrypting exact sealed bytes after that authorization; it may not locally parse DTOs, import project code or rerun the audit. All project execution remains remote. The original v1 FAIL, scoped v2 PASS and every old CLOSED member remain immutable.

## Exact input identity

The actual entry embeds exactly these two bindings; callers cannot substitute hashes, paths, directories, latest data or a synthetic label.

| Role / flat packet name | Bytes | SHA-256 |
| --- | ---: | --- |
| `source_events` / `source-events.jsonl` | 7,199,395 | `6bd2ffb03e7c7efde8a7631ee3d6e9960d389a4d0ed5a912f248764857f84cd5` |
| `dispositions` / `dispositions.jsonl` | 15,178,575 | `a8b9992fc4377125fa16c9ff2089c2e1825bb6e578370b01dcd343ab3aab8c15` |

Total input is 22,377,970 bytes. The original manifest is 49,917 bytes, SHA-256 `d5e17d1358926808000ca33305d3931035c3dd6b66d2311eb11b4d2194e1904c`; its original member paths are `evidence/actual-50644958174/decrypted/source-events.jsonl` and `evidence/actual-50644958174/decrypted/dispositions.jsonl`. Source-v2 actual run is `50644958174`, qualified source commit `4ea547ac876cab369a95d28d4dfc30758329de1e`. The actual profile is `sealed-bitmex-XBT_USDT-source-v2-20260701-0000-0010`, source role `development_exposed`.

Prior counts 6,807 events, 36,686 dispositions, 5,232 line dispositions, 31,454 row dispositions and 24,647 filtered rows are comparison references. None supplies an unobserved count, repairs a discrepancy or substitutes for complete traversal. At freeze preparation, no actual DTO or raw payload has been examined for this audit.

## Closed source representation

Each input is strict UTF-8 JSONL, with LF-terminated records and no BOM, blank record, incomplete final record or truncation accepted as EOF. Reject duplicate keys, JSON floats/exponents and nonfinite constants. Ordinary JSON integers are nonnegative, no more than 19 decimal digits and at most signed-int64 maximum; booleans are never integers. Source numeric values below are strings. Every variant and nested object is closed: unknown schema or field refuses the audit; missing, null and empty remain distinct.

The full exact field sets and value grammars are normative in the machine declaration. Common event fields include schema, kind, action, symbol, origin, receive timestamp/string-nanoseconds, clock basis, and all seven native fields: `exchange_timestamp`, `exchange_timestamp_ns`, `exchange_transact_time`, `exchange_transact_time_ns`, `exchange_primary_time`, `exchange_primary_time_ns`, `exchange_primary_time_field`. The schema is `tardis-bitmex-offline-source-event/v2`, symbol `XBT_USDT`, clock basis `vendor_receive_order`.

UTC values use the source UTC lexeme shape, optionally one to nine fractional digits followed by Z. Nanoseconds are canonical signed integer strings of at most 21 digits excluding a minus sign. This audit checks lexical shape, timestamp/ns joint presence and primary-field selection equality only. It does not convert UTC into nanoseconds, check chronology, translate clocks, establish historical availability or evaluate PIT/cutoff semantics. The primary pair is the recorded timestamp pair when present, otherwise the transact-time pair, otherwise null; the field selector and copied values must agree.

Source numbers match `-?(0|[1-9][0-9]*)([.][0-9]+)?([eE][+-]?[0-9]+)?`, with at most 128 characters, 80 digits and exponent magnitude 18; spelling is preserved. Native IDs and sizes use canonical nonnegative integer strings at most `9223372036854775807`. Rational objects contain only numerator/denominator strings, are canonical nonnegative reduced fractions, have each component at most 256 bits and represent zero only as `0/1`. No product price precision, positivity, tick, lot, notional, multiplier, CASH or state calculation is added. `order_grid_integral` is checked only against the already recorded order-lot denominator being `1`.

The admitted event variants are book, trade, instrument and instrument_delete. Books retain original partial/insert/update/delete action, side, source ID/price/size and recorded quantities. Trades retain partial seed versus insert event and their recorded duplicate/conflict booleans; `new_trade` agrees with insert and conflict implies duplicate, but native IDs are not used to recompute flags or deduplicate occurrences. An instrument row remains one source event even if it contains several observed fields. Its closed observed-fields subset is symbol, tickSize, lotSize, underlyingToPositionMultiplier, timestamp, minNotional and minOrderQty; absence stays absent. Instrument delete is counted without creating product tombstones or effective-state rules.

Disposition schema is `tardis-bitmex-offline-disposition/v2`. Line parsed/control/unsupported records have uninterpreted_fields; disconnect has only the base shape. A rejected line has reason and either has or lacks uninterpreted_fields as two explicit legal shapes. Row unsupported has the base shape alone; other rows have uninterpreted_fields and an exact reserved status or a legal lowercase reason identifier. A legal unrecognized reason enters `OTHER_REASON`, never an applied or filtered bucket. Uninterpreted field names must form a sorted unique array. Their names, values and per-name hashes are not exported because a field name can itself contain sensitive material.

## Source origin and accounting

A carrier is the original six-field origin tuple: raw_path, raw_sha256, byte_offset, byte_length, line_number, line_sha256. `raw_path` is exactly a basename raw-00.ndjson through raw-09.ndjson; those files are never opened. SHA claims are lowercase 64-hex values. Offset is nonnegative, length and line number positive. The seventh field row_index is null for a line disposition and nonnegative for rows/events.

A raw basename has one declared raw SHA. Each `(raw_path,line_number)` and `(raw_path,byte_offset)` identifies one identical carrier tuple: changing a claimed raw SHA, length or line SHA cannot manufacture a second carrier at the same physical coordinate. These are consistency checks of recorded references; no raw hash, byte continuity, unrecorded lines or capture coverage is revalidated.

Exactly one line disposition precedes each carrier's contiguous row dispositions. Parent row indexes start at zero and are contiguous. Carriers cannot reappear and rows cannot precede their line. Events preserve parent carrier order and strictly increasing row indexes within each carrier. Event row gaps are valid when the intervening disposition rows are non-applied; the audit must not sort or fill gaps to repair evidence.

Every source event joins exactly one same-origin applied row; every applied row joins exactly one event. Non-applied rows have zero events. Applied rows require a parsed parent line, so rejected, unsupported, control and disconnect parents cannot contain applied events. Repeated event content, IDs or hashes remain separate transport occurrences and are not deduplicated.

A COMPLETE accounting result establishes all of these identities over the pinned DTOs:

- Events equal book + trade_insert + trade_seed + instrument + instrument_delete.
- Dispositions equal line_dispositions + row_dispositions.
- Row dispositions equal applied + filtered_symbol + unsupported + atomic_not_applied + other_reason.
- Applied rows equal joined events equal events; unmatched events, ambiguous events and duplicate parent rows are zero.

Whole-carrier book candidates are counted by their recorded action. No product group/batch is produced and no order-book state is validated. Control, disconnect, unsupported and parsed-zero-event carriers are counted as opaque evidence. A parsed carrier with no event does not reveal whether it was a non-target message, empty target partial, instrument-global absence or reset. Retained field names do not recover missing table/action/filter/reset values, their scope or their time. This remains an explicit downstream adaptability gap.

## Pure kernel and application ownership

The prospective domain module is `tickwitness.domain.data_evidence.sealed_dto_audit` and its actual API is:

```python
audit_sealed_dto_streams(
    source_events: Iterable[bytes],
    dispositions: Iterable[bytes],
    *,
    contract_sha256: str,
    request_sha256: str,
) -> Row
```

Chunks are nonempty bytes of at most 65,536 bytes. The kernel semantically consumes source_events and then dispositions once, maintaining only bounded structural coordinates/counters needed for the join, with at most 100,000 combined records. It streams hashes/byte counts and requires full EOF, exact size/hash, schema and accounting before provisional COMPLETE. The actual pins and frozen contract digest are code constants; request_sha256 is a canonical association digest, never authorization. Separately pinned internal synthetic fixtures exercise the kernel without an actual-entry override, environment escape hatch or actual identity reserved for fixtures.

The domain has no filesystem, network, process, native, store, Budget, job, protocol, ledger, replay or model entrypoint authority. Normal pure package imports remain permitted. The protected closure pins `src/tickwitness/__init__.py`, domain/__init__.py, domain/data_evidence/__init__.py, domain/data_evidence/events.py, application/__init__.py and the new modules/actual pure dependencies. Events definitions and `_DEFAULT_LIMITS` may import normally; old normalize_events, converter and `_interpret_twice` are never called. Do not use dynamic spec loading to fake package types.

A thin application owns Protocol ports initial_snapshot/chunks/final_snapshot. Infrastructure supplies fixed, owned, regular, read-only, nofollow descriptors. The app does not parse DTOs or independently manufacture domain counts. Domain input_immutability is NOT_EVALUATED with null snapshots. The app compares its own initial/final device, inode, size and mtime snapshots and pinned sizes, merges only reserved immutability fields and commits a canonical immutable receipt. VERIFIED allows actual COMPLETE; changed input is CHANGED/REFUSED, unavailable evidence UNKNOWN/INCOMPLETE. A caller cannot inject arbitrary receipt bytes as trusted results. Receipt ID is a SHA-256 getter over canonical bytes, not embedded self-reference. ACK reads the committed receipt without reprocessing DTOs. No new CLI, stable SDK, MCP or Agent entrypoint is introduced.

## Closed report and safe failures

The exact top-level fields are format_id, schema_version, contract_sha256, request_sha256, source_manifest_sha256, input_profile, source_role, completion, count_scope, inputs, input_immutability, schema_status, origin_status, accounting_status, counts, carrier_inventory, opaque_inventory, findings and gates. Exact nested keys, statuses and fixed gates are enumerated in the machine declaration; extra keys are refused.

Each input reports its fixed name/expected pins and observed bytes, observed hash, EOF, records and hash_status. Unknown observations stay null. Counters never fill an unexamined tail with zero. Count scope is COMPLETE_INPUTS, VALIDATED_PREFIX or UNKNOWN. Domain provisional COMPLETE certifies only its full EOF/hash/shape/join/accounting work and retains NOT_EVALUATED immutability; an actual committed COMPLETE additionally requires app VERIFIED. Schema/origin/accounting status describes the DTO representation, not source truth or market correctness.

Invalid binding raises `SealedDtoAuditValidationError(ValueError)` before consuming a stream. Once admitted bytes are examined, expected syntax, shape, accounting, size/hash or iterator-I/O failure is represented by a bounded REFUSED or INCOMPLETE report with actual validated-prefix counters, safe findings and unexamined_tail. Internal typed exceptions may implement this without adding public exception attributes. If no bounded report can be formed, raise a stable typed error and preserve only safe supervisor failure evidence; the app must not invent missing domain fields or counts.

The exception exposes only code, input_role, dto_ordinal and field_pointer. Role is binding/source_events/dispositions; ordinal is a positive transport-record ordinal at most 100,000 or null. Its string and findings contain stable code and structural location only. Field pointers are ASCII at most 256 bytes, made from closed known keys/numeric indexes; an unknown key is shown only as `<unknown>`. No source values, native/trade IDs, UTC values, original unknown keys/reasons, uninterpreted names, per-record hashes, exception repr or provider body is emitted. Findings retain at most 32 samples in traversal order, total_observed, truncated and unexamined_tail; a refusal cannot claim an exhaustive total.

The fixed code vocabulary is INVALID_BINDING, INPUT_IDENTITY_MISMATCH, INPUT_LIMIT_EXCEEDED, RECORD_LIMIT_EXCEEDED, INVALID_UTF8, INVALID_JSONL_FRAMING, MALFORMED_JSON, JSON_DEPTH_LIMIT, DUPLICATE_JSON_KEY, UNKNOWN_FIELD_OR_SCHEMA, INVALID_FIELD_TYPE, INVALID_LEXEME_OR_RATIONAL, INVALID_VARIANT_RELATION, ORIGIN_CONFLICT, PARENT_DISPOSITION_MISMATCH, ATOM_ROW_ACCOUNTING_MISMATCH, INPUT_IO_ERROR, INPUT_CHANGED, IMMUTABILITY_UNKNOWN and RESULT_LIMIT_EXCEEDED.

COMPLETE never changes DataReady, spot readiness, execution, research, model or isolation admission. The original scoped v2 integrity PASS is only a reference, not reverified raw integrity. State reconstruction, unit/money/CASH/native qualification and rights requalification remain NOT_PERFORMED; PIT/cutoff remains NOT_EVALUATED; capture completeness, native sequence and unrecorded control scope/time remain UNKNOWN. Historical execution remains NOT_EVALUABLE, hypothetical/research NOT_ADMITTED. Redistribution grant, DataReady, product_spot_ready and executable remain false; model PAUSED, M1 DISABLED, M2 unsupported, external human 0/0 PENDING, independent security NOT_PERFORMED, release ALPHA/HOLD and CURRENT132 remain unchanged.

## Private qualification, packet identity and admission

Only the new `.github/workflows/source-dto-audit.yml` in private `Darrenus/tickwitness-private-validation` is in scope, with sole administrator/collaborator Darrenus, actor and triggering_actor Darrenus, workflow_dispatch, attempt1, branches source-audit-controls and source-audit-run, Ubuntu24.04/Python3.12 trusted M0. The old workflow ID461497506 remains disabled. The private harness contains only protected necessary public files; source and private harness commits are distinct and per-file hashes are checked. It does not duplicate the public 17-job matrix.

The sequence is fixed: public exact freeze/readback; implementation and remote public regression PASS; configure the new temporary transfer key; complete authenticated private same-harness synthetic controls and return/ACK; freeze/readback opaque actual packet plus external admission; one actual dispatch. Controls need the temporary key and therefore do not precede its configuration. The actual has one attempt and one semantic pass; setup, refusal, failure, cancellation and uncertain start consume it. No automatic retry, replacement run ID or refund is allowed.

The inner input-manifest binds only the two flat DTO name/size/SHA identities, old manifest and source-v2/audit profile. It is at most 32KiB and does not bind itself, packet commit/blob, cipher, gzip or tar: those would create a hash cycle. A separate externally published admission, generated after packet identity is known and read back before dispatch, pins exact public source/private harness/protected-file hashes, qualified controls run/ACK, packet commit/blob/cipher SHA/bytes, authenticated gzip SHA/bytes, tar SHA/bytes and input-manifest SHA. Future unknown values remain unset until that stage.

The cipher checkout is job setup outside the 240-second data deadline, but its unique working copy is charged to managed scratch. Authenticate and verify expected gzip SHA before decompressing or parsing. USTAR contains exactly source-events.jsonl, dispositions.jsonl and input-manifest.json as flat regular entries. No extractall, links, FIFO/devices, PAX, duplicate members or path escape is accepted. Worker environment is only fixed PATH/LANG/TZ allowlist, with no key, token, AWS or model environment.

The broker has exactly two permitted registry GET routes, each at most once:

```text
https://api.github.com/repos/Darrenus/tickwitness-private-validation/actions/workflows/source-dto-audit.yml/runs?branch=source-audit-controls&event=workflow_dispatch&per_page=100&page=1
https://api.github.com/repos/Darrenus/tickwitness-private-validation/actions/workflows/source-dto-audit.yml/runs?branch=source-audit-run&event=workflow_dispatch&per_page=100&page=1
```

Each response is at most 2MiB and 10 seconds, also bounded by remaining phase/global/credential time. No retries, redirects, pagination or other network is allowed. total_count must equal the complete unique returned list or admission refuses. No extra repository, commit or job GET is added: repository/actor come from verified context; source/harness from one fixed Git attestation child and protected-file hashes. Safe allowlisted registry projections/counts/bytes/body hash fit the 1MiB receipt/key/metadata aggregate; arbitrary API bodies/messages are not persisted. Later owner control-plane retrieval/ACK/secret deletion/workflow disable is separate closure, never new worker authority.

## Frozen resources and staging

| Resource | Limit |
| --- | --- |
| Parent data operation | 240s, one monotonic deadline starting before Git attestation/admission/decrypt through controlled cleanup/seal |
| Worker CPU / wall | CPU60s soft=hard; wall120s; deadline no later than parent deadline minus50s and credential cutoff |
| Worker AS / NOFILE / CORE / FSIZE | 1GiB /32 /0 /1MiB, effective soft=hard limits evidenced |
| Input / physical record / records / JSON depth | Each16MiB, combined24MiB; record16MiB; combined100,000; depth32 |
| Read chunk / audit report | 65,536B /1MiB |
| stdout / stderr / combined stdio | Each64KiB /128KiB total |
| All plaintext outputs, diagnostics and journals | 4MiB aggregate |
| Input cipher / authenticated gzip / USTAR / DTO aggregate | 32MiB /24MiB /24MiB /24MiB |
| Input manifest / key+receipts+metadata | 32KiB /1MiB aggregate |
| Return cipher / managed scratch / regular files | 8MiB /96MiB /32 files |
| Direct children / custody children | At most4 fixed: Git1, CMSdecrypt1, worker1, CMSencrypt1; custody at most2; no retries |
| Termination/reap/group absence | 2s, no fresh phase clock |
| New private job | 6min; old private5min and public17-job caps unchanged |

The worker FSIZE cap concerns writable reports, not input file size. Limits are effective getrlimit/process/byte observations, never configuration echoes. Resource-setting failure refuses the operation. Every child deadline is the minimum of its own phase cap and original remaining operation time, and relevant input-credential time. New job setup outside the 240-second clock does not guarantee a full 240 seconds remain before the outer six-minute deadline. No reconnect, failure or evidence-reader repair restarts a clock.

There is one prehash pass, one semantic hash/parse pass and one posthash pass. Normal fixed-input reading is 67,133,910 bytes. Each bounded read may inspect at most one extra byte per file/pass solely to detect excess; all such bytes are counted, excess immediately refuses, and at most six defensive bytes are possible. The normal expected byte count is not an error-path success claim and does not authorize another semantic pass.

Scratch is reserved before writes and counts partial writes, keys and receipts; stock is verified after deletion. Cipher32+gzip24 is at most56MiB. Cipher32+gzip24+tar24 is at most80MiB; delete gzip and verify absence before materializing DTOs. Cipher32+tar24+DTO24 is at most80MiB; delete tar and verify absence before worker. Keeping all four copies (104MiB) simultaneously is forbidden. After worker reap and input-immutability checks, delete DTO/key/staging, encrypt bounded reports to the return cipher, remove plaintext reports and create only the safe post-cleanup finalizer. Git objects/checkout/dependencies are separate job resources, not a whole-host disk guarantee. AS is not RSS or hostile-code isolation.

Public regression has a separate synthetic-only canary profile: at most16 cases, at most3s each, total60s, at most16 children. It probes CPU/wall/AS/FD/FSIZE/stdio/cancel/failure-cleanup mechanisms and cannot admit actual data. Private same-harness controls instead use one full 240-second Git/decrypt/worker/encrypt chain, a separately pinned fixture and actual-profile getrlimit evidence, with only four children. They do not run the public canaries inside the same operation. Neither controls nor the audit open M1 or research execution.

## Credentials, return custody and closure

The new transfer certificate `research/spikes/source_dto_audit/transfer.cert.pem` is 1,497B, SHA-256 `139870b1eca060d9d7ccf4cddb21f706e4829d8e92cfaeb9685c227c9d425a84`; its certificate notAfter is `2027-01-02T19:32:04Z`. The existing return certificate `research/spikes/tardis_sample/recipient.cert.pem` is 1,497B, SHA-256 `1da3f76da5e5abd90318462378815e0bcb741539bb2199d4addfe0b52a3ee38f`. Only the new input key secret `TW_SOURCE_DTO_AUDIT_TRANSFER_KEY_20261226` may be configured. Original local custody private keys never go remote and no input key enters Git, reports, worker environment or returned custody.

Input-credential admission cutoff is `2026-12-27T19:00:00Z`, distinct from certificate expiry. GitHub secrets have no automatic TTL. At cutoff refuse input-key use/decrypt and semantic-worker start or continuation; those phase deadlines are bounded by original global remaining time and credential remaining time. Cleanup, return-public-key encryption of already produced safe reports and readonly return may continue within original remaining240s/outer6min, or later owner readonly recovery. They do not create a new 240-second budget or semantic pass.

On any actual terminal/uncertain outcome, controls failure/cancellation/refusal, or decision not to proceed to actual, root promptly deletes the dedicated secret, disables the new workflow and records readbacks without waiting for ACK. Deleting a secret is not a claim of revoking already queued snapshots or physical platform erasure. Final owner CLOSED still requires the completed custody ACK, finalizer/cleanup evidence, secret absence and disabled-workflow readback.

The terminal chain is terminate/reap/group absence; input-immutability verification; remove DTO/key/unauthenticated staging; encrypt bounded safe report inventory; remove plaintext reports; safe post-cleanup finalizer; upload only allowlisted return cipher, cipher seal, enum/count/hash summary and finalizer as a private artifact with one-day retention. Never upload or print market rows, values, IDs, UTC values, unknown keys/reasons, plaintext inputs/key or arbitrary errors. Encryption and Apache2.0 grant no data redistribution right.

Always-steps cannot guarantee return after hard kill or runner loss. Missing artifact/finalizer is RETURN_INCOMPLETE/ACK_PENDING and the consumed attempt stays consumed; no re-dispatch repairs evidence. Owner ACK only retrieves bytes and validates platform SHA, ZIP CRC, authenticated decrypt, inventory/report and finalizer; it does not run local project audit or DTO replay. A faulty inert reader is preserved with its original error/source, corrected and rerun only over already committed return bytes.

## Acceptance and deferred work

Remote synthetic coverage must include every event/disposition variant, legal OTHER reason, both rejected-line shapes, coordinate conflict, parent/order/row-accounting failures, valid event gaps, repeated-content occurrences, opaque zero-event ambiguity, malformed framing/schema/lexeme/rational, hash/size/truncation/mutation, safe diagnostic sentinels, context/key/path/member/resource refusals and normal/failure/cancel/timeout cleanup/ACK. Public resource canaries and same-harness private controls remain distinct profiles. The actual report must consume both exact inputs, return complete evidence and state precisely COMPLETE/REFUSED/INCOMPLETE. A structural failure is preserved as that result, not silently normalized.

Even a COMPLETE audit leaves the original business gap visible: opaque controls may prevent faithful product state/initialization mapping. A later contract would separately decide whether sufficient evidence exists, require an additional authorized source or stop that route. No such later scope is automatically selected. Old research5/8/11, SDK32/shared180, ended offline180/spent11 requests, AWS24/45 and old CI readback clocks are unchanged. Model remains paused; AWS has no new live-state claim; external human verification remains PENDING.
