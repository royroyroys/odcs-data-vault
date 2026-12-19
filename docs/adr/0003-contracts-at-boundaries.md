# ADR 0003: Place initial ODCS contracts at boundaries

## Status

Accepted

## Decision

Use a source and ingestion contract plus a consumer information-mart contract. Use Dataform assertions for internal Raw Vault invariants rather than creating an ODCS file for every hub, link and satellite.

## Consequences

The showcase emphasises producer and consumer guarantees without creating unnecessary governance overhead. Internal contracts can be added when Raw Vault objects become independently consumed products.
