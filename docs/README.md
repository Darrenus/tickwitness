# Documents

New here? Read the [front page](../README.md), then the [quickstart](quickstart.md). Guides and contracts are mostly in
Chinese, code and command output are in English. A contract is the exact rule that the code and its tests follow.

## Use it

| Document | Purpose |
| --- | --- |
| [Quickstart](quickstart.md) | Clean installation, synthetic replay and portable offline verification |
| [Data import guide](data-import.md) | Executable import/inspect workflow, format, limits, and trust boundaries |
| [Frozen protocol guide](research-protocols.md) | Bind actual data/source, seal a declaration, read development data and verify confirmation denial |
| [Bounded replay guide](replay.md) | Install the optional engine, qualify a sealed dataset, inspect trace/completeness and compare results |
| [Complete evidence workflow](evidence-workflow.md) | Run import → v2 freeze → budgeted replay → export → portable offline verify |
| [Scenario workflow](scenarios.md) | Validate declarations, execute budgeted stress, re-audit baseline/scenario pairs and locate trace changes |
| [Queue workflows](queues.md) | Verify gross flows, execute both models with one budget, and inspect paired semantics without promoting sensitivity to a finding |
| [Exact synthetic CASH inspection](spot-cash.md) | Inspect fee-inclusive funding, immutable partial settlement, duplicate handling and EOF locks |
| [Synthetic spot preflight](spot-preflight.md) | Check grouping, declared accounting and exact units of a synthetic spot fixture |
| [Synthetic spot source mapping](spot-source-mapping.md) | Derive observations from synthetic source records, with an index back to every source |
| [Synthetic spot prefix query](spot-prefix-query.md) | Rebuild the declared book after a prefix of complete synthetic records, up to a receive time |
| [Python SDK](python-sdk.md) | Versioned data/declaration/development-read subset and an independent installed consumer |
| [Own-case onboarding](user-onboarding.md) | Supported route selection, pinned accepted artifacts, consent and actual-operation records |
| [DatasetStore backup rehearsal](dataset-backup-rehearsal.md) | Selected bounded backup/new-root restore experiment and failure evidence; own verification pending |

## Read results and recover

| Document | Purpose |
| --- | --- |
| [Reading findings](finding-readout.md) | Read a sealed finding report as text and hand it over |
| [Reading Job results](job-result-readout.md) | What `read-job-result` prints when a Job has not succeeded |
| [Incident recovery](incident-recovery.md) | Diagnose a failure, keep the original files, decide on the smallest recovery |
| [Reproduction kit](alpha-reproduction.md) | Check the shipped results on your own machine and send back what happened |
| [Agent reproduction](agent-blind-reproduction.md) | A blind check by AI agents; its model runs are paused |

## Support and releases

| Document | Purpose |
| --- | --- |
| [Versioned support](support.md) | Fixed 0.1 publication, current 0.2 SDK/CLI scopes, evidence layers and self-service recovery |
| [Current candidate and beta readiness](beta-readiness.md) | Exact accepted build, task/environment support and human-dependent ALPHA/HOLD decision |
| [0.1.0a1 preview notes](releases/0.1.0a1.md) | Candidate artifacts, release gates and known limitations |

## Design

| Document | Purpose |
| --- | --- |
| [DDD domain model](architecture/domain-model.md) | Ubiquitous language, bounded contexts, aggregates, invariants |
| [System design](architecture/system-design.md) | Modules, runtime, data flows, APIs, execution and recovery |
| [Architecture decisions](architecture/decisions.md) | Initial decisions and explicit reconsideration triggers |
| [Security and operations](operations/security-and-operations.md) | Isolation, supply chain, observability, backups and response |
| [Quality and research validation](quality/quality-strategy.md) | Research correctness, verification matrix and release gates |
| [Development entry point](development.md) | Locked environment, local checks, package build and current limitations |

## Contracts

| Document | Purpose |
| --- | --- |
| [Execution trust model](contracts/execution-trust-v1.md) | Current M0 controls, disabled M1 requirements, unsupported M2, threat register and enablement gates |
| [Restricted reference contract](contracts/restricted-reference-v1.md) | Selected remote environment, concrete limits, actual-host evidence and fixed negative qualification; M1 product admission disabled |
| [Conserved tagged queue contract](contracts/tagged-queue-v1.md) | Freeze a separate conditional claim and total-depth projection, partition trades once, and mark inventory before administrative cleanup |
| [Portable tagged pair evidence](contracts/tagged-pair-evidence-v1.md) | Export both committed witnesses, relocate the sealed closure and independently re-audit with core only |
| [Frozen tagged finding authority](contracts/tagged-findings-v1.md) | Freeze a separate scoped report authority, issue deterministic findings and verify the full fourteen-role closure with core only |
| [Frozen search candidate plans](contracts/search-plan-v1.md) | Reproduce grid/random proposals, preserve duplicate and rejection decisions, and recheck the actual development source |
| [Persistent candidate execution](contracts/search-execution-v1.md) | Run eligible candidates against the original shared budget and re-audit their dispatch/attempt/outcome links with core only |
| [Supervised campaign budgets](contracts/campaign-budgets-v1.md) | Freeze evaluation, execution-time and managed-payload limits; stop explicitly and preserve committed results |
| [Scoped search findings](contracts/search-findings-v1.md) | Freeze a separate stress criterion and re-audit exact witnesses, coverage, budget stops and unknown cases |
| [Legal reduction inputs](contracts/reduction-input-v1.md) | Preserve the full necessary prefix, shrink supported parameters and independently recompute prepared inputs without replay authority |
| [Budgeted prefix execution](contracts/reduction-execution-v1.md) | Replay from the original snapshot, preserve incomplete EOF state and inspect committed account/order/pending evidence without another attempt |
| [Bounded local reduction](contracts/reduction-search-v1.md) | Owner-accepted seven-to-four-event reduction with three-valued preservation, immutable cancellation/stop evidence and original shared budget |
| [Original/reduced evidence comparison](contracts/reduction-comparison-v1.md) | Owner-accepted read-only comparison, canonical export verification and Markdown review |
| [Durable local Jobs](contracts/job-lifecycle-v1.md) | Coordinator-owned state, independent Job attempt, worker heartbeat, failure diagnosis and verified comparison results |
| [Read-only attempt recovery](contracts/reduction-attempt-recovery-v1.md) | Frozen-input and original-ledger revalidation; inspect consumed attempts and recover committed final manifests without replay |
| [Managed native reduction Jobs](contracts/native-reduction-jobs-v1.md) | Original-budget admission, coordinator-only publication and independent native result audit |
| [Replay adapter plugin v1](contracts/replay-adapter-plugin-v1.md) | Explicit capability/version negotiation and reusable core result contracts; trusted local provider only |

All contracts are in [contracts/](contracts), all decisions in [adr/](adr).

## Product and research

| Document | Purpose |
| --- | --- |
| [Product strategy](product/product-strategy.md) | Users, workflows, scope, differentiation, product outcomes |
| [Discovery and adoption](product/discovery-and-adoption.md) | User validation, experiments, ecosystem, adoption gates |
| [Engine selection](research/engine-selection.md) | Limited integration decision, partial-fill evidence, timing and queue restrictions |
| [Engine feasibility comparison](research/engine-comparison.md) | Version-fixed synthetic spike evidence and unresolved selection gates |
| [Replay baseline](research/sprint-03-replay-baseline.md) | Ten independent runs, original timings, golden trace and controlled input difference |
| [Sources](references.md) | Primary references and evidence boundaries |

## Plan and status

| Document | Purpose |
| --- | --- |
| [Current recruitment gap](planning/s12-02-recruitment-gap.md) | Empty actual case register, verified counts and unresolved human-participation evidence |
| [Sprint 13 status](planning/sprint-13-status.md) | Actual model acceptance, reference qualification and separate review/human gates |
| [Sprint 14 status](planning/sprint-14-status.md) | Accepted baseline and selected inspection slices, uncommitted capacity and deferred transport demand |
| [Sprint 9 status](planning/sprint-09-status.md) | Preparation, actual execution and local reduction acceptance gates |
| [Sprint 10 status](planning/sprint-10-status.md) | Managed comparison implementation review; retry and cancellation remain separate gates |
| [Sprint 17 status](planning/sprint-17-status.md) | Selected #49 scope, frozen contract, own validation and unchanged gates |
| [Sprint 1 status](planning/sprint-01-status.md) | Evidence-based progress and remaining external dependencies |
| [Sprint 2 status](planning/sprint-02-status.md) | Implemented data scope and unresolved research/selection gates |
| [Sprint 3 status](planning/sprint-03-status.md) | Adapter, trace and baseline progress with remaining research execution gates |
| [Sprint 4 status](planning/sprint-04-status.md) | Accounting audit, executable protocol, evidence packaging and remaining preview gates |
| [Roadmap](planning/roadmap.md) | 24 two-week Sprints, release gates, capacity assumptions |
| [Sprint backlog](planning/sprint-backlog.md) | Stories, dependencies, acceptance criteria and deliverables |
| [GitHub execution index](planning/github-backlog.md) | Links to 24 planned Sprint milestones and 72 story issues |
| [Agile working agreement](planning/working-agreement.md) | Refinement, Definition of Ready/Done, review and change control |
| [Requirements traceability](planning/traceability.md) | Domain rules and product goals mapped to stories and release evidence |

Older notices of the front page: [README records until December 2026](planning/readme-records-2026-12.md).

## Security reviews

| Document | Purpose |
| --- | --- |
| [Actual EC2 evidence](security/ec2-reference-recovery-v3-evidence-2026-11-27.md) | Fixed 24-control PASS and closed historical retrieval; failed original ACK handoff retained |
| [S13-02 owner acceptance](security/s13-02-owner-review.md) | Accepted bounded revision and actual merge, retained limits and original review inputs |
