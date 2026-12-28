# ADR0078: Refuse a named zero-link journal only after fresh actual absence

Date2026-12-27 UTC. Status: prospective pre-implementation freeze for necessary
R2-01e acceptance maintenance. Contract:
[Named zero-link optional journal conflict v1](../contracts/job-journal-named-zero-link-conflict-v1.md).
Publish only these two docs on an independent freeze ref and exactly read them
back before RED tests or source changes; PR161/AABB original evidence stays intact.

## Context

The actual AABB Ubuntu3.12 cancellation-controller failure logged an initial
REG/nlink1 and a named same-inode REG/nlink0, then raised JobStoreError. The
trace does not independently record a current held0 sample or fresh named
ENOENT. It cannot identify a legitimate writer or confirm a normal SQLite
COMMIT/kernel race. ADR0054 covers actual named absence after an unlinked open
FD; ADR0059 covers held0 plus a distinct named REG1 and explicitly leaves
same identity without a new9. Existing policy therefore needs a new narrow
freeze, not an undocumented reinterpretation or catch-all test retry.

## Decision

Only the existing read-only fixed optional journal preflight can gain this
refusal route. Require successful named same-original-identity REG0 snapshot,
actual held fstat REG0/same identity, then exactly one fresh named no-follow
stat under the trusted root yielding actual errnoENOENT. Propagate that real
named exception to existing conflict9. Return no business observation, open no
SQLite observer connection and close the FD. A descriptor error, even ENOENT,
is not a named absence proof.

A fresh present name of any kind, replacement/relink/alias/unsafe type, linked
held FD, wrong identity/flag/name, writer/mandatory path, nonENOENT IO or FD
failure remains strict3 for this branch. Do not feed a failed fresh-present
candidate back into0059's different-identity classification to broaden9.
Existing0054/0059 branches retain their frozen rules outside this explicit
exception. The additional probe does not retry the observation or certify
writer legitimacy, safe journal contents or an invisible mutation history.
Do not extend5s/10s or any original resource/execution clock.

## Qualification and consequences

Before adapter modification, remote RED must exercise the new expected9 with
the old adapter bytes unchanged. Use real held zero-link FD metadata for a
controlled injected named snapshot and an actual OS fresh ENOENT; state the
injection and limits of historical causality honestly. Cover first/final
boundaries, get/events/result, no observer SQL, exact cause and FD closure,
then strict negative variants. Preserve the existing broad journal tests and
live cancellation assertions. GREEN uses that same new test blob and fixed
adapter; own final-source complete CI is required, with original failures
retained and no retry-until-green or platform cancellation called success.

The2h maintenance forecast is included in R2-01e's already selected6h, not
added or borrowed from an unconfirmed old reserve. R2 remains34=16accepted+
6selected+12uncommitted; original198/90 remain, actual effort UNMEASURED.
No API/schema/SDK/Job/research authority, budget refund/reset, automatic retry,
AWS/model/real-data work, M1 enablement, human credit or release follows.
