# ADR 0001: Separate ODCS contracts from dlt load policy

## Status

Accepted

## Decision

The reviewed ODCS contract is not regenerated from dlt's inferred schema. dlt schema-contract settings are selected through versioned policy files and evaluated alongside source metadata drift.

## Consequences

Physical ingestion can accept additive change without changing consumer guarantees. The repository must maintain explicit mapping and review processes instead of assuming the two contract mechanisms are interchangeable.
