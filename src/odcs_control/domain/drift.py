from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from odcs_control.domain.contracts import TableSchema, normalise_logical_type


class DriftKind(StrEnum):
    ADDED_TABLE = "added_table"
    REMOVED_TABLE = "removed_table"
    ADDED_COLUMN = "added_column"
    REMOVED_COLUMN = "removed_column"
    TYPE_CHANGED = "type_changed"
    NULLABILITY_CHANGED = "nullability_changed"


@dataclass(frozen=True)
class DriftItem:
    table: str
    kind: DriftKind
    column: str | None
    expected: str | bool | None
    observed: str | bool | None
    business_key: bool = False


def classify_drift(
    contracted: dict[str, TableSchema], observed: dict[str, TableSchema]
) -> list[DriftItem]:
    items: list[DriftItem] = []
    for table in sorted(observed.keys() - contracted.keys()):
        items.append(DriftItem(table, DriftKind.ADDED_TABLE, None, None, table))
    for table in sorted(contracted.keys() - observed.keys()):
        items.append(DriftItem(table, DriftKind.REMOVED_TABLE, None, table, None, True))

    for table_name in sorted(contracted.keys() & observed.keys()):
        expected_table = contracted[table_name]
        observed_table = observed[table_name]
        expected = {column.name: column for column in expected_table.columns}
        actual = {column.name: column for column in observed_table.columns}
        business_keys = expected_table.business_keys

        for column in sorted(actual.keys() - expected.keys()):
            observed_type = actual[column].logical_type
            items.append(DriftItem(table_name, DriftKind.ADDED_COLUMN, column, None, observed_type))
        for column in sorted(expected.keys() - actual.keys()):
            items.append(
                DriftItem(
                    table_name,
                    DriftKind.REMOVED_COLUMN,
                    column,
                    expected[column].logical_type,
                    None,
                    column in business_keys,
                )
            )
        for column in sorted(expected.keys() & actual.keys()):
            expected_column = expected[column]
            observed_column = actual[column]
            business_key = column in business_keys
            expected_type = normalise_logical_type(expected_column.logical_type)
            observed_type = normalise_logical_type(observed_column.logical_type)
            if expected_type != observed_type:
                items.append(
                    DriftItem(
                        table_name,
                        DriftKind.TYPE_CHANGED,
                        column,
                        expected_type,
                        observed_type,
                        business_key,
                    )
                )
            if expected_column.required != observed_column.required:
                items.append(
                    DriftItem(
                        table_name,
                        DriftKind.NULLABILITY_CHANGED,
                        column,
                        expected_column.required,
                        observed_column.required,
                        business_key,
                    )
                )
    return items
