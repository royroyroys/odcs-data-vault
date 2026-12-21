# ADR 0001: Separate ODCS contracts from dlt load policy

## Status

Accepted

## Decision

The reviewed ODCS contract is the human-authored agreement. dlt's inferred schema never regenerates that file.

Each ingestible schema object names a versioned central policy through `ingestion.driftPolicy`. A domain projector combines that ODCS metadata with the named policy. The dlt adapter then applies the resulting resource hints in one direction only. Source metadata drift is evaluated against the same named policy.

## Consequences

Physical ingestion can accept a new column and still keep consumer guarantees unchanged. ODCS remains a standard document, with no dlt-specific JSON blobs. Policy definitions stay central and reusable, and their selection is reviewed with the contract.

The curated CLI's `--policy` confirms that selection. Scenario evaluation keeps explicit policy selection. The repository maintains an explicit mapping and review process, because the ODCS agreement and the dlt schema contract are two related mechanisms with different jobs.
