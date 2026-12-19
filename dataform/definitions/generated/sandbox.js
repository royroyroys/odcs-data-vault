// Generated Data Vault models for showcase contracts. Do not edit by hand;
// change contracts/showcase/*/contract.odcs.yaml and run `odcs-control contracts compile`.

const { contracts } = require("includes/contracts.json");
const dv = require("includes/datavault.js");

contracts.forEach((contract) => {
  const staging = dv.stagingSchema(contract.dataset);
  const vault = dv.vaultSchema(contract.dataset);

  // Landing tables are created by OpenTofu and loaded append-only by dlt.
  contract.tables.forEach((table) => {
    declare({
      schema: contract.dataset,
      name: table.name,
    });
  });

  contract.tables.forEach((table) => {
    const ownHk = dv.hashKeyName(table.hub);
    // Foreign hash keys: other tables whose business keys appear in this table.
    const foreign = contract.tables
      .filter((other) => other.name !== table.name)
      .flatMap((other) =>
        other.businessKeys
          .filter((key) => table.columns.some((column) => column.name === key))
          .map((key) => ({ key, hub: other.hub }))
      );
    const foreignHks = foreign.map(({ hub }) => dv.hashKeyName(hub));

    const hkSelects = table.businessKeys.map(
      (key) => `${dv.hashKeyExpression(key, table.recordSource)} AS ${ownHk}`
    );
    const foreignSelects = foreign.map(
      ({ key, hub }) =>
        `${dv.hashKeyExpression(key, table.recordSource)} AS ${dv.hashKeyName(hub)}`
    );
    const payloadColumns = table.columns
      .filter((column) => !table.businessKeys.includes(column.name))
      .map((column) => column.name);

    // Staging: trimmed non-null business keys, SHA256 hash keys with BKCC, HASHDIFF.
    publish(`stg_${table.name}`, {
      type: "view",
      schema: staging,
    }).query(
      (ctx) => `
SELECT
  ${[...hkSelects, ...foreignSelects].join(",\n  ")},
  ${dv.hashDiffExpression(table.columns, table.businessKeys)} AS hashdiff,
  ${table.businessKeys.join(", ")},
  ${payloadColumns.length ? payloadColumns.join(", ") + "," : ""}
  '${table.recordSource}' AS record_source,
  CURRENT_TIMESTAMP() AS load_dts
FROM ${ctx.ref(contract.dataset, table.name)}
WHERE ${table.businessKeys.map((key) => `${key} IS NOT NULL`).join(" AND ")}
`
    );

    // Hub: insert only hash keys not already present.
    publish(table.hub, {
      type: "incremental",
      schema: vault,
      uniqueKey: [ownHk],
    }).query(
      (ctx) => `
SELECT ${ownHk}, ${table.businessKeys.join(", ")}, record_source, load_dts
FROM ${ctx.ref(staging, `stg_${table.name}`)} AS stage
WHERE NOT EXISTS (
  SELECT 1 FROM ${ctx.self()} AS hub WHERE hub.${ownHk} = stage.${ownHk}
)
`
    );

    // Satellite: insert only changed hashdiffs per hash key.
    publish(table.satellite, {
      type: "incremental",
      schema: vault,
      uniqueKey: [ownHk, "load_dts"],
    }).query(
      (ctx) => `
SELECT ${ownHk}, hashdiff, ${payloadColumns.join(", ")}, record_source, load_dts
FROM ${ctx.ref(staging, `stg_${table.name}`)} AS stage
WHERE NOT EXISTS (
  SELECT 1 FROM ${ctx.self()} AS sat
  WHERE sat.${ownHk} = stage.${ownHk} AND sat.hashdiff = stage.hashdiff
)
`
    );

    // Link: associate this hub with foreign hubs via shared business keys.
    if (table.link && foreign.length) {
      publish(table.link, {
        type: "incremental",
        schema: vault,
        uniqueKey: [ownHk, ...foreignHks],
      }).query(
        (ctx) => `
SELECT ${[ownHk, ...foreignHks].join(", ")}, record_source, load_dts
FROM ${ctx.ref(staging, `stg_${table.name}`)} AS stage
WHERE NOT EXISTS (
  SELECT 1 FROM ${ctx.self()} AS link
  WHERE ${[`link.${ownHk} = stage.${ownHk}`, ...foreignHks.map((hk) => `link.${hk} = stage.${hk}`)].join(" AND ")}
)
`
      );
    }

    // Assertions: hub hash keys are unique and never null.
    assert(`${table.hub}_unique`, { schema: vault }).query(
      (ctx) => `
SELECT ${ownHk} FROM ${ctx.ref(vault, table.hub)} GROUP BY ${ownHk} HAVING COUNT(*) > 1
`
    );
    assert(`${table.hub}_hk_not_null`, { schema: vault }).query(
      (ctx) => `
SELECT ${ownHk} FROM ${ctx.ref(vault, table.hub)} WHERE ${ownHk} IS NULL
`
    );
  });
});
