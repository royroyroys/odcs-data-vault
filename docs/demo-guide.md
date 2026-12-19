# Demo guide

## Local drift walkthrough

1. Run `odcs-control config validate` and show the three registered contracts: two curated boundaries and one portable sandbox contract.
2. Run `make docs-export` and open the static contract catalog.
3. Run `odcs-control drift scan retail_postgres` against the aligned source.
4. Run `additive-attribute` with `controlled`. Show that physical acceptance creates a review item rather than silently changing the ODCS contract.
5. Repeat with `strict` and show the blocked decision.
6. Run `incompatible-type` and explain why dlt variant columns are not a governance decision.
7. Run `business-key-change` and show the architectural-review flag.
8. Inspect `.artifacts/runs`, then open the same run history in NiceGUI with `make ui`.

During development, prefix `odcs-control` commands with `uv run`. Automated scenario runs revert their SQL changes.

## GCP showcase

Use the [sandbox quickstart](../README.md#2-disposable-gcp-sandbox):

1. Apply the quickstart and inspect the contract-generated landing tables.
2. Run the green path and inspect the generated Dataform graph and incremental Data Vault objects.
3. Re-run it, optionally after changing one source field, to show append-only landing and satellite history.
4. Run the red path and show that the contract gate stops before Dataform.
5. Export run evidence and destroy the quickstart resources.

The live GCP sequence is not yet verified. Do not present expected behaviour as recorded evidence until that run has completed successfully.
