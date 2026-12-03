# Finding refusal readout v1

Status: FROZEN before implementation, 2026-12-02. S15-02a / #44.
This contract and [ADR0060](../adr/0060-readable-finding-refusals.md) are the ONLY
two files committed, actually pushed and exact revision read back before code.
Use the original S15 readable-errors fallback: first6h of #44 original12h,
forecast contract1.5 + implementation2 + remote acceptance1.5 + documentation1.
PR123 first8h of #43 was accepted and normally merged3b47cf2; #43 remaining6h
stays UNCOMMITTED. S15 original34h =8accepted +6selected +20UNCOMMITTED
(6+6+8). Stable72parent stories; forecasts are not actual measured effort.
Viewer/HTTP/MCP demand UNKNOWN; these entries remain unselected.

## Existing maintainer task and bounded authority

The finding handoff guide sends a recipient from raw JSON refusal to a support
matrix. Distinguish an absent directory, a declared missing CAS leaf, invalid
evidence and denied confirmation using immediate conservative guidance. This is
a maintainer task, not external-user usability or adoption evidence. Use only
existing repository-owned synthetic fixtures and recorded synthetic goldens.

ONLY verify-tagged-findings gains --error-format json|text, default json.
This explicitly supersedes 0058's JSON-stderr guarantee ONLY when text is
requested. Default/explicit json stderr stays byte-identical, including F05's
six-field sorted envelope/3; all old commands and successful JSON/Markdown stdout
remain byte-identical. Success emits no stderr for either error-format.
No domain/application/SDK/stored format, evidence authority, verifier, queue,
ledger, reservation or publication changes. No listener, HTTP/MCP, market fetch,
release, outreach or AWS operation. No retries, repair or partial evidence import.

## Mapping, ordering and complete rendering

Keep argparse's own parsing/error behavior; unknown --error-format is rejected
before execution and is not a promised product envelope. Direct Namespace
validation: confirmation first, malformed expected pin next, then existing
success-format and new error-format validation, all before reader IO.
Well-formed expected-pin comparison stays after the original complete read.
Wrap ONLY execution of verify-tagged-findings at the CLI adapter boundary;
intercept only existing mapped exception families below when text was requested.
No broad Exception catch or message-string classification. Unknown/unmapped
exceptions preserve their original behavior and are not asserted safe.

| Existing typed refusal | Exit / existing code | Guidance class |
| --- | --- | --- |
| ConfirmationAccessDenied | 5 / confirmation_access_denied | Confirmation is unavailable here; do not bypass split controls |
| EvidenceValidationError | 2 / invalid_research_evidence | Evidence or pin/profile is invalid; retain originals and independently check the package and pin, without guessing which from message |
| BundleNotFoundError | 4 / research_evidence_not_found | Locate the complete original directory; do not create an empty replacement |
| TaggedFindingMissingObjectError | 3 / research_store_integrity_or_io_failure | Request the complete sealed package matching the independently obtained pin; do not patch individual objects |
| Other BundleError | 3 / research_store_integrity_or_io_failure | Preserve package and diagnostic; integrity/IO is unresolved, no automatic repair |
| OSError | 3 / io_failure | Preserve diagnostic; inspect access/storage outside this command, no automatic repair |

Typed missing-leaf context retains exactly code,message,reason,role,roles,sha256
and all aliases; generic context retains exactly code,message. No cause inferred
from message text or future reason. A future subclass reason other than the
frozen missing-leaf reason uses generic integrity guidance without fabricating
missing-leaf context. This is refusal-to-complete verification, never evidence
of no counterexample, absence of findings or a failed research run.

Build the COMPLETE human view before ONE stderr write. stdout remains empty,
original exit retained. Fixed trusted ASCII headings and guidance; every dynamic
value including message/paths/control characters/bidi is inside a sorted,
ensure_ascii=True, allow_nan=False, indent2 JSON details block. It is data, not
commands, links or trusted prose. UTF-8/LF, final LF, no color/TTY/clock/path/
locale-dependent decoration, no aggregate SAFE/PASS. Live consumed/remaining
budget UNKNOWN; no retry/refund/admission permission or isolation/human claim.
Enforce16384bytes including all fixed text before writing. If the complete view
exceeds that cap, replace the ENTIRE view with a fixed ASCII details-omitted
refusal stating original exit and code and that details exceeded the limit;
no partial text, silent truncation, changed exit or JSON success fallback.
The same bounded fallback covers data-serialization failure; do not disclose
unescaped values. Small real F05 context must remain complete in ordinary view.

## Meaningful remote acceptance

Require this new source's OWN complete17-job Engineering, Docs/transport and
legacy status, focused JUnit and actual installed source-archive/wheel evidence.
Do not inherit PR123's green or scoped legacy exception. Existing workflows'
job count/deadlines and original smoke loops/matrices remain unchanged.
Unit/integration: all mapped typed routes; F05 exact context; default and explicit
JSON bytes; all3 finding truth cases with JSON/Markdown successful bytes preserved;
confirmation/malformed pin/format ordering and no reader side effects; wrong pin,
wrong profile, genuine fully rehashed attack still refuse; unmapped exceptions
not swallowed; malicious controls/ANSI/bidi/quotes/newlines and huge details
safe; complete fallback <=cap retains original exit, no partial stdout/stderr.
Only the explicitly requested text mode changes refusal presentation.

New installed helper runs ONCE after the existing finding readout helper, inside
the original TemporaryDirectory, reusing standard-gt complete relocated package,
its original receipt, retained actual rehashed-report attack, and previous actual
Markdown observation. At most7readonly CLI calls/shared90s/perchild15s:
default JSON missing leaf, text same missing leaf, text missing root, text actual
rehashed semantic attack with ACTUAL attack manifest pin, text wrong pin, text
confirmation denial, and text-mode success with Markdown identical to prior
actual Markdown. No new freeze/issue/export/native/Job/research executions.
Use unchanged guard/inventory/difference utilities, source+percase copy before
and after, no sidecar exclusions; retain bounded actual stdout/stderr bytes/SHA,
exit/timeouts and exact facts. Independently build full expected text in the
parent (never import product renderer); compare exact bytes, F05 role/allaliases/
SHA and refusal code. Record attack pin and no independent rehash claim if its
payload is not retained. Guards are instrumentation, not hostile-code isolation
or an independent post-run remote filesystem audit. Harness-only additive field
finding_refusal_readout; no product schema changes.

## Preserved gates and budgets

Original shared5/8/11slots, golden, PR94, reference24+21=45 and600/10/2windows
remain unchanged. No reset/refund/committed rerun, fresh reference qualification,
original24rerun/host export/oldACK. All imports/tests/lint/format/type/build/native
remain REMOTE. M1DISABLED/notintegrated; M2unsupported. Security reviewer
UNASSIGNED/NOT_PERFORMED. External-human0/0/PENDING/#24OPEN; case table EMPTY,
contact/reply/intent/assistance UNKNOWN, no activation or30day reuse window.
CI/AI/owner do not fill human gates. Old CLOSED evidence immutable. New candidate
owner acceptance PENDING; future legacy refusal never automatically waived.
