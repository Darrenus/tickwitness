# ADR0059: Refuse unstable optional-journal observations as conflicts

- Status: Accepted for pre-implementation freeze, 2026-11-29.
- Scope: S15 ongoing-quality companion, bounded4h within original15h reserve.
- Contract: [Journal turnover conflict v1](../contracts/job-journal-turnover-conflict-v1.md).

## Context

PR123/source4979's actual Ubuntu native suite failed the unchanged live peer-cancel
test at optional journal final named-stat validation. Actual tuples are UNKNOWN.
Normal SQLite COMMIT→new BEGIN can recreate that name; regular os.replace can
produce identical metadata. Existing0054 classifies all named replacements as3,
while the genuine controller correctly retries only original conflict9 within5s.

## Decision

Freeze an explicit narrow refusal-classification refinement before changing code.
Read-only fixed optional journal ONLY: held currentREG/nlink0 plus actual named
REG/nlink1/different(dev,ino) refuses observation via existing conflict9. Cover
firstfstat and finalrestat. No SQLite observer open, replacement content read,
authentication, successful snapshot, automatic retry, repair or extended window.
This cannot certify which writer acted. Actual namedENOENT keeps existing9.

Explicitly supersede only the indistinguishable safe-shaped REGreplacement's
old3 expectation; retain strict3 for unsafe types/aliases, observed linked-old,
wrongname/flag, writer/mandatory and otherIO. Sameidentity gains no new9 and
keeps existing validation; invisible unlink/relink histories are not certified. Keep controlled-cancel assertions,
5s/10s bounds and injected conflicts unchanged. Do not hide it by serializing
or broadly catching IO in the test. No domain/public API/schema/budget changes.

## Validation and consequences

First publish two docs only/readback. Then real remote RED with unchanged old
adapter on a separate focused ref; realCOMMIT→BEGIN/races/get-events-result,
FDclosure/zeroSQL/unchanged evidence. Preserve previous raw failures and tuples'
UNKNOWN origin. Final adapter must pass that same test blob, all original
negative guards/control suites and own full17job/actual installed evidence.
Original S15feature8/34, parent6remaining,72parents and research budgets remain;
this maintenance companion uses original ongoingquality, no actualhoursclaim.
M1 stays disabled/securityNOT_PERFORMED/externalhumanPENDING; no freshAWS/native
qualification or historical result rerun. New candidate owneracceptancePENDING.
