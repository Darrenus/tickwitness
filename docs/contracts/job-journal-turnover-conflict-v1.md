# Optional Job journal turnover observation conflict v1

Status: FROZEN before implementation, 2026-11-29. S15 ongoing-quality companion,
not an additional feature story or S15-01 capacity. Bounded4h forecast within
the original15h ongoing-quality reserve: contract1+implementation1+remote1+docs1;
no actual-effort claim. S15 original34h stays8selected+26UNCOMMITTED, parent#43
original14h/remaining6, stable72parents and all common research budgets unchanged.
This contract and [ADR0059](../adr/0059-optional-journal-turnover-conflict.md)
MUST be the only two files committed, actually pushed and exact revision read
back before companion implementation. A separately published freeze ref avoids
cancelling the still-running PR123 source; the same commit remains an ancestor
of the final feature source. Do not rewrite old frozen contracts or CLOSED data.

## Actual evidence and unresolved origin

Current4979ba8's Ubuntu native full-suite job141299035983 in Engineering46247871439
naturally failed:6206PASS/1FAIL/3SKIP/313warnings999.50s. The original controlled
peer-cancel regression reached optional journal _connection:399 and _regular:322
postyield final named stat, which succeeded but failed identity/type/link checks.
Actual stat tuples were NOT logged; the exact failed predicate remains UNKNOWN.
Do not assert that this historical event was a confirmed legitimate rollover.
All six core suites and four controls passed; that does not supersede this failure.

A real COMMIT unlink followed by a new BEGIN recreating a rollback journal can
produce old heldREG/nlink0 plus named newREG/nlink1/differentidentity. Arbitrary
regular-file replacement can produce identical observations. Metadata cannot
prove writer legitimacy, journal validity or safe contents. Reproduce the former
with real SQLite transactions; keep both cases as refused observations.

## Explicit refusal-classification refinement

Only _connection(write=False)'s fixed OPTIONAL catalog.sqlite3-journal preflight
may select this route, via its existing transient_journal flag. A descriptor's
O_RDONLY mode alone does not authorize it; writer preflight also reads metadata.
No change to mandatory catalog/coordinator.lock or generic safe-file primitives.

At the first fstat or final named restat boundary, require ALL of:

1. The held descriptor is still a regular file, now with st_nlink exactly0.
2. A real named os.stat(no-follow, same trusted root fd) succeeds.
3. That named entry is REG with st_nlink exactly1 and its (dev,ino) differs from
   the held descriptor's current identity.
4. The original read-only fixed optional-journal flag/name gate is true.

For these observations raise existing JobConflictError with the existing
read-busy message/exit9 BEFORE opening a SQLite observer connection or yielding
an observation. Do not open/read the replacement, return a job snapshot,
validate/authenticate it, retry/rescan, recover a journal, write or extend time.
This is inability to establish a stable optional-journal observation, NOT a
claim of ordinary rollover or harmless corruption. A later explicit read must
start fresh complete validation; service introduces no automatic retry.

This INTENTIONALLY supersedes the prior strict3 expectation ONLY for arbitrary
unaliased REG replacement that also leaves the held REG inode unlinked and
matches the exact read-only gate. Frozen0040/0054 remain historical; the existing
replacement test must explicitly expect refusal9 AND zeroSQL/no observation.
No assertion is silently dropped and no returned success is manufactured.

Actual named ENOENT continues the existing read-only optional-journal conflict9.
An unlinked descriptor is NEVER accepted. Any named unsafe type/symlink/FIFO/
directory, alias nlink>1, old nonREG or observed stilllinked inode,
writer/mandatory/incorrectflag or name, permission/EIO/ELOOP/ENOTDIR and other
IO retain strict3. Same-identity observations gain no new9; existing validation
remains unchanged. No unlink/relink history entirely between samples is detected
or certified; test observed linked/aliased shapes rather than invisible history. Recheck current held metadata at final boundary before choosing
new9; descriptor closure is guaranteed for every branch. No catch-all
JobStoreError→conflict conversion or general replacement tolerance.

## Required remote RED and positive/negative acceptance

All project execution is REMOTE. Before adapter changes, publish new tests with
old adapter bytes unchanged to a separate bounded RED ref. Dispatch the existing
Engineering workflow identity against that ref using a focused remote-only
workflow definition; no PR listener or production mode. Require actual failing
JUnit/trace showing this precise new expectation, not a simulated desired error.
No new source-run native/qualification or original research execution in this RED.
Keep the failing source, test blob, adapter blob, actual run/checkout and complete
logs/JUnit/metadata; separate branches must not cancel active PR123 evidence.

Use existing real_journal fixtures. For first-fstat and final-restat boundaries,
perform real writer COMMIT→BEGIN/create new rollback journal between actual
reader syscalls. Observe oldFD REG/nlink0 and namedREG/nlink1/differentidentity;
delegate actual OS calls and assert exacttuple facts, zero reader SQLite
connections, no returned observation, closeheldFD, unchanged post-boundary
source/catalog/control bytes and original Job/history. Exercise get/events/result.
After writer rollback, an EXPLICIT fresh read must succeed under unchanged
original identities. This reproduces a possible cause, not proof of the old one.

Also cover indistinguishable real os.replace REG refusal9 at both boundaries;
linked-old rename, observed sameidentity/alias shapes, unsafe namedtypes, falseflag/name,
writer and mandatory files stay3. Actual ENOENT stays9; other syscall errors3.
Use POSIX metadata only, no source repair, new SQL observation or bypass.

Preserve the original four controlled cancellation cases, their complete
assertions, injected read/gate contention and original5s controller/10s policy
windows. Do not catch generic IO, insert success sleeps, serialize the test to
hide real contention, skip/xfail or widen a deadline. Existing journal tests,
Job/store/control suites and own final-source full17job including installed
archive/wheel must pass. Positive tests cannot inherit4979's partial passes.
No new installed research calls, authority, budget slots or public API/schema.

## Gates and publication

Originalshared5/8/11, golden, PR94, reference24+21=45 and600/10/2 unchanged;
no reset/refund/committed-result rerun, AWSStart/newqualification/original24rerun,
oldhost export/ACK, outreach, listener or release. M1DISABLED/notintegrated,
M2unsupported; securityUNASSIGNED/NOT_PERFORMED, externalhuman0/0/PENDING/#24OPEN,
emptycases/contactUNKNOWN/noactivation30daywindow. CI/AI/owner do notfillhuman gates.
PR122's scoped legacy exception is not a future waiver. Final candidate stays
Draft/ownerPENDING; parent#43 remainsOPEN. Record this companion separately and
preserve both previous natural failures and all immutable evidence.
