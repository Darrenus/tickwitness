# Agent blind reproduction v1

Frozen before implementation, 2026-12-03 Asia/Singapore. The owner explicitly
requests a prospective dynamic technical reproduction route using execution
agents and independent remote sandboxes. This supersedes the previous plan's
instruction to wait for human participation before selecting this technical
spike; it does not change historical evidence into human participation.

## Scope and capacity

Select S16-03b from #48's original remaining5h as a bounded feasibility spike:
protocol/interface1h, controller/sandbox2h, remote controls/capability1h,
evidence/decision1h. These are forecasts, not measured effort. S16 original32h
becomes15accepted+5selected+12UNCOMMITTED (#46original12h). No extra capacity,
new stable parent story, or second charge to #131's completed4h maintenance.
The old parent acceptance and any displaced human release prerequisite remain
explicitly outstanding; a technical spike does not complete beta adoption.

The first subject is the original PR94 core-only kit, not a newly rebuilt wheel:
archive415320B/SHA256
`0d70d81486c4286c0dbe60d2858ee6afcdd8a05d9f54c9c511b9101d7ef80f8f`,
kit ID `1948ec39d572eb928fbfe73eaafe1f48b9df5523d8e4533754865a26e7b599b9`,
wheel SHA256 `b2da2e18d425cca869628948d4e2a48cbb63642451ad4d4356e9b5fbb039a6ce`.
Preserve the original archive, guide, runner, manifest, producer and scorecard
schema. Only synthetic, previously shared evidence is redistributed as a test
fixture; never copy the owner's returned submissions or personal environment
notes. CURRENT132 SDK handoff and its two fixed artifacts remain separate.

## What the new gate means

The new observation is `agent_blind_reproduction_observation_v1`, schema1,
role `AUTOMATION`, scope `AGENT_BLIND_TECHNICAL`. It may qualify installation,
documented operation, bounded content reproduction and failure diagnosis for
the actual tested profiles. It is a prospective successor for this technical
reproduction task, not an edit of `alpha_scorecard_v1` or its fixed human gate.
Old #24 human counts stay0/0/PENDING; #46's real3/2 activations, human usability,
research decisions and30day reuse cannot be credited to agents. Product beta
and independent security release policy require separate explicit decisions.
M1 remainsDISABLED/notintegrated, M2unsupported, securityNOT_PERFORMED.

No native execution, confirmation access, new research attempt, reservation,
refund or reset is permitted. Reauditing the kit and its publication probes
uses the old core-only route. Original5/8/11 histories, golden, PR94,
reference24+21=45 and600/10/2 remain unchanged. The separate existing SDK
qualification32admissions/SAME180s and all original17 Engineering jobs/caps
remain unchanged. All project execution, installation and tests are remote
GitHub Actions CPU; local work is static editing/Git/gh/inert data inspection.

## Independence and bounded blindness

Run two fresh model sessions, each in a separate non-root Docker container,
with distinct writable filesystems, no shared writable cache, no subject
network, and no host checkout, token, grader or other session trace mounted.
One remote VM can host both containers: record this shared kernel/host and do
not call them independent machines, independent humans, or statistical IID
samples. Same-model sessions remain correlated. More coverage must be
demonstrated by named exercised cases; no claim of superiority over human
testing follows merely from agent count or trace volume.

Actors receive only the kit's public guide/task, separately trusted archive
and kit pins, their paths, and their own terminal history. Public examples and
model training may already contain expected outcomes; blindness is only to
this campaign's assigned initial state, hidden grading material and other
actor results. The actor must choose real terminal actions at runtime and see
actual results before deciding its next action. A prerecorded script followed
by an agent-written report is a control fixture, not an execution-agent run.

Coordinator conditions are one intact archive and one damaged COPY under the
same original trusted pin, randomly assigned to opaque session IDs before
the first inference. Keep the assignment, before hashes and actor packet
hashes outside actor filesystems. Never modify the original archive or mint a
replacement trusted pin. Actors may infer their initial state by operating.

## Controller and transport

`scripts/agent_blind_reproduction.py` is test infrastructure, not a product
SDK, research execution bridge or M1 backend. A configured model/API/remote
driver, fresh-session semantics and an image digest must be bound in a
campaign manifest before actual subject inference. The owner's chosen entry
is currently unspecified; missing or unsupported transport is
INFRA_UNAVAILABLE, never a synthetic agent success. Do not guess a provider,
model ID, localhost reachability or credentials. Secrets stay on the trusted
controller; no authorization header or key enters actor context or artifacts.

An initial OpenAI-compatible transport may be supplied, but only used when the
owner confirms that protocol and a reachable HTTPS base/model. The controller
accepts exactly JSON actions: run has `action="run"` and bounded `command`;
finish has `action="finish"`, `verdict="completed"|"blocked"`, and bounded
`summary`. Reject duplicate/unknown keys, malformed JSON, NUL and oversized
commands; no fallback to executing prose or fenced code. Actual provider/model,
request IDs and usage are recorded where returned; missing metadata is UNKNOWN,
not invented. A missing provider prevents an actual qualification campaign.

The independent verifier runs outside actor control. A claim or stdout saying
PASS is insufficient. For the intact case require actual installed frozen
wheel identity, automation submission, original scorecard and publication
evidence, and trusted re-verification against the intact kit using the core
CLI. For the damaged case require observed original-pin mismatch, blocked
completion and no extracted kit, installed subject or submission. Bind actual
before/after inventories and grader results to the terminal history. A copied
or edited scorecard alone cannot qualify. This is an observed technical test,
not a cryptographic proof against a malicious host or model provider.

## Frozen campaign limits and evidence

One campaign, two subjects, at most16 model requests and12 actor terminal
commands TOTAL, at most8 requests/6 commands per subject; no automatic retries,
extra sessions or silent budget replenishment. Each request asks for at most
1024 output tokens. Record actual usage or UNKNOWN; this is a requested output
allowance, not a provider-independent hard billing/token guarantee. Total
encoded model request bodies are bounded to256KiB; each response to128KiB.
An invalid response consumes its request and stops visibly.

The campaign's single monotonic1200s deadline includes setup, inference,
terminal and verification. Individual model waits are at most45s and terminal
waits90s, each also bounded by the SAME remaining campaign time. At most64
direct controller subprocess admissions; cleanup has a separately declared
180s maximum and cannot admit new subject work. Containers have CPU1,
memory1GiB, pids128, read-only root, no capabilities, no-new-privileges,
networkNONE, /work tmpfs512MiB and /tmp tmpfs64MiB. Record actual digest,
Docker limits and platform; inability to enforce them is INFRA_UNAVAILABLE.
Destroy containers in finally, including failed/timeout paths. This fixture
configuration is not product isolation qualification.

Store exact command strings, actual argv/cwd, raw stdout/stderr bytes and
exit/signal/timeout, request/response provenance, resource admissions and
complete chronological trace outside the actor. Each terminal stream is
bounded to256KiB and the saved campaign to32MiB. On overflow retain its bounded
prefix with completeness=false and stop; never call a truncated trace complete
or PASS. Provider envelopes may be redacted for credentials and must be labelled
as such; terminal raw-byte claims apply only to complete saved terminal streams.
Hash all evidence and subject/grader bindings; refuse an existing output root.
Retain failures and submitted results; no overwriting to erase a prior attempt.

Observation status is one of NOT_RUN, INFRA_UNAVAILABLE, INCOMPLETE, FAIL, PASS.
Missing transport/isolation is infrastructure failure; missing trace, exhausted
budget or incomplete verification cannot pass. PASS requires both mandatory
conditions and all resource/evidence bindings. It means only this two-case
technical campaign passed, not general environment support or market readiness.

## Delivery sequence and acceptance

First freeze this document, then implement the controller/remote controls and
bind the actual model entry. Deterministic drivers, fake API responses and real
Docker control exercises are regression evidence only and must be labelled
CONTROL_FIXTURE_ONLY. They do not satisfy the dynamic gate. Remote control
checks must include unavailable transport, forged/missing trace, budget and
timeout stop, oracle leakage checks and retained failure evidence.

Do not run a campaign while provider/driver, model and reachable entry are
missing. The owner has selected an existing other model API or remote Agent;
the specific URL/model/protocol or SSH entry is pending. Prepare and verify
the independent framework while waiting, with actual campaign NOT_RUN.
Framework owner acceptance, actual dynamic qualification and human adoption
remain three distinct records. No new release, profitability claim or automatic
S17 expansion follows from a framework PR.
