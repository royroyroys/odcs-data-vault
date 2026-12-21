# ADR 0003: Place initial ODCS contracts at boundaries

## Status

Accepted

## Decision

Use a source and ingestion contract, plus a consumer information-mart contract. Use dbt tests for internal Raw Vault invariants. An ODCS file for every hub, link, and satellite is added later, if those objects become products that other teams consume.

## Consequences

The showcase emphasises producer and consumer guarantees and keeps governance overhead small. Internal contracts can be added when Raw Vault objects become independently consumed products.
