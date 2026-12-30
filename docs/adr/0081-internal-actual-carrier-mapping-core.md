# ADR 0081: Map actual-schema carriers through an internal pure domain core

Date: 2026-12-30 UTC. Status: selected implementation candidate; remote qualification and owner acceptance remain separate.

## Context

[ADR0080](0080-actual-spot-source-mapping-contract.md) freezes actual source-to-product interpretation. The existing synthetic mapper has different namespaces, envelope fields, source grouping and rejection behavior, so widening its parser would silently change the contract. A real-data application operation also needs authority, input integrity, resource ownership and return semantics that a pure mapper cannot establish.

## Decision

Implement the [bounded carrier core](../planning/actual-carrier-core-2026-12-30.md) in the observation-evidence domain context. It takes immutable actual-schema LF bytes for one complete caller-grouped carrier and returns canonical payload drafts and local source/parent links. Schema and local joins validate before representation. A rejected sibling prevents every draft output from that carrier. Exact arithmetic, rowwise times and explicit unknowns follow the accepted mapping policy.

Use distinct internal draft/link formats and local output indices. Do not emit qualified observation/derivation IDs, a full-input COMPLETE status, a publishable bundle or a permission receipt. No application/CLI/SDK/Agent capability is registered. Test only newly authored synthetic literals; no actual data, old audit operation or custody key is opened by this selection.

## Consequences

The useful executable boundary is independently testable without conflating representation with source authority. Later application integration can reuse the domain result while separately establishing whole-input topology/integrity, qualified scope identities, resource admission and commit/return. Its execution still needs prospective authorization under the accepted contract.

Acceptance requires independent expected payloads and rejection oracles, remote source-bound support/quality tests and a source-outside installed-wheel check. The old contract bytes and existing synthetic interfaces remain unchanged. No actual source compatibility, historical state, replay, business-case or release readiness is claimed by this core.
