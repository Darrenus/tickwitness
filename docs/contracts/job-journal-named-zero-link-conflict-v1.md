# Named zero-link optional Job journal observation conflict v1

Status: prospective pre-implementation freeze, 2026-12-27 UTC. This contract and
[ADR0078](../adr/0078-named-zero-link-journal-read-conflict.md) must be the **only
two files** independently committed, pushed and exactly read back before new
RED tests or adapter changes. A separate freeze ref preserves PR161's original
source and still-returning results. Historical [0054](job-journal-unlinked-read-conflict-v1.md)
and [0059](job-journal-turnover-conflict-v1.md) remain unchanged.

## Observed failure and bounded inference

PR161 source `aabb53b7fd8d5b749652e9390c7a496cced6a20c` naturally failed the
Ubuntu24.04/Python3.12 live peer-cancel regression. The original traceback reached
`store.get` → `_connection` → optional-journal `_regular` final validation.
The logged initial and named samples have the same device/inode/REG type,
with initial nlink1 and named nlink0. The complete failing log is retained;
this is an actual executed failure, independent of the two Mac no-host outcomes.

These two logged samples do **not** prove the descriptor's later current link
count, a subsequent actual named ENOENT, writer legitimacy, a normal COMMIT or a
particular kernel scheduling history. Preserve the original failure and this
uncertainty. Existing0059 explicitly grants no new conflict9 for same identity;
its different-inode REG1 turnover rule cannot silently be generalized here.

SQLite documents rollback-journal deletion as part of committing in DELETE
mode. This supports a possible lifecycle transition, not attribution of the
observed failure to an authorized writer. [SQLite locking reference](https://www.sqlite.org/lockingv3.html).

## Exact additional refusal route

The only eligible caller is the existing `_connection(write=False)` preflight
of fixed optional `catalog.sqlite3-journal`, with the existing internal
`transient_journal` flag. O_RDONLY alone is insufficient; writer preflight also
reads metadata. Mandatory catalog/lock files and generic file helpers gain no
permission. At the existing first-fstat or final-restat boundary, all three
observations are required together:

1. The named no-follow stat snapshot succeeded, is REG with nlink exactly0,
   and its `(dev,ino)` equals the original held journal identity. It is not a
   symlink, hardlink/alias, other inode or inferred absence.
2. Rechecking that held descriptor with actual `fstat` succeeds: current REG,
   nlink exactly0 and the same original `(dev,ino)`. A stale initial sample is
   insufficient. Descriptor errors are strict failures, including an ENOENT
   originating from fstat; they must not be mistaken for named absence.
3. Perform **one** fresh `os.stat` of that exact name under the same trusted
   root directory descriptor with `follow_symlinks=False`. Only an actual
   `FileNotFoundError` with errnoENOENT permits the existing optional-journal
   read-conflict handler. Preserve that real exception as its cause.

The outcome is existing `JobConflictError` / `job_conflict` / exit9: refuse this
observation, open no SQLite observer connection, return no job/history/result,
and close the held FD on all branches. At a final validation boundary an
internal context may already have held/yielded its descriptor; it still has
not yielded a business observation or opened the observer connection. This is
not acceptance of the unlinked descriptor or journal contents.

If any fresh name exists again, including a same-identity relink, different
regular replacement or unsafe type/alias, this **new** route remains strict3.
Do not reinterpret that additional fresh sample through the old different-inode
turnover rule to turn it into9. All nonENOENT errors, held-FD failures, observed
linked held inode, wrong flag/name, mandatory/write/WAL/shm and other existing
strict guards remain3. The original0059 different-inode REG1 rule and existing
actual named-ENOENT routes keep their already frozen meanings outside this new
candidate branch. This narrowly supersedes0059's “sameidentity no new9” only
when all three stated samples exist.

The extra named stat is a single classification probe, **not** a retry loop,
read scan, repair, unlink, recovery or success retry. The service does not
reschedule a Job, create an attempt, modify a catalog, acquire a new protocol
slot or expand the existing5s controller/10s policy window. A caller may retry
only a read within its already established bounded interval, starting all
validation afresh. Metadata cannot authenticate who changed the journal.

## Remote RED, GREEN and unchanged negative guards

All project tests/imports/lint/builds execute remotely. First add a new focused
regression file against the exact unchanged AABB adapter blob; publish a
separate bounded RED ref and retain its source/adapter/test identities,
actual checkout/run, full logs and failing JUnit. Do not edit the old broad
journal-race file, weaken the original cancellation assertions, skip/xfail,
serialize the controller, catch generic StoreError or retry the workflow until
green. The original failure remains a separate immutable record.

The deterministic test must use an actual regular open journal FD, unlink it
through a controlled real transaction/filesystem transition, and obtain real
held REG/nlink0 metadata. Inject the named same-identity REG0 snapshot from
that real metadata at the selected boundary, then delegate the one fresh named
lookup to the actual OS so it returns real ENOENT. Label this instrumented
schedule honestly: it reproduces the missing classification branch, not a
claim that an unmodified named-stat syscall's zero-link race or the historical
writer has been reproduced. Cover both first-fstat and final-restat branches
and get/events/result with zero observer SQL, no returned observation, exact
ENOENT cause, closed FD and unchanged evidence relative to the writer's
post-transition state. A later explicit fully validated read may succeed.

Adversarial cases must retain strict3: fresh same-identity existing name,
regular replacement, alias/symlink/FIFO/directory, held still linked or wrong
identity/type, fresh EACCES/EIO/ELOOP/ENOTDIR, fstat errors including ENOENT,
wrong internal flag/name, mandatory catalog/lock, writer and WAL/shm. Validate
that the one fresh probe occurs only for this exact candidate and never loops.
Existing named-ENOENT9 and distinct-inode0059 cases retain their prior tests.

After publishing RED evidence, implement only the frozen refusal branch and
require the same test blob to pass on GREEN. Then run the existing journal,
Job/store/controller, all four cancellation combinations, installed consumers
and required final-source CI within their original caps. A source change needs
its own actual evidence; old feature passes or platform recovery cannot hide
this executed failure. No test is run merely to replace the historical red.

## Capacity and persistent gates

This is necessary acceptance maintenance **inside the selected R2-01e6h**.
The2h forecast for correction/RED-GREEN/evidence is a sub-work re-estimate,
not an additional2h, a separate reserve draw or a claim of measured effort.
R2 remains34h=16accepted+6selected+12UNCOMMITTED (02=10/03=2), with business
parents still notDone. Original specialist198h/quality90h do not increase;
actual effort UNMEASURED. No claim is made about a historical S15 reserve.

Original protocol/SDK/worker/preview budgets and all expired windows remain
unchanged. Read-only recovery of already existing CI bytes has its own explicit
bounded scope and does not execute tests or reset an original clock. Model
PAUSED, M1DISABLED, M2unsupported, external-humanPENDING, securityNOT_PERFORMED,
ALPHA/HOLD/CURRENT132 persist. No AWS start, actual-source read, model/native
qualification, new research execution, release, outreach or committed-result
rerun is authorized by these two documents.
