# Drift policies

## Controlled

Use for a raw landing zone that accepts additive physical change without automatically promoting it. New columns produce review items. Tables, data types, removed contracted fields and business-key changes block.

## Strict

Use when no dlt-recognised physical schema change should load. Additive and incompatible changes both block.

## Availability

Use to demonstrate an explicit availability trade-off. Uncontracted values may be discarded, but the decision and evidence remain visible. This is not a recommendation to discard rows silently.

## Required additional checks

dlt schema contracts are not a complete governance diff. Source metadata inspection is required for dropped fields and selection changes. Dataform uses explicit projections so a new raw column does not automatically enter the Data Vault or product.
