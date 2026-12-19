from odcs_control.domain.contracts import ColumnSchema, TableSchema
from odcs_control.domain.drift import DriftKind, classify_drift


def table(columns: list[ColumnSchema]) -> dict[str, TableSchema]:
    return {"customers": TableSchema("customers", tuple(columns))}


def customer_columns() -> list[ColumnSchema]:
    return [
        ColumnSchema("customer_id", "integer", required=True, primary_key=True),
        ColumnSchema("email", "string", required=True),
    ]


def test_aligned_schemas_have_no_drift() -> None:
    assert classify_drift(table(customer_columns()), table(customer_columns())) == []


def test_additive_column_is_reported() -> None:
    observed = customer_columns() + [ColumnSchema("loyalty_tier", "string")]
    items = classify_drift(table(customer_columns()), table(observed))
    assert len(items) == 1
    assert items[0].kind == DriftKind.ADDED_COLUMN
    assert items[0].column == "loyalty_tier"


def test_business_key_removal_is_reported() -> None:
    items = classify_drift(table(customer_columns()), table(customer_columns()[1:]))
    assert len(items) == 1
    assert items[0].kind == DriftKind.REMOVED_COLUMN
    assert items[0].business_key is True


def test_type_and_nullability_changes_are_independent() -> None:
    observed = customer_columns()
    observed[1] = ColumnSchema("email", "integer", required=False)
    items = classify_drift(table(customer_columns()), table(observed))
    assert {item.kind for item in items} == {
        DriftKind.TYPE_CHANGED,
        DriftKind.NULLABILITY_CHANGED,
    }
