// Data Vault SQL helpers for definitions/generated/sandbox.js.

function hashKeyName(hub) {
  return hub.replace(/^hub_/, "hk_");
}

// SHA256 over the trimmed business key plus a business key collision code so the
// same key value from different record sources never collides in a hub.
function hashKeyExpression(column, collisionCode) {
  return `TO_HEX(SHA256(CONCAT(TRIM(CAST(${column} AS STRING)), '|${collisionCode}')))`;
}

function hashDiffExpression(columns, excluded) {
  const tracked = columns.filter((column) => !excluded.includes(column.name));
  const parts = tracked.map(
    (column) => `COALESCE(CAST(${column.name} AS STRING), '<null>')`
  );
  return `TO_HEX(SHA256(CONCAT_WS('|', ${parts.join(", ")})))`;
}

function stagingSchema(dataset) {
  return `${dataset}_staging`;
}

function vaultSchema(dataset) {
  return `${dataset}_raw_vault`;
}

module.exports = {
  hashKeyName,
  hashKeyExpression,
  hashDiffExpression,
  stagingSchema,
  vaultSchema,
};
