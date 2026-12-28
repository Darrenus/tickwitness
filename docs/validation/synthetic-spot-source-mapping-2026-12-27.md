# Synthetic spot source mapping qualification

This records public original-synthetic development and necessary infrastructure qualification for [R2-01e](../planning/synthetic-spot-source-mapping-2026-12-27.md). It does not contain actual source material or private evidence. Source-bound complete CI and artifact custody are reported in [PR161](https://github.com/Darrenus/tickwitness/pull/161); this page does not claim that a later candidate passed before its own checks finish.

## Actual mapping

The CLI and immutable application service derive six observation variants, a source-occurrence crosswalk and a manifest from a bounded synthetic request. An independent reader checks correspondence to the original input and all three output byte strings, including payload tampering followed by recalculated content IDs. The [guide](../spot-source-mapping.md) documents rejection accounting, exact artifact strings and the synthetic-only boundary.

The original candidate's [Engineering run](https://github.com/Darrenus/tickwitness/actions/runs/52071076537) retained 247 focused mapping regressions and an installed-wheel check outside source: four derivations, four independent readers, eight child processes under one shared 60-second deadline. It also retained the previously qualified CASH, SDK and execution-control checks. That run failed overall: Ubuntu Python3.12 executed a Job journal boundary failure, two macOS jobs had no assigned runner, and package preview did not execute. Successful jobs do not make that candidate successful. Its failure and unavailable preview remain preserved.

## Necessary journal correction

The failed controller test observed an optional rollback journal whose successful named metadata sample had the held inode but zero links. The old regular-file guard refused it as a storage error. The old trace did not establish a later held-descriptor sample, a fresh missing name, or a specific writer as the cause; those fields remain unknown.

The [new contract](../contracts/job-journal-named-zero-link-conflict-v1.md) was published before the regression and implementation. Only read-only observation of the fixed optional journal may take this branch. Both sampled identity and a fresh held-descriptor sample must be regular, match the original inode and have zero links. One further no-follow named lookup must actually return ENOENT. The operation then refuses with the existing read-conflict result; it does not execute observer SQL or return state. Any present replacement, held-descriptor error, unsafe type, mandatory file, writer path, WAL or shared-memory path retains the strict storage-error behavior. Caller retry deadlines do not change.

| Remote qualification | Actual outcome |
| --- | --- |
| [Unchanged-adapter RED](https://github.com/Darrenus/tickwitness/actions/runs/52108995647) | Six selected cases executed and failed with the old storage error; zero collection errors or skips. The expected-failing GitHub job remains failed. |
| [Corrected-adapter GREEN](https://github.com/Darrenus/tickwitness/actions/runs/52110099416) | The exact same executed regression file plus existing journal, SQLite store and all four original durable-cancel variants: 148 tests, zero failures, errors or skips. Full type checks, source lint and formatting checks passed. |
| Installed GREEN wheel | Adapter bytes matched the corrected source from site-packages outside checkout. Mapping's four derivations and four readers passed within their unchanged shared 60-second deadline. |

The regression uses a real SQLite commit/unlink and real held-descriptor metadata. Its first named zero-link sample is injected from actual descriptor metadata. It therefore tests the specified refusal branch without claiming to deterministically reproduce the kernel's internal named-stat race. Thirty negative cases retain strict refusal. All original durable-cancel assertions remain unchanged. A normal full matrix must still validate the final source, including the new 36-case file and its dedicated JUnit artifact in the existing quality job.

## Capacity and remaining work

The necessary correction has a 2h maintenance forecast inside the already selected R2-01e 6h, including necessary qualification once; it is not an additional allocation. Actual effort remains UNMEASURED. R2 remains 34h: 16h accepted engineering, 6h selected and 12h uncommitted; specialist/quality forecasts remain 198h/90h. The displaced original multi-episode/cross-environment report scope remains deferred and incomplete.

No research, model, native, source-acquisition or AWS window is reopened. Original successful work and closed failure evidence remain intact. Final-source qualification does not reset any original wallet. ModelPAUSED, M1DISABLED, M2unsupported, human0/0 PENDING, independent securityNOT_PERFORMED, DataReady=false and ALPHA/HOLD/CURRENT132 remain. State/PIT, authorized actual mapping, native integration and a prospective first real case still require separately selected scope. This slice does not require AWS.
