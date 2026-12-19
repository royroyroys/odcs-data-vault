# ADR 0001: Separate ODCS contracts from dlt load policy

## Status

Accepted

## Decision

The reviewed ODCS contract is not regenerated from dlt's inferred schema. Each ingestible schema object names a versioned central policy through `ingestion.driftPolicy`. A pure domain projector combines that ODCS metadata with the named policy, and the dlt adapter applies the resulting resource hints in one direction only. Source metadata drift is evaluated alongside the same named policy.

## Consequences

Physical ingestion can accept additive change without changing consumer guarantees. ODCS remains a standard document and contains no dlt-specific JSON blobs. Policy definitions remain central and reusable, while their selection is reviewed with the contract. The curated CLI's `--policy` confirms rather than replaces that selection; scenario evaluation retains explicit policy selection. The repository must maintain explicit mapping and review processes instead of assuming the two contract mechanisms are interchangeable.
