# Agent model diagnostics v1

This additive repair is within S16-03b / #134 and the original #48 selected5h.
It does not revise [agent blind reproduction v1](agent-blind-reproduction-v1.md),
its action grammar, campaign limits, stop rule, model profile or product modes.
Freeze this note before implementation. All tests are remote control fixtures;
no model request, inference probe, rerun or budget reset is authorized.

## Historical evidence and scope

Real run47166999241/attempt1 remains FAIL: one request, zero accepted actions,
zero actor terminal commands and zero completed grades. Its observed819B wire
was not retained; the216B redacted descriptor cannot reconstruct it. Actual
returned model and usage remain UNKNOWN. All existing CLOSED roots, source
pins, committed research results and the15 unused admissions stay unchanged.
This repair cannot make that run diagnostic-complete or resume its campaign.
M1 remains DISABLED, human0/0/PENDING, security NOT_PERFORMED and ALPHA/HOLD.

## Safe response record

For each admitted request save `model/NN-diagnostic.json`, kind
`agent_blind_model_diagnostic_v1`, schema_version1, and a `model_diagnostic`
trace event binding that file. The record has `request`, `session`, `snapshot`,
`metadata` and `validation`. It is a bounded, explicitly non-textual response
projection, not original wire, a plaintext preview or a repaired model reply.
Keep the existing wire size/hash/completeness descriptor separately.

`snapshot` retains only constant field names, primitive type labels, string
lengths and SHA256 fingerprints, known action/verdict enums, known field
presence, unknown-field counts, a fence-present flag and response shape.
Command, summary, arbitrary content, provider error prose, unknown key names
and unknown envelope values are omitted. Invalid Unicode can have a labelled
surrogatepass fingerprint but never a raw string. Diagnostic JSON is at most
16KiB and consumes the existing32MiB evidence allowance; no quota is enlarged.

Provider identifiers are untrusted: request/response IDs are fingerprints or
UNKNOWN, never raw arbitrary identifiers. Returned model is the exact requested
model only on a safe equality match; otherwise UNKNOWN_OR_REDACTED plus a
non-textual fingerprint. Do not echo exception messages, repr, JSON error doc,
HTTP error body/URL, headers or authorization. Known credential echoes and
declared common Unicode/URL/base64/hex encodings are rejected before any action
can enter actor history. No projection or pattern list claims to prevent every
provider-controlled covert encoding, or to qualify malicious-host security.

## Validation and metadata ordering

Strictly parse the complete envelope before trusting metadata. Duplicate keys,
non-finite numbers, invalid Unicode, nesting exhaustion and truncated responses
must not be parsed again with a permissive decoder to recover usage.
If strict parsing succeeds, persist safe metadata before validating choices,
content or action. Whitelist exact nonnegative integers below2**63, excluding
bool/float, for prompt/completion/total/input/output token counters and known
cached/reasoning detail counters. Missing or rejected counters are not zero;
no accepted counters means UNKNOWN. Counters are provider claims, not a bill
or an independent execution attestation. Invalid/incomplete envelopes retain
explicit UNKNOWN metadata rather than inventing it.

`validation` has status ACCEPTED or REJECTED, a fixed `stage`, fixed `code`,
optional numeric `location` and optional stop_status. ACCEPTED means one action
passed validation, never that the campaign passed. Stages distinguish
transport, response, envelope_json, envelope_shape, credential, action_json,
action_schema and accepted. Codes distinguish JSON syntax/duplicate/nonfinite/
encoding/nesting/size/NUL, missing or malformed envelope fields, unknown or
missing action fields, invalid enum/type/length/NUL and credential echo.
An optional JSON location uses character_offset/line/column in the labelled
envelope or action parser text; it is not a wire-byte offset.

Malformed JSON, fenced JSON and unknown action keys remain rejected. Do not
strip fences, retry, infer a corrected action or execute prose. Typed safe
validation exceptions must survive broad ValueError handling. Evidence quota
or I/O failure must retain INCOMPLETE/its real failure; never recast it as a
model validation FAIL. HTTP status may be a bounded numeric value; transport
failure and overflow keep their existing INFRA_UNAVAILABLE/INCOMPLETE status.

## Required verification

Remote fixtures must exercise the actual HTTPSAdapter through a synthetic
opener, never the real service. Cover successful action and partial usage;
action/envelope syntax, duplicates, nonfinite values, missing/wrong shape,
fences, schema errors, credential variants, Unicode surrogate, oversized
response/content and evidence failure. Each fake call has exactly one
admission/open, zero actor commands, unchanged caller messages and no reset.
Check that safe usage survives invalid actions, UNKNOWN stays UNKNOWN when
unavailable, evidence excludes arbitrary provider text and credentials, and
the existing valid public action is returned unchanged.

Keep original17 Engineering jobs/caps, SDK32/SAME180s, original5/8/11,
golden/PR94/reference24+21=45/600/10/2 and all product/research interfaces
unchanged. Tests/build/install execute only on remote GitHub Actions CPU.
