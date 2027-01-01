# ADR 0083: Orchestrate supplied-input drafts without granting source authority

Date: 2027-01-01 UTC. Status: selected implementation; qualification and owner acceptance are separate.

## Context

The accepted [carrier mapper](0081-internal-actual-carrier-mapping-core.md) handles one carrier. The accepted [grouping kernel](0082-provided-bytes-carrier-grouping.md) checks both supplied streams before returning their original carrier groups. A caller still has to connect those boundaries, carry the disconnect segment counter and apply a shared output bound. Repeating a per-carrier bound would allow the complete supplied input to exceed the original output representation limits.

## Decision

Select the internal R3-A02 orchestration kernel described in the [rolling addendum](../planning/provided-input-drafts-2027-01-01.md). Its only input entry point accepts the two original immutable byte values and the existing profile/segment context. It validates that context even for empty input, completes the accepted grouping operation, then calls the unchanged carrier mapper in parent-carrier order.

Return a frozen `ActualInputMapping` containing the original `ActualInputGrouping`, an aligned tuple of `ActualCarrierResult` values and the final `next_segment`. Each call receives the preceding result's exact segment counter. Retain rejected carriers and continue through later carriers. Preserve all original role-global DTO ordinals, LF bytes and each carrier's local draft/link index namespace.

Apply the existing 16 MiB draft bound and separate 16 MiB link bound cumulatively across the entire call, including rejected-carrier diagnostic links. Whole-input schema/topology/join failure occurs before any mapper call. A structural exception, counter overflow or cumulative output limit returns no partial result.

## Consequences

The two accepted implementation modules and the original mapping semantic contract remain unchanged. Independent literal integration oracles and the existing fourth installed-wheel child qualify the new connection; the four-command/shared-120-second probe, preview-900-second cap and SDK-32-child/shared-180-second limits remain.

The result contains internal drafts, not a global crosswalk, `ProductObservation`, accepted manifest, `COMPLETE` status or validation credential. Calling a dataclass constructor grants no authority. No file, custody, raw, key, application, CLI, SDK, MCP, worker, state/replay, commit or ACK capability is added. The kernel cannot establish physical EOF, source truth, actual effective resource limits or gate A completion.

The four-hour forecast replaces four unselected hours of advanced session/typed-plan work. That displaced work is explicitly deferred, and the residual six hours do not promise the original ten-hour scope. R3 remains 32 hours; the overall 198-hour specialist and 90-hour routine-quality forecasts remain unchanged. Actual effort stays `UNMEASURED`. Models remain paused, M1 disabled and external human verification pending.
