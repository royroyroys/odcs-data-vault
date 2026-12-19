# Demo guide

1. Show `odcs-control config validate` and the two contract boundaries.
2. Run `odcs-control drift scan retail_postgres` against the aligned source.
3. Run `additive-attribute` with `controlled` and show that review does not mean silent contract acceptance.
4. Repeat with `strict` and show the blocked decision.
5. Run `incompatible-type` and explain why dlt variant columns are not a governance decision.
6. Run `business-key-change` and show the architectural-review flag.
7. Inspect `.artifacts/runs` and open the same run history in NiceGUI.
8. For a configured GCP environment, run the complete pipeline and show the Dataform graph and consumer verification.

Do not claim step 8 is verified until real GCP evidence exists.
