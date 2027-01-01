# ADR 0003: Place initial ODCS contracts at boundaries

## Status

Accepted

## Decision

Put ODCS contracts on the sources and on the consumer information marts. Use dbt tests for internal Raw Vault invariants. Add an ODCS contract for a Hub, Link or Satellite only when another team starts consuming it as a product.

## Consequences

The showcase focuses on producer and consumer guarantees and keeps governance overhead small.
