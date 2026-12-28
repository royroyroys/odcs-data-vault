**Sample Retail Domain: Tally & Twill · Runs real ODCS v3.2.0 checks against an isolated scratch DuckDB**

This playground never touches `.artifacts/warehouse.duckdb` or changes saved repository configuration.

1. **Repair the status.** In the red sample, change `captured` to `paid` on order `9002`. Recheck the batch. One error remains.
2. **Split the voucher.** On the A$45 line `901`, change `50` to `15`. Recheck for **PASS**. Use **Reset Sandbox** to try again.
3. **Try Store POS drift.** Toggle `controlled`, `strict` and `availability` for `pickup_store` (`MEL-014`). Watch dlt keep, block or discard the extra field.
