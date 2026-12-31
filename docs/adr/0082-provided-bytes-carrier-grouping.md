# ADR 0082: Group complete supplied DTO bytes before carrier mapping

Date: 2026-12-31 UTC. Status: selected implementation; candidate qualification and acceptance are separate.

## Context

[ADR0081](0081-internal-actual-carrier-mapping-core.md) maps one caller-grouped carrier. It cannot establish global source ordering, coordinate identity or complete applied-row joins across the two supplied DTO streams. Sorting or deduplicating records would hide those errors and discard original occurrences.

## Decision

Implement the internal observation-evidence grouping kernel tracked by [issue169](https://github.com/Darrenus/tickwitness/issues/169) and the [rolling plan](../planning/provided-bytes-topology-2026-12-31.md). It consumes two immutable byte values, enforces the existing representation bounds and reuses the accepted event/parent schema parsers. Parse both complete supplied streams before checking global carrier identity, parent/source topology and applied-row bijection. Return frozen tuples of original DtoLine values in parent-carrier order, retaining each role's global ordinals and exact LF bytes. Any failure returns no grouping.

Do not run representation mapping inside grouping. A schema-valid value can group successfully and later fail the carrier mapper's price, calendar, quantity or rule checks. No new actual-source grammar or stronger raw-coordinate continuity rule is introduced.

## Consequences

This pure boundary supports independent synthetic literal tests and source-outside wheel coverage without reading actual data. It examines all supplied bytes but cannot prove that they are an entire file, authenticate raw hashes, establish custody or grant permission. No application, CLI, SDK, MCP, worker, qualified output, commit/ACK or replay capability is registered. The original semantic contract and PR168 core remain unchanged.

The eight-hour forecast replaces an equal unselected portion of R3's broad MCP work; deferred execution/tool features require later re-estimation. Permission and security controls, research budgets, runtime clocks and release gates retain their existing requirements.
