# Job result refusal readout v1

Status: FROZEN before implementation, 2026-12-03 Asia/Singapore.
S15-02b / #44: choose its original remaining6h after owner acceptance of PR125.
Forecast6h = contract1.5 + implementation2 + remote acceptance1.5 + documentation1.
S15 original34h =14accepted +6selected +14UNCOMMITTED (#43 remaining6 +#45 original8).
Forecasts are not measured actual effort. Parent44 stays OPEN pending acceptance
of the refined CLI fallback; no visual accessibility or human usability claim.

This contract and [ADR0062](../adr/0062-readable-job-result-refusals.md) must be
the ONLY files in an initial docs-only commit, actually pushed and exactly read
back at that remote revision BEFORE implementation. Keep the accepted
[0055 context](job-result-refusal-context-v1.md) and [finding refusal contract](finding-refusal-readout-v1.md).

## Existing maintainer task and scope

The existing installed Jobs consumer reads a QUEUED Job and a core FAILED Job,
and separately reads successful comparison results including domain NOT_EVALUABLE.
A maintainer must distinguish refusal to return a result from domain uncertainty.
This is an existing maintainer task, not external participant evidence.
No viewer/HTTP/MCP demand is established; #45 actual human task trial is not ready.

Only `read-job-result` gains `--error-format json|text`, default json.
The flag is rejected on other commands as before; invalid choice fails in argparse
before Catalog IO. The text option applies ONLY to the existing CLI-local
JobResultNotSucceededError. Generic errors still use their exact old JSON route,
including generic conflict9, missing4, validation2, integrity3, BUSY, journal,
IO and second result-read exceptions/None. No message parsing or broad catch.
Help and docs must make this intentionally narrow behavior clear.

Keep the accepted outer typed JSON handler unchanged: exact six fields, sorted
JSON, message, newline, exit9 and empty stdout. Default and explicit json are
byte-identical. Successful stdout remains the exact existing canonical result
bytes without wrapper/newline and with empty stderr, for either flag. Preserve
NOT_EVALUABLE and null research truth/value; Job SUCCEEDED does not mean a
research proposition is true or evaluable. Existing finding renderer is unchanged.

## Typed boundary, ordering and text

Only catch the existing subtype around the existing Job command dispatch. Default
or explicit json rethrows to its original handler. Text rendering happens after
the same identity validation, create=False Catalog construction and complete
store.get validation, at the existing persisted QUEUED/RUNNING/FAILED/LOST branch.
There is no extra get/store.result call, clock/lock read, job_view/effective state,
coordinator, reconciliation or mutation. Existing store.get still reads the result
column and validates its absence/integrity; a validated unsuccessful snapshot
makes no additional store.result call.
SUCCEEDED retains the separate get then result transactions; no atomicity claim.
Do not invent persisted CANCELLED, COORDINATOR_LOST or LEASE_EXPIRED context.

Use a separate pure CLI renderer. Return exit9 and whole text, then a single
stderr.write; stdout stays empty. Fixed ASCII heading/guidance and LF newlines:

```text
Job result read refused
Exit: 9
Code: job_conflict
```

The boundary states that this command returned no result; stored_state is a
validated past snapshot, not current/effective state; Job state does not establish
research truth or no-counterexample; live consumed/remaining research budget is
UNKNOWN and no retry/refund/checkpoint authority is granted. Guidance permits
inspection of existing Job/research evidence only, no execution/recovery grant.

Include ALL six original fields code/message/reason/command/requested_job_id/
stored_state in an escaped JSON details section, with sorted keys,
ensure_ascii=True, allow_nan=False and indentation2. Never interpolate dynamic
values into trusted headings/guidance. Use no state-specific inferred permissions;
an unexpected future context value remains only escaped data with the same
conservative boundary. Do not change the existing typed constructor or raise site.

The WHOLE final UTF-8/LF text must be <=16384bytes before any stderr output.
Serialization TypeError/ValueError/OverflowError/RecursionError or excess size
replaces the WHOLE text with bounded fixed guidance that explicitly says
details omitted and retains exit9/job_conflict. No truncation, half JSON, partial
output or silent omission. Unexpected reader exceptions remain unexpected.

## Fixed-input remote regression

Use the existing real Catalog fixture and pinned result bytes. Cover four
persisted states via existing transitions, unchanged inventory with no WAL/SHM/
journal exclusions, no second result read and no derived-state/clock IO.
Cover default/explicit JSON equality and exact new text, success both flags and
NOT_EVALUABLE/null truth, invalid format/ID before IO, other commands,
missing/corrupt BLOB/snapshot/event/index, unsafe/permission and actual bounded
BUSY, same-message generic conflict, second result failure/None, unknown
exceptions, control/bidi/newline/backtick data, nonserializable details and
whole-output boundary/fallback. Preserve all original assertions and control
windows. Do not refactor accepted application/domain/Store/SDK/schema code.

## Installed supplement: existing stages, no new Jobs

Preserve EVERY existing smoke_jobs.py command, result read, guard, transcript,
120s child limit and original Job controls/research fixtures. Add a separately
identified optional-output-mode read supplement using the exact same installed
interpreter, guard and existing Catalog at existing observation stages:

- After the original QUEUED read: explicit json equals original stderr bytes;
  text returns the independent full parent literal+six-field oracle.
- Core profile after original FAILED read: the same two comparisons.
- Native-source profile after original SUCCEEDED best and original
  SUCCEEDED/NOT_EVALUABLE reads: one text-flag call at each stage, exact original
  stdout bytes and empty stderr, preserving null truth/value.

Exactly four additional READ-ONLY calls per completed invocation. One cumulative
counter max4 across all stages; each added child timeout15s, hence at most60s
combined child timeout ceilings. This is NOT a shared elapsed-wall deadline:
existing run-job/control work between observation stages retains its own old
bounds. Do not claim the finding helper's90s/7-call contract applies here.
Do not increase existing120s parent child, control5s/10s or CI30/40/15min limits.

Save actual raw stdout/stderr, byte lengths/SHA, argv/exit/timeout and per-call
Catalog + source/upstream full name/type/file-byte inventories; exclude nothing.
Preserve observations BEFORE raising any acceptance failure. The parent oracle
must not import the production renderer. Reuse the old guard; record actual
source helper copies and hashes. These checks are instrumentation, not hostile
isolation or an independent remote post-run filesystem audit.

No new submit/run/reconcile/retry/recover, freeze/reservation/native replay,
worker, Job/protocol/research attempt is added for this supplement. Existing
before/after original ledger and original11slots must match. Observation data
is CI-only, not a stored domain receipt, SDK/API or research authority.

## Completion and retained limits

All project imports/tests/lint/format/type/build/native run REMOTELY. This
source requires its own full17-job Engineering plus Docs/transport/reference
contract checks, focused JUnit and actual installed archive/wheel evidence.
Previous PR125 green is historical, not this source's validation. Preserve all
actual failures/cancellations/partial results and explicit attempt provenance.

M1DISABLED/not integrated; M2unsupported; human securityUNASSIGNED/NOT_PERFORMED;
external-human0/0/PENDING/#24OPEN. Originalshared5/8/11/golden/PR94/reference24+21=45/
600/10/2 unchanged. No reset/refund/committed result rerun/AWSStart/new host
qualification/original24 rerun/oldhost export or ACK/outreach/listener/release.
Do not change any CLOSED audit. Owner acceptance of this new slice is PENDING.
