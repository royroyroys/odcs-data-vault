# ADR 0001: Separate ODCS contracts from dlt load policy

## Status

Accepted

## Decision

People write and review the ODCS contract. dlt's inferred schema never regenerates it.

Each ingestible schema object names a versioned central policy in `ingestion.driftPolicy`. A domain projector combines the ODCS metadata with that policy, and the dlt adapter applies the resulting resource hints in one direction only. Source metadata drift is evaluated against the same policy.

## Consequences

Ingestion can accept a new column while consumer guarantees stay the same. ODCS stays a standard document with no dlt-specific JSON. Policies are central and reusable, and the choice of policy is reviewed with the contract.

The curated CLI's `--policy` must match that choice, while scenario evaluation selects its policy explicitly. The repository keeps an explicit mapping and review process, because the ODCS contract and the dlt schema contract are related but do different jobs.
